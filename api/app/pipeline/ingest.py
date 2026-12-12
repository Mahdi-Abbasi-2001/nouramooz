"""Paper ingestion: file -> page images -> OCR -> LLM parse -> questions (pending review)."""
from pathlib import Path

import pymupdf
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..llm.client import LLM, get_llm
from ..models import Course, CourseAlias, Page, Paper, Question
from ..ocr import get_engine
from ..ocr.base import OCREngine
from . import dedupe, parse, tagging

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
            pix = page.get_pixmap(dpi=170)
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


def process_paper(db: Session, paper_id: int, llm: LLM | None = None,
                  ocr: OCREngine | None = None) -> int:
    """Returns number of questions created. Marks the paper parsed/failed."""
    llm = llm or get_llm()
    ocr = ocr or get_engine()
    paper = db.get(Paper, paper_id)
    paper.status, paper.error = "processing", ""
    db.commit()
    try:
        out_dir = Path(get_settings().upload_dir) / "pages" / str(paper.id)
        pages: list[Page] = []
        for n, img_path in enumerate(render_pages(paper.file_path, out_dir), start=1):
            text = ocr.read(img_path.read_bytes())
            pg = Page(paper_id=paper.id, number=n, image_path=str(img_path), ocr_text=text)
            db.add(pg)
            pages.append(pg)
        db.flush()

        full_text = "\n\n".join(f"--- page {p.number} ---\n{p.ocr_text}" for p in pages)
        parsed = parse.parse_paper(llm, full_text)

        course = db.get(Course, paper.course_id) if paper.course_id else None
        course = course or resolve_course(db, parsed.course_code, parsed.course_title)
        if course:
            paper.course_id = course.id
        paper.term = paper.term or (parsed.term or "")

        page_ids = {p.number: p.id for p in pages}
        created: list[Question] = []
        for pq in parsed.questions:
            q = Question(course_id=paper.course_id, paper_id=paper.id, page_id=page_ids.get(pq.page),
                         term=paper.term,
                         number=pq.number, text=pq.text, options=pq.options,
                         correct_index=pq.correct_index, confidence=_confidence(pq, ocr),
                         status="pending")
            db.add(q)
            created.append(q)
        db.flush()

        if created and paper.course_id:
            dedupe.embed_questions(db, llm, created)
            for q in created:
                tagging.tag_question(db, llm, q)
            dedupe.assign_repeat_groups(db, paper.course_id)
        paper.status = "parsed"
        db.commit()
        return len(created)
    except Exception as e:  # keep the paper visible to admins with the reason
        db.rollback()
        paper = db.get(Paper, paper_id)
        paper.status, paper.error = "failed", str(e)[:1000]
        db.commit()
        raise
