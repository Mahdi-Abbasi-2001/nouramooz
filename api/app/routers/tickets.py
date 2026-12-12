"""Requests to the admins. Only admins upload and parse papers; everyone else asks here."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_db
from ..deps import admin_user, current_user
from ..events import log_event
from ..models import Teacher, Ticket, User

router = APIRouter(tags=["tickets"])
MAX_OPEN_PER_USER = 5


class NewTicket(BaseModel):
    course_name: str = Field(min_length=2, max_length=200)
    message: str = Field(default="", max_length=2000)


class Decision(BaseModel):
    status: str = Field(pattern="^(open|done|rejected)$")
    reply: str = Field(default="", max_length=2000)


def _out(t: Ticket) -> dict:
    return {"id": t.id, "course_name": t.course_name, "message": t.message, "status": t.status,
            "reply": t.reply, "created_at": services.aware(t.created_at)}


@router.post("/tickets")
def create(body: NewTicket, db: Session = Depends(get_db), user: User = Depends(current_user)):
    waiting = db.scalar(select(func.count(Ticket.id)).where(Ticket.user_id == user.id,
                                                            Ticket.status == "open"))
    if waiting >= MAX_OPEN_PER_USER:
        raise HTTPException(429, "You already have several requests waiting")
    t = Ticket(user_id=user.id, course_name=body.course_name.strip(), message=body.message.strip())
    db.add(t)
    log_event(db, user.id, "ticket_created")
    db.commit()
    return _out(t)


@router.get("/tickets/mine")
def mine(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [_out(t) for t in db.scalars(select(Ticket).where(Ticket.user_id == user.id)
                                        .order_by(Ticket.id.desc()))]


@router.get("/admin/tickets", dependencies=[Depends(admin_user)])
def all_tickets(status: str = "open", db: Session = Depends(get_db)):
    out = []
    for t in db.scalars(select(Ticket).where(Ticket.status == status).order_by(Ticket.id).limit(200)):
        u = db.get(User, t.user_id)
        out.append({**_out(t), "name": u.nickname, "phone": u.phone,
                    "role": "teacher" if db.get(Teacher, u.id) else "student"})
    return out


@router.patch("/admin/tickets/{ticket_id}", dependencies=[Depends(admin_user)])
def decide(ticket_id: int, body: Decision, db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Request not found")
    t.status, t.reply = body.status, body.reply.strip()
    db.commit()
    return _out(t)
