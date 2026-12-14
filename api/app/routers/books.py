"""Admin: a course's textbook. Students never see these pages; they only get page numbers."""
import shutil
import uuid
from pathlib import Path

import pymupdf
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import jobs, services
from ..config import get_settings
from ..db import get_db
from ..deps import admin_user
from ..llm.client import get_llm
from ..models import BookChunk, BookJob, Course
from ..pipeline import book

router = APIRouter(prefix="/admin", tags=["textbooks"], dependencies=[Depends(admin_user)])


class PageText(BaseModel):
    text: str = Field(max_length=20000)


def _course(db: Session, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Course not found")
    return course


def _job(db: Session, job: BookJob) -> dict:
    return {"id": job.id, "course_id": job.course_id, "course": db.get(Course, job.course_id).title,
            "file_name": job.file_name, "status": job.status, "total_pages": job.total_pages,
            "done_pages": job.done_pages, "ocr_pages": job.ocr_pages, "empty_pages": job.empty_pages,
            "error": job.error, "created_at": services.aware(job.created_at)}


def _busy(db: Session, course_id: int) -> bool:
    return db.scalar(select(BookJob.id).where(
        BookJob.course_id == course_id, BookJob.status.in_(["queued", "running"]))) is not None


@router.get("/courses/{course_id}/book")
def summary(course_id: int, db: Session = Depends(get_db)):
    _course(db, course_id)
    numbers = list(db.scalars(select(BookChunk.page).where(BookChunk.course_id == course_id)
                              .distinct().order_by(BookChunk.page)))
    last = db.scalar(select(BookJob).where(BookJob.course_id == course_id).order_by(BookJob.id.desc()))
    return {"pages": numbers, "job": _job(db, last) if last else None}


@router.post("/courses/{course_id}/book")
def set_pages(course_id: int, pages: list[str] = Body(...), db: Session = Depends(get_db)):
    """The textbook as text, one string per page (page numbers start at 1). Replaces the old one."""
    _course(db, course_id)
    n = book.store(db, get_llm(), course_id, {i: book.tidy(t) for i, t in enumerate(pages, 1) if t.strip()})
    db.commit()
    return {"chunks": n}


@router.post("/courses/{course_id}/book/file")
def upload(course_id: int, file: UploadFile = File(...), first_page: int = Form(1, ge=1),
           force_ocr: bool = Form(False), db: Session = Depends(get_db)):
    _course(db, course_id)
    if _busy(db, course_id):
        raise HTTPException(409, "A textbook for this course is already being read")
    if Path(file.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(422, "Upload a PDF file")
    dest_dir = Path(get_settings().upload_dir) / "books"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex}.pdf"
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    try:
        with pymupdf.open(dest) as doc:
            if not doc.is_pdf or first_page > len(doc):
                raise ValueError
    except Exception as e:  # pymupdf raises several types for damaged files
        dest.unlink(missing_ok=True)
        raise HTTPException(422, "That file can't be read, or the first page number is past its end") from e
    job = BookJob(course_id=course_id, file_name=Path(file.filename).name, file_path=str(dest),
                  first_page=first_page, force_ocr=force_ocr)
    db.add(job)
    db.commit()
    jobs.enqueue(jobs.job_book, job.id)
    db.refresh(job)
    return _job(db, job)


@router.get("/book-jobs")
def list_jobs(db: Session = Depends(get_db)):
    return [_job(db, j) for j in db.scalars(select(BookJob).order_by(BookJob.id.desc()).limit(30))]


@router.post("/book-jobs/{job_id}/cancel")
def cancel(job_id: int, db: Session = Depends(get_db)):
    job = db.get(BookJob, job_id)
    if not job or job.status not in ("queued", "running"):
        raise HTTPException(409, "That job isn't running")
    job.status = "cancelled"
    db.commit()
    return _job(db, job)


@router.post("/book-jobs/{job_id}/retry")
def retry(job_id: int, db: Session = Depends(get_db)):
    job = db.get(BookJob, job_id)
    if not job or job.status not in ("failed", "cancelled") or _busy(db, job.course_id):
        raise HTTPException(409, "That job can't be restarted now")
    if not Path(job.file_path).exists():
        raise HTTPException(409, "The file is gone; upload it again")
    job.status, job.finished_at = "queued", None
    db.commit()
    jobs.enqueue(jobs.job_book, job.id)
    db.refresh(job)
    return _job(db, job)


def _chunks(db: Session, course_id: int, page: int) -> list[BookChunk]:
    return list(db.scalars(select(BookChunk).where(
        BookChunk.course_id == course_id, BookChunk.page == page).order_by(BookChunk.id)))


@router.get("/courses/{course_id}/book/pages/{page}")
def read(course_id: int, page: int, db: Session = Depends(get_db)):
    chunks = _chunks(db, course_id, page)
    if not chunks:
        raise HTTPException(404, "No text for that page")
    return {"page": page, "text": "\n".join(c.text for c in chunks)}


@router.put("/courses/{course_id}/book/pages/{page}")
def correct(course_id: int, page: int, body: PageText, db: Session = Depends(get_db)):
    """Fix what OCR got wrong. An empty text removes the page."""
    if not _chunks(db, course_id, page):
        raise HTTPException(404, "No text for that page")
    db.execute(delete(BookChunk).where(BookChunk.course_id == course_id, BookChunk.page == page))
    parts = book.passages(book.tidy(body.text))
    if parts:
        for part, v in zip(parts, get_llm().embed(parts), strict=True):
            db.add(BookChunk(course_id=course_id, page=page, text=part, embedding=v))
    db.commit()
    return {"ok": True}


@router.delete("/courses/{course_id}/book")
def remove(course_id: int, db: Session = Depends(get_db)):
    if _busy(db, course_id):
        raise HTTPException(409, "Cancel the running job first")
    n = db.scalar(select(func.count(BookChunk.id)).where(BookChunk.course_id == course_id))
    db.execute(delete(BookChunk).where(BookChunk.course_id == course_id))
    db.commit()
    return {"removed": n}
