"""Daily reminder data for the Bale bot."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Enrollment, ReviewCard, User
from .auth import bot_auth

router = APIRouter(tags=["bot"])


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
