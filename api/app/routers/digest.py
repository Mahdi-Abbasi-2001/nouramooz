"""Bale reminders: the bot's outbox and the student's settings."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import reminders
from ..db import get_db
from ..deps import current_user
from ..models import User
from .auth import bot_auth

router = APIRouter(tags=["reminders"])


class Sent(BaseModel):
    chat_id: str
    key: str = Field(max_length=60)


class Prefs(BaseModel):
    daily: bool
    hour: int = Field(ge=reminders.QUIET_UNTIL, le=reminders.QUIET_FROM - 1)
    classes: bool
    replies: bool
    groups: bool | None = None  # left as it is when not sent


def _view(db: Session, p) -> dict:
    return {"daily": p.daily, "hour": p.hour, "classes": p.classes, "replies": p.replies,
            "groups": reminders.groups_on(db, p.user_id)}


@router.get("/bot/outbox", dependencies=[Depends(bot_auth)])
def outbox(db: Session = Depends(get_db)):
    return reminders.pending(db, datetime.now(timezone.utc))


@router.post("/bot/outbox/sent", dependencies=[Depends(bot_auth)])
def sent(body: list[Sent], db: Session = Depends(get_db)):
    for item in body:
        reminders.mark_sent(db, item.chat_id, item.key)
        db.flush()
    db.commit()
    return {"ok": True}


@router.post("/bot/reminders", dependencies=[Depends(bot_auth)])
def switch(chat_id: str, on: bool, db: Session = Depends(get_db)):
    """/stop and /resume in the bot: all reminders at once."""
    user = db.scalar(select(User).where(User.bale_chat_id == chat_id))
    if not user:
        raise HTTPException(404, "Not linked")
    p = reminders.prefs(db, user.id)
    p.daily = p.classes = p.replies = on
    db.add(p)
    reminders.set_groups(db, user.id, on)
    db.commit()
    return _view(db, p)


@router.get("/me/reminders")
def mine(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"linked": bool(user.bale_chat_id), **_view(db, reminders.prefs(db, user.id))}


@router.put("/me/reminders")
def save(body: Prefs, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = reminders.prefs(db, user.id)
    p.daily, p.hour, p.classes, p.replies = body.daily, body.hour, body.classes, body.replies
    db.add(p)
    if body.groups is not None:
        reminders.set_groups(db, user.id, body.groups)
    db.commit()
    return _view(db, p)


@router.delete("/me/bale")
def unlink(db: Session = Depends(get_db), user: User = Depends(current_user)):
    user.bale_chat_id = user.link_code = None
    db.commit()
    return {"ok": True}
