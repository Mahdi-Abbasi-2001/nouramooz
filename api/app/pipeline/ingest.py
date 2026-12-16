"""Paper ingestion: file -> page images -> OCR -> LLM parse -> questions (pending review)."""
import io
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..llm.client import LLM, get_llm, local_embedding
from ..models import Course, CourseAlias, Job, Page, Paper, Question
from ..ocr import get_engine
from ..ocr.base import OCREngine
from . import answer_key, dedupe, layout, parse, tagging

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
    dates: dict[int, str] = field(default_factory=dict)  # page number -> term printed on it


SEASON = {9: 1, 10: 1, 11: 1, 12: 1, 1: 2, 2: 2, 3: 2, 4: 2, 5: 3, 6: 3, 7: 3, 8: 3}


def term_of_date(year: int, month: int) -> str:
    """Term of an exam sat on this Jalali date, e.g. (1405, 6) -> "14043": the academic year
    starts in autumn, and summer and spring exams belong to the year before."""
    return f"{year if month >= 9 else year - 1}{SEASON[month]}"


def page_terms(file_path: str) -> dict[int, str]:
    """Booklets without cover pages print the exam date on every page, readable in the PDF's text."""
    if not file_path.lower().endswith(".pdf"):
        return {}
    found, last = {}, ""
    for n, page in enumerate(pymupdf.open(file_path), start=1):
        m = re.search(r"\b(1[34]\d\d)/(0[1-9]|1[0-2])/\d\d\b", page.get_text())
        if m:
            last = term_of_date(int(m.group(1)), int(m.group(2)))
        if last:  # a key page carries no date of its own
            found[n] = last
    return found


def split_exams(paths: list[Path], dates: dict[int, str] | None = None) -> list[Exam]:
    """PNU booklets have a cover before each exam and an answer-key table after it. Either one ends
    the previous exam, so an exam with a missing key doesn't run into the next. A plain file is a
    single exam."""
    exams: list[Exam] = []
    pending: list[tuple[int, Path]] = []
    cover_term = ""
    key_page = 0  # the last page that was (part of) an answer key
    for n, path in enumerate(paths, start=1):
        with Image.open(path) as img:
            if layout.is_cover_page(img):
                if pending:
                    exams.append(Exam(pending, term=cover_term))
                pending, cover_term = [], answer_key.read_term(img)
                continue
            # a narrow key table can run on to the next page
            if exams and exams[-1].key is not None and key_page == n - 1 and answer_key.narrow_table(img):
                exams[-1].key += answer_key.read_key(img)
                key_page = n
                continue
            if not answer_key.is_key_page(img):
                # a new printed date is a new exam, even when the one before has no key
                if pending and dates and n in dates and dates.get(pending[-1][0], dates[n]) != dates[n]:
                    exams.append(Exam(pending, term=cover_term))
                    pending = []
                pending.append((n, path))
                continue
            header = answer_key.read_header(img)
            code, term = header or (None, cover_term)
            exams.append(Exam(pending, answer_key.read_key(img), code, term))
            key_page = n
        pending, cover_term = [], ""
    if pending:
        exams.append(Exam(pending, term=cover_term))
    for exam in exams:
        exam.dates = dates or {}
        exam.term = exam.term or next((dates[n] for n, _ in exam.pages if n in (dates or {})), "")
    return exams


_WRITTEN_TITLE = re.compile(r"تشر[یيب]ح")


def _written_title(img: Image.Image, ocr: OCREngine) -> int | None:
    """Height on the page where a centred "written questions" title starts, if there is one."""
    w = img.width
    for top, bottom, left, right in layout.text_lines(img):
        if left > 0.35 * w and right < 0.65 * w:
            buf = io.BytesIO()
            img.crop((left - 20, top - 10, right + 20, bottom + 10)).convert("RGB").save(buf, "PNG")
            if _WRITTEN_TITLE.search(ocr.read(buf.getvalue())):
                return top
    return None


def drop_written_part(exam: Exam, ocr: OCREngine) -> None:
    """Written (تشریحی) questions and their worked answers come under their own title and have no
    answer in the key. Everything from that title on is left out, up to where the printed exam date
    changes (answers of one exam can be printed just before the next one starts)."""
    kept: list[tuple[int, Path]] = []
    skipping: str | None = None  # date of the written part we are inside
    for n, path in exam.pages:
        date = exam.dates.get(n, "")
        if skipping is not None and date == skipping:
            continue
        skipping = None
        with Image.open(path) as img:
            title = _written_title(img, ocr)
            if title is None:
                kept.append((n, path))
                continue
            skipping = date
            above = [line for line in layout.text_lines(img) if line[1] < title]
            if len(above) > 3:  # questions share the page: blank out what follows the title
                trimmed = img.convert("RGB")
                trimmed.paste((255, 255, 255), (int(0.065 * img.width), title - 8,
                                                int(0.937 * img.width), int(0.91 * img.height)))
                out = path.with_name(f"{path.stem}_mc.png")
                trimmed.save(out)
                kept.append((n, out))
    exam.pages = kept


