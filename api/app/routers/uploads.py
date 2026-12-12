"""Student paper submissions (crowdsourcing). They wait for admin approval before processing."""
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import Enrollment, Paper, ReviewCard, User
from .auth import bot_auth

router = APIRouter(tags=["uploads"])


@router.post("/papers/submit")
def submit_paper(file: UploadFile = File(...), course_id: int | None = Form(None),
                 term: str = Form(""), db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".pdf", ".png", ".jpg", ".jpeg"}:
        raise HTTPException(422, "Upload a PDF, PNG or JPG file")
    dest_dir = Path(get_settings().upload_dir) / "papers"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex}{ext}"
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    paper = Paper(course_id=course_id, term=term, source=f"student:{user.id}", file_path=str(dest),
                  status="submitted", uploaded_by=user.id)
    db.add(paper)
    log_event(db, user.id, "paper_submitted")
    db.commit()
    return {"paper_id": paper.id, "status": "submitted"}


@router.get("/bot/digest", dependencies=[Depends(bot_auth)])
def bot_digest(db: Session = Depends(get_db)):
    """One row per Bale-linked student: due review cards and days to the nearest exam."""
    now = datetime.now(timezone.utc)
    out = []
    for u in db.scalars(select(User).where(User.bale_chat_id.is_not(None))):
        due = db.scalar(select(func.count(ReviewCard.id)).where(
            ReviewCard.user_id == u.id, ReviewCard.due <= now)) or 0
        dates = [e.exam_date for e in db.scalars(select(Enrollment).where(
            Enrollment.user_id == u.id, Enrollment.exam_date.is_not(None)))]
        dates = [d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d for d in dates]
        future = [(d - now).days for d in dates if d >= now]
        out.append({"chat_id": u.bale_chat_id, "due_cards": due,
                    "days_to_exam": min(future) if future else None})
    return out
