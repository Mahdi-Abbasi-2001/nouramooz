"""Textbook -> page texts -> searchable passages, each remembering its printed page number."""
import io
import re
import unicodedata
from pathlib import Path

import pymupdf
from PIL import Image
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..config import get_settings
from ..llm.client import LLM
from ..models import BookChunk, BookJob
from ..ocr import get_engine

PASSAGE = 1200  # characters; what the tutor shows the model of one passage
MIN_PAGE = 40  # less than this is a cover, a picture or a blank page
_COMMON = re.compile(r"(?<![\w])(و|در|به|از|که|را|است|این|با|برای|the|of|and|is|in)(?![\w])")


def tidy(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(str.maketrans("يك", "یک"))
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())


def usable(text: str) -> bool:
    """Is a PDF's own text layer real text? Persian PDFs often store it scrambled or reversed,
    and then the most common small words don't appear."""
    if len(text) < MIN_PAGE or text.count("�") > len(text) / 100:
        return False
    return len(_COMMON.findall(text)) >= max(2, len(text.split()) // 25)


def _pairs(text: str) -> set[tuple[str, str]]:
    """Neighbouring words, to compare word order between two readings."""
    words = re.findall(r"\w+", tidy(text).translate(str.maketrans("", "", "\u200c\u200e\u200f")))
    return set(zip(words, words[1:], strict=False))


def _render(page: pymupdf.Page) -> bytes:
    dpi = max(72, min(200, int(2200 * 72 / page.rect.width)))
    return page.get_pixmap(dpi=dpi).tobytes("png")


def _layer(page: pymupdf.Page) -> str:
    return tidy(page.get_text("text"))  # the file's own order; sorting by position reverses Persian lines


def layer_trusted(doc: pymupdf.Document, indexes: range) -> bool:
    """Some PDFs store Persian words backwards, which looks fine word by word. OCR up to three pages
    spread through the book and see whether the two readings put words in the same order."""
    candidates = [i for i in indexes if re.search("[\u0600-\u06ff]", _layer(doc[i])) and usable(_layer(doc[i]))]
    if not candidates:
        return True  # nothing Persian to get backwards
    sample = sorted({candidates[len(candidates) * k // 4] for k in (1, 2, 3)})
    scores = []
    for i in sample:
        seen = _pairs(ocr_page(_render(doc[i])))
        if seen:
            scores.append(len(seen & _pairs(_layer(doc[i]))) / len(seen))
    return bool(scores) and sum(scores) / len(scores) >= 0.35


def ocr_page(png: bytes) -> str:
    s = get_settings()
    if s.ocr_engine == "tesseract":
        import pytesseract

        # one plain reading: the two-pass watermark trick used for exam papers would double the text
        return pytesseract.image_to_string(Image.open(io.BytesIO(png)).convert("L"), lang="fas+eng")
    return get_engine().read(png)


def read_page(page: pymupdf.Page, force_ocr: bool) -> tuple[str, bool]:
    """(text, was OCR used)"""
    if not force_ocr:
        text = _layer(page)
        if usable(text):
            return text, False
        if len(text) < MIN_PAGE and not page.get_images() and not page.get_drawings():
            return "", False  # truly blank
    return tidy(ocr_page(_render(page))), True


def passages(text: str) -> list[str]:
    """Split a page at line breaks (or, for one huge line, at spaces)."""
    out, current = [], ""
    for line in text.splitlines():
        while len(line) > PASSAGE:
            cut = line.rfind(" ", 0, PASSAGE)
            cut = cut if cut > 0 else PASSAGE
            line, head = line[cut:].strip(), line[:cut]
            out, current = [*out, *filter(None, [current]), head], ""
        if current and len(current) + len(line) + 1 > PASSAGE:
            out, current = [*out, current], ""
        current = f"{current}\n{line}" if current else line
    return [*out, current] if current else out


def store(db: Session, llm: LLM, course_id: int, pages: dict[int, str]) -> int:
    """Replace the course's textbook with these pages. The caller commits."""
    chunks = [BookChunk(course_id=course_id, page=n, text=part)
              for n, text in sorted(pages.items()) for part in passages(text)]
    for i in range(0, len(chunks), 64):
        batch = chunks[i : i + 64]
        for c, v in zip(batch, llm.embed([c.text for c in batch]), strict=True):
            c.embedding = v
    db.execute(delete(BookChunk).where(BookChunk.course_id == course_id))
    db.add_all(chunks)
    return len(chunks)


def process(db: Session, llm: LLM, job: BookJob) -> None:
    """Read every page; the old book stays in place until the new one is complete."""
    pages: dict[int, str] = {}
    with pymupdf.open(job.file_path) as doc:
        if job.first_page > len(doc):
            raise ValueError(f"The file has only {len(doc)} pages")
        job.total_pages = len(doc) - job.first_page + 1
        db.commit()
        indexes = range(job.first_page - 1, len(doc))
        force_ocr = job.force_ocr or not layer_trusted(doc, indexes)
        for number, index in enumerate(indexes, start=1):
            db.refresh(job)
            if job.status == "cancelled":
                return
            text, used_ocr = read_page(doc[index], force_ocr)
            if len(text) >= MIN_PAGE:
                pages[number] = text
            else:
                job.empty_pages += 1
            job.ocr_pages += used_ocr
            job.done_pages = number
            db.commit()
    if not pages:
        raise ValueError("No readable text was found in this file")
    store(db, llm, job.course_id, pages)
    job.status = "done"
    db.commit()
    Path(job.file_path).unlink(missing_ok=True)  # only the passages are kept