QUESTIONS_PER_CALL = 10
_BLOCK_NOTE = ("Each block below is exactly ONE question, cut from the page. Return exactly one entry "
               "per block, with \"number\" equal to the block's QUESTION number and \"page\" null.\n\n")


@dataclass
class Block:
    number: int
    page: int
    text: str = ""
    png: bytes = b""


def read_blocks(exam: Exam, ocr: OCREngine) -> list[Block]:
    """Cut each question out of its page and OCR it alone. Empty when the layout isn't recognised."""
    images = [Image.open(path).convert("RGB") for _, path in exam.pages]
    boxes = layout.question_boxes(images)
    if boxes and exam.key is not None and len(exam.key) == len(boxes) + 1 and exam.key[0] is None:
        exam.key = exam.key[1:]  # the table's heading was read as a row
    if exam.key is not None and len(boxes) == len(exam.key) + 1 and len(boxes) % 10 == 0:
        exam.key.append(None)  # the last key row is cut off in the file: leave that answer blank
    expected = len(exam.key) if exam.key is not None else None
    if not boxes or (expected is not None and len(boxes) != expected) or (expected is None and len(boxes) < 10):
        return []

    def read(item):
        number, (i, box) = item
        buf = io.BytesIO()
        images[i].crop(box).save(buf, "PNG")
        return Block(number, exam.pages[i][0], ocr.read(buf.getvalue()), buf.getvalue())

    with ThreadPoolExecutor(max_workers=6) as pool:  # OCR runs outside Python, so threads help
        return list(pool.map(read, enumerate(boxes, start=1)))


def _readable(q: parse.ParsedQuestion | None) -> int:
    return sum(bool(o.strip()) for o in q.options[:4]) if q else -1


