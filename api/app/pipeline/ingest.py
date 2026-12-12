"""Paper ingestion: file -> page images -> OCR -> LLM parse -> questions (pending review)."""
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..llm.client import LLM, get_llm, local_embedding
from ..models import Course, CourseAlias, Page, Paper, Question
from ..ocr import get_engine
from ..ocr.base import OCREngine
from . import answer_key, dedupe, parse, tagging

# Tesseract often confuses Persian digits, and the parser may "repair" a damaged answer key.
# Cap the confidence so a reviewer compares these answers with the page image.
OCR_CONFIDENCE_CAP = 0.7


def _confidence(q: parse.ParsedQuestion, ocr: OCREngine) -> float:
    c = parse.question_confidence(q)
    return min(c, OCR_CONFIDENCE_CAP) if ocr.name == "tesseract" else c


def render_pages(file_path: str, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    if file_path.lower().endswith(".pdf"):
        doc = pymupdf.open(file_path)
        for i, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=min(170, int(2000 * 72 / page.rect.width)))
            p = out_dir / f"page_{i:03d}.png"
            pix.save(p)
            paths.append(p)
    else:
        img = Image.open(file_path).convert("RGB")
        p = out_dir / "page_001.png"
        img.save(p)
        paths.append(p)
    return paths


def resolve_course(db: Session, code: str | None, title: str | None) -> Course | None:
    if not code:
        return None
    course = db.scalar(select(Course).where(Course.code == code))
    if course:
        return course
    alias = db.scalar(select(CourseAlias).where(CourseAlias.alias_code == code))
    return db.get(Course, alias.course_id) if alias else None


COVER_PAGE_CHARS = 200  # booklet cover pages carry only a term number and a logo


@dataclass
class Exam:
    """One exam inside a file: its question pages and, in booklets, the answer-key table."""

    pages: list[tuple[int, Path]]
    key: list[int | None] | None = None
    code: str | None = None
    term: str = ""


def split_exams(paths: list[Path]) -> list[Exam]:
    """PNU booklets put an answer-key table after each exam; a plain file is a single exam."""
    exams: list[Exam] = []
    pending: list[tuple[int, Path]] = []
    for n, path in enumerate(paths, start=1):
        with Image.open(path) as img:
            if not answer_key.is_key_page(img):
                pending.append((n, path))
                continue
            header = answer_key.read_header(img)
            exams.append(Exam(pending, answer_key.read_key(img), *(header or (None, ""))))
        pending = []
    if pending:
        exams.append(Exam(pending))
    return exams


# how a question line starts: "1010(7) ..." or "7- ..." (digits already translated to Latin)
_NUMBER_PATTERNS = (re.compile(r"[01]{2,4}\s*[()]\s*(\d{1,2})(?!\d)"),
                    re.compile(r"^\W{0,4}(\d{1,2})\s*[-–.)]"),
                    re.compile(r"[()]\s*(\d{1,2})\s*[()]"))


def printed_numbers(question: str, ocr_text: str) -> set[int]:
    """The number(s) OCR shows in front of this question's first line (both readings are searched)."""
    wanted = question[:45]
    found: set[int] = set()
    for line in ocr_text.translate(parse.PERSIAN_DIGITS).splitlines():
        line = line.strip("\u200e\u200f ")
        for pattern in _NUMBER_PATTERNS:
            m = pattern.search(line[:14])
            if m and dedupe.cosine(local_embedding(line[m.end():][:45]), local_embedding(wanted)) >= 0.6:
                found.add(int(m.group(1)))
                break
    return found


def apply_key(questions: list[parse.ParsedQuestion], key: list[int | None], ocr_text: str = "") -> None:
    """The printed key is the only source of answers for a booklet exam. A complete exam is matched
    in order. If questions are missing, the parser's numbering can't be trusted (it renumbers past a
    gap, which would shift every later answer), so an answer is given only when the number printed on
    the page confirms it."""
    complete = len(questions) == len(key)
    numbers = [q.number for q in questions]
    for i, q in enumerate(questions):
        if complete:
            q.correct_index = key[i]
        elif (q.number and q.number <= len(key) and numbers.count(q.number) == 1
              and printed_numbers(q.text, ocr_text) == {q.number}):
            q.correct_index = key[q.number - 1]
        else:
            q.correct_index = None


def _ingest_exam(db: Session, paper: Paper, exam: Exam, llm: LLM, ocr: OCREngine) -> int:
    pages: list[Page] = []
    for n, path in exam.pages:
        text = ocr.read(path.read_bytes())
        if exam.key is not None and len(text.strip()) < COVER_PAGE_CHARS:
            continue
        pg = Page(paper_id=paper.id, number=n, image_path=str(path), ocr_text=text)
        db.add(pg)
        pages.append(pg)
    if not pages:
        return 0
    db.flush()

    text = "\n\n".join(f"--- page {p.number} ---\n{p.ocr_text}" for p in pages)
    parsed = parse.parse_paper(llm, text)
    if exam.key is not None:
        apply_key(parsed.questions, exam.key, text)
    incomplete = exam.key is not None and len(parsed.questions) != len(exam.key)

    course = db.get(Course, paper.course_id) if paper.course_id else None
    course = course or resolve_course(db, exam.code or parsed.course_code, parsed.course_title)
    if course:
        paper.course_id = course.id
    term = exam.term or paper.term or (parsed.term or "")
    if exam.key is None:
        paper.term = term

    page_ids = {p.number: p.id for p in pages}
    created: list[Question] = []
    for pq in parsed.questions:
        q = Question(course_id=paper.course_id, paper_id=paper.id, page_id=page_ids.get(pq.page),
                     term=term, number=pq.number, text=pq.text, options=pq.options,
                     correct_index=pq.correct_index,
                     confidence=min(_confidence(pq, ocr), 0.5 if incomplete else 1.0),
                     status="pending")
        db.add(q)
        created.append(q)
    db.flush()

    if created and paper.course_id:
        dedupe.embed_questions(db, llm, created)
        for q in created:
            tagging.tag_question(db, llm, q)
        dedupe.assign_repeat_groups(db, paper.course_id)
    return len(created)


def process_paper(db: Session, paper_id: int, llm: LLM | None = None,
                  ocr: OCREngine | None = None) -> int:
    """Returns number of questions created. Each exam is saved as it finishes, so one bad exam in a
    booklet doesn't lose the rest. Marks the paper parsed/failed."""
    llm = llm or get_llm()
    ocr = ocr or get_engine()
    paper = db.get(Paper, paper_id)
    paper.status, paper.error = "processing", ""
    # reprocessing starts clean; questions a reviewer already decided on are kept
    db.execute(delete(Question).where(Question.paper_id == paper.id, Question.status == "pending"))
    db.commit()
    try:
        out_dir = Path(get_settings().upload_dir) / "pages" / str(paper.id)
        exams = split_exams(render_pages(paper.file_path, out_dir))
    except Exception as e:  # keep the paper visible to admins with the reason
        return _fail(db, paper_id, e)

    total, errors = 0, []
    for i, exam in enumerate(exams, start=1):
        try:
            total += _ingest_exam(db, db.get(Paper, paper_id), exam, llm, ocr)
            db.commit()
        except Exception as e:
            db.rollback()
            errors.append((i, e))
    if errors and not total:
        return _fail(db, paper_id, errors[0][1])
    paper = db.get(Paper, paper_id)
    paper.status = "parsed"
    paper.error = "; ".join(f"exam {i} ({exams[i - 1].term or '?'}): {e}" for i, e in errors)[:1000]
    db.commit()
    return total


def _fail(db: Session, paper_id: int, error: Exception) -> int:
    db.rollback()
    paper = db.get(Paper, paper_id)
    paper.status, paper.error = "failed", str(error)[:1000]
    db.commit()
    raise error