def _enlarged(png: bytes) -> bytes:
    img = Image.open(io.BytesIO(png))
    buf = io.BytesIO()
    img.resize((img.width * 8 // 5, img.height * 8 // 5), Image.LANCZOS).save(buf, "PNG")
    return buf.getvalue()


def parse_blocks(llm: LLM, blocks: list[Block], ocr: OCREngine) -> list[parse.ParsedQuestion]:
    """Ten questions per call. Questions that are missing or have unreadable options are read again,
    larger. Every block comes out as a question: one that still can't be parsed keeps its raw OCR
    text so a reviewer can fix it from the page."""
    def ask(batch: list[Block]) -> dict[int, parse.ParsedQuestion]:
        text = _BLOCK_NOTE + "\n\n".join(f"=== QUESTION {b.number} ===\n{b.text}" for b in batch)
        wanted = {b.number for b in batch}
        return {q.number: q for q in parse.parse_paper(llm, text).questions if q.number in wanted}

    found: dict[int, parse.ParsedQuestion] = {}
    batches = [blocks[i : i + QUESTIONS_PER_CALL] for i in range(0, len(blocks), QUESTIONS_PER_CALL)]
    with ThreadPoolExecutor(max_workers=3) as pool:  # the calls only wait on the network
        for result in pool.map(ask, batches):
            found.update(result)

    weak = [b for b in blocks if _readable(found.get(b.number)) < 4]
    if weak:
        again = [Block(b.number, b.page, b.text + "\n" + ocr.read(_enlarged(b.png))) for b in weak]
        for number, q in ask(again).items():
            if _readable(q) > _readable(found.get(number)):
                found[number] = q

    out = []
    for b in blocks:
        q = found.get(b.number) or parse.ParsedQuestion(
            number=b.number, options=["", "", "", ""],
            text=" ".join(re.sub(r"\[reading [AB]\]", " ", b.text).split())[:600] or "(unreadable)")
        q.page = b.page
        out.append(q)
    return out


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


SAME_TEXT = 0.9  # local similarity of a re-read of the same question
SAME_NUMBER_TEXT = 0.6  # looser when term and printed number already agree (OCR varies)


def _already_have(db: Session, course_id: int | None, term: str) -> list[Question]:
    """Bank questions of this subject and term. A repeat in ANOTHER term is new information."""
    if not course_id:
        return []
    return list(db.scalars(select(Question).where(Question.course_id == course_id,
                                                  Question.term == term)))


def _is_duplicate(pq: parse.ParsedQuestion, existing: list[Question]) -> bool:
    vector = local_embedding(pq.text + " | " + " | ".join(pq.options))
    for q in existing:
        sim = dedupe.cosine(vector, local_embedding(dedupe.question_text_for_embedding(q)))
        if sim >= SAME_TEXT or (pq.number and pq.number == q.number and sim >= SAME_NUMBER_TEXT):
            return True
    return False


def _ingest_exam(db: Session, paper_id: int, exam: Exam, llm: LLM, ocr: OCREngine) -> tuple[int, int]:
    """Returns (questions added, questions skipped because the bank already has them).

    OCR and model calls happen before anything is written, and writes are committed straight away,
    so admins can keep editing the bank while a long job runs."""
    paper = db.get(Paper, paper_id)
    course = db.get(Course, paper.course_id) if paper.course_id else None
    course = course or resolve_course(db, exam.code, None)
    term = exam.term or paper.term
    if course and term and exam.key is not None:
        have = len(_already_have(db, course.id, term))
        if have >= 0.9 * len(exam.key):  # this exam was imported before: don't pay to read it again
            return 0, len(exam.key)
    db.commit()

    drop_written_part(exam, ocr)
    blocks = read_blocks(exam, ocr) if exam.pages else []
    texts: list[tuple[int, Path, str]] = []
    for n, path in exam.pages:
        if blocks:
            text = "\n\n".join(f"=== QUESTION {b.number} ===\n{b.text}" for b in blocks if b.page == n)
        else:
            text = ocr.read(path.read_bytes())
        if exam.key is not None and len(text.strip()) < COVER_PAGE_CHARS:
            continue
        texts.append((n, path, text))
    if not texts:
        return 0, 0

    if blocks:  # numbered from the page layout, so the key lines up by number
        parsed = parse.ParsedPaper()
        parsed.questions = parse_blocks(llm, blocks, ocr)
        for q in parsed.questions:
            q.correct_index = exam.key[q.number - 1] if exam.key is not None else None
        incomplete = False
    else:
        full = "\n\n".join(f"--- page {n} ---\n{t}" for n, _, t in texts)
        parsed = parse.parse_paper(llm, full)
        if exam.key is not None:
            apply_key(parsed.questions, exam.key, full)
        incomplete = exam.key is not None and len(parsed.questions) != len(exam.key)

    course = course or resolve_course(db, parsed.course_code, parsed.course_title)
    term = term or (parsed.term or "")
    existing = _already_have(db, course.id if course else None, term)
    new = [pq for pq in parsed.questions if not _is_duplicate(pq, existing)]
    skipped = len(parsed.questions) - len(new)

    paper = db.get(Paper, paper_id)
    if course:
        paper.course_id = course.id
    if exam.key is None:
        paper.term = term
    if not new:
        db.commit()
        return 0, skipped

    wanted = {pq.page for pq in new}
    pages = [Page(paper_id=paper.id, number=n, image_path=str(path), ocr_text=text)
             for n, path, text in texts if n in wanted or None in wanted]
    db.add_all(pages)
    db.flush()
    page_ids = {p.number: p.id for p in pages}
    created = [Question(course_id=paper.course_id, paper_id=paper.id, page_id=page_ids.get(pq.page),
                        term=term, number=pq.number, text=pq.text, options=pq.options,
                        correct_index=pq.correct_index,
                        confidence=min(_confidence(pq, ocr), 0.5 if incomplete else 1.0),
                        status="pending") for pq in new]
    db.add_all(created)
    db.commit()

    if paper.course_id:
        dedupe.embed_questions(db, llm, created)
        db.commit()
        for q in created:
            tagging.tag_question(db, llm, q)
            db.commit()
        dedupe.assign_repeat_groups(db, paper.course_id)
        db.commit()
    return len(created), skipped


def process_paper(db: Session, paper_id: int, llm: LLM | None = None,
                  ocr: OCREngine | None = None, job_id: int | None = None) -> int:
    """Returns number of questions added. Each exam is saved as it finishes, so one bad exam in a
    booklet doesn't lose the rest. Marks the paper parsed/failed and reports progress on the job."""
    llm = llm or get_llm()
    ocr = ocr or get_engine()
    paper = db.get(Paper, paper_id)
    paper.status, paper.error = "processing", ""
    db.commit()
    try:
        out_dir = Path(get_settings().upload_dir) / "pages" / str(paper.id)
        exams = split_exams(render_pages(paper.file_path, out_dir), page_terms(paper.file_path))
    except Exception as e:  # keep the paper visible to admins with the reason
        return _fail(db, paper_id, e)

    job = db.get(Job, job_id) if job_id else None
    if job:
        job.total_exams = len(exams)
        db.commit()
    total, skipped_total, errors = 0, 0, []
    for i, exam in enumerate(exams, start=1):
        if job:
            db.refresh(job)
            if job.status == "cancelled":
                break
        added = skipped = 0
        try:
            added, skipped = _ingest_exam(db, paper_id, exam, llm, ocr)
            db.commit()
        except Exception as e:
            db.rollback()
            errors.append((i, e))
        total, skipped_total = total + added, skipped_total + skipped
        if job:
            job.done_exams, job.added, job.skipped = i, total, skipped_total
            db.commit()
    message = "; ".join(f"exam {i} ({exams[i - 1].term or '?'}): {e}" for i, e in errors)[:1000]
    if job and message:
        job.error = message
        db.commit()
    if errors and not total and not skipped_total:
        return _fail(db, paper_id, errors[0][1])
    paper = db.get(Paper, paper_id)
    paper.status, paper.error = "parsed", message
    db.commit()
    return total


def _fail(db: Session, paper_id: int, error: Exception) -> int:
    db.rollback()
    paper = db.get(Paper, paper_id)
    paper.status, paper.error = "failed", str(error)[:1000]
    db.commit()
    raise error
