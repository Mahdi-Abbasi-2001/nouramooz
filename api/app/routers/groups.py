"""Study groups and students' shared notes."""
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_db
from ..deps import admin_user, current_user
from ..events import log_event
from ..models import (
    Answer,
    ContentReport,
    Course,
    ExamAttempt,
    GroupMember,
    GroupMessage,
    Note,
    NoteVote,
    StudyGroup,
    Topic,
    User,
    now,
)
from .community import HIDE_AFTER_REPORTS, _author

router = APIRouter(tags=["groups"])

MAX_MEMBERS = 30
MAX_OWNED = 5
DAILY_MESSAGES = 100
DAILY_NOTES = 10
KINDS = {"note": Note, "message": GroupMessage}


class NewGroup(BaseModel):
    course_id: int
    name: str = Field(min_length=3, max_length=80)
    about: str = Field(default="", max_length=300)
    private: bool = False


class Join(BaseModel):
    code: str


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class NewNote(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    body: str = Field(min_length=10, max_length=5000)
    group_id: int | None = None


def _named(user: User) -> None:
    if not user.nickname:
        raise HTTPException(409, "Set your name first")


def _membership(db: Session, group_id: int, user_id: int) -> GroupMember | None:
    return db.scalar(select(GroupMember).where(GroupMember.group_id == group_id,
                                               GroupMember.user_id == user_id))


def _mine(db: Session, group_id: int, user: User) -> StudyGroup:
    """The group, only for its members. Others can't tell whether it exists."""
    g = db.get(StudyGroup, group_id)
    if not g or not _membership(db, group_id, user.id):
        raise HTTPException(404, "Group not found")
    return g


def _size(db: Session, group_id: int) -> int:
    return db.scalar(select(func.count(GroupMember.id)).where(GroupMember.group_id == group_id))


def _card(db: Session, g: StudyGroup) -> dict:
    return {"id": g.id, "name": g.name, "about": g.about, "private": g.private,
            "course_id": g.course_id, "course": db.get(Course, g.course_id).title,
            "members": _size(db, g.id), "full": _size(db, g.id) >= MAX_MEMBERS}


@router.get("/groups")
def groups(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """My groups, and open groups of my courses that I could join."""
    joined = set(db.scalars(select(GroupMember.group_id).where(GroupMember.user_id == user.id)))
    all_groups = db.scalars(select(StudyGroup).order_by(StudyGroup.id.desc())).all()
    return {"mine": [_card(db, g) for g in all_groups if g.id in joined],
            "open": [_card(db, g) for g in all_groups if g.id not in joined and not g.private][:30]}


def _add(db: Session, g: StudyGroup, user: User) -> None:
    if _membership(db, g.id, user.id):
        return
    if _size(db, g.id) >= MAX_MEMBERS:
        raise HTTPException(409, "That group is full")
    db.add(GroupMember(group_id=g.id, user_id=user.id))
    log_event(db, user.id, "group_join", group_id=g.id)


@router.post("/groups")
def create(body: NewGroup, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _named(user)
    if not db.get(Course, body.course_id):
        raise HTTPException(404, "Course not found")
    if db.scalar(select(func.count(StudyGroup.id)).where(StudyGroup.owner_id == user.id)) >= MAX_OWNED:
        raise HTTPException(409, "You already run the maximum number of groups")
    g = StudyGroup(course_id=body.course_id, owner_id=user.id, name=body.name.strip(),
                   about=body.about.strip(), private=body.private, code=secrets.token_hex(4).upper())
    db.add(g)
    db.flush()
    _add(db, g, user)
    db.commit()
    return {"id": g.id}


@router.post("/groups/join")
def join_by_code(body: Join, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _named(user)
    g = db.scalar(select(StudyGroup).where(StudyGroup.code == body.code.strip().upper()))
    if not g:
        raise HTTPException(404, "No group with that code")
    _add(db, g, user)
    db.commit()
    return {"id": g.id}


@router.post("/groups/{group_id}/join")
def join_open(group_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _named(user)
    g = db.get(StudyGroup, group_id)
    if not g or g.private:
        raise HTTPException(404, "Group not found")
    _add(db, g, user)
    db.commit()
    return {"id": g.id}


def _week_answers(db: Session, user_id: int, course_id: int) -> int:
    return db.scalar(select(func.count(Answer.id)).join(ExamAttempt, ExamAttempt.id == Answer.attempt_id)
                     .where(ExamAttempt.user_id == user_id, ExamAttempt.course_id == course_id,
                            Answer.chosen_index.is_not(None),
                            Answer.answered_at >= now() - timedelta(days=7)))


@router.get("/groups/{group_id}")
def group(group_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    g = _mine(db, group_id, user)
    owner = g.owner_id == user.id
    members = [{"id": m.user_id, **_author(db, m.user_id), "owner": m.user_id == g.owner_id,
                "me": m.user_id == user.id, "week": _week_answers(db, m.user_id, g.course_id)}
               for m in db.scalars(select(GroupMember).where(GroupMember.group_id == g.id))]
    messages = db.scalars(select(GroupMessage).where(
        GroupMessage.group_id == g.id, GroupMessage.hidden.is_(False))
        .order_by(GroupMessage.id.desc()).limit(100)).all()
    topics = db.scalars(select(Topic).where(Topic.course_id == g.course_id).order_by(Topic.id))
    return {**_card(db, g), "code": g.code, "owner": owner,
            "members": sorted(members, key=lambda m: -m["week"]),
            "messages": [{"id": m.id, "text": m.text, "mine": m.user_id == user.id,
                          "created_at": services.aware(m.created_at), **_author(db, m.user_id)}
                         for m in reversed(messages)],
            "topics": [{"id": t.id, "title": t.title} for t in topics],
            "notes": _notes(db, user, select(Note).where(Note.group_id == g.id))}


@router.post("/groups/{group_id}/messages")
def say(group_id: int, body: Message, db: Session = Depends(get_db), user: User = Depends(current_user)):
    g = _mine(db, group_id, user)
    today = db.scalar(select(func.count(GroupMessage.id)).where(
        GroupMessage.user_id == user.id, GroupMessage.created_at >= now() - timedelta(days=1)))
    if today >= DAILY_MESSAGES:
        raise HTTPException(429, "You've reached today's message limit")
    db.add(GroupMessage(group_id=g.id, user_id=user.id, text=body.text.strip()))
    db.commit()
    return {"ok": True}


def _drop_group(db: Session, g: StudyGroup) -> None:
    for model in (GroupMessage, Note, GroupMember):
        if model is Note:
            ids = list(db.scalars(select(Note.id).where(Note.group_id == g.id)))
            db.execute(delete(NoteVote).where(NoteVote.note_id.in_(ids)))
        db.execute(delete(model).where(model.group_id == g.id))
    db.delete(g)


@router.delete("/groups/{group_id}/members/{user_id}")
def leave(group_id: int, user_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Members leave; the owner can also remove others."""
    g = _mine(db, group_id, user)
    if user_id != user.id and g.owner_id != user.id:
        raise HTTPException(403, "Only the group owner can remove people")
    member = _membership(db, g.id, user_id)
    if member:
        db.delete(member)
        db.flush()
    if _size(db, g.id) == 0:
        _drop_group(db, g)
    elif g.owner_id == user_id:  # ownership passes to whoever has been there longest
        g.owner_id = db.scalar(select(GroupMember.user_id).where(GroupMember.group_id == g.id)
                               .order_by(GroupMember.joined_at, GroupMember.id).limit(1))
    if user_id != user.id:
        g.code = secrets.token_hex(4).upper()  # a removed person can't come back with the old code
        g.private = True
    db.commit()
    return {"ok": True}


# ---------- notes ----------
def _notes(db: Session, viewer: User, stmt) -> list[dict]:
    rows = db.scalars(stmt.where(Note.hidden.is_(False)).order_by(Note.id.desc()).limit(100)).all()
    out = []
    for n in rows:
        votes = db.scalar(select(func.count(NoteVote.id)).where(NoteVote.note_id == n.id))
        voted = db.scalar(select(NoteVote.id).where(NoteVote.note_id == n.id,
                                                    NoteVote.user_id == viewer.id)) is not None
        topic = db.get(Topic, n.topic_id)
        out.append({"id": n.id, "title": n.title, "body": n.body, "topic_id": n.topic_id,
                    "topic": topic.title if topic else "", "votes": votes, "voted": voted,
                    "mine": n.user_id == viewer.id, "created_at": services.aware(n.created_at),
                    **_author(db, n.user_id)})
    return sorted(out, key=lambda n: -n["votes"])


@router.get("/topics/{topic_id}/notes")
def topic_notes(topic_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Public notes only; group notes live on the group's page."""
    return _notes(db, user, select(Note).where(Note.topic_id == topic_id, Note.group_id.is_(None)))


@router.post("/topics/{topic_id}/notes")
def add_note(topic_id: int, body: NewNote, db: Session = Depends(get_db),
             user: User = Depends(current_user)):
    _named(user)
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found")
    if body.group_id and _mine(db, body.group_id, user).course_id != topic.course_id:
        raise HTTPException(422, "That topic belongs to another course")
    today = db.scalar(select(func.count(Note.id)).where(
        Note.user_id == user.id, Note.created_at >= now() - timedelta(days=1)))
    if today >= DAILY_NOTES:
        raise HTTPException(429, "You've reached today's note limit")
    n = Note(topic_id=topic.id, course_id=topic.course_id, user_id=user.id, group_id=body.group_id,
             title=body.title.strip(), body=body.body.strip())
    db.add(n)
    log_event(db, user.id, "note", topic_id=topic.id)
    db.commit()
    return {"id": n.id}


def _visible(db: Session, kind: str, ref_id: int, user: User):
    """A note or group message this user is allowed to see."""
    item = db.get(KINDS[kind], ref_id)
    if not item or item.hidden:
        raise HTTPException(404, "Not found")
    if item.group_id and not _membership(db, item.group_id, user.id):
        raise HTTPException(404, "Not found")
    return item


@router.post("/notes/{note_id}/vote")
def vote(note_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Marks a note helpful; again takes it back."""
    n = _visible(db, "note", note_id, user)
    if n.user_id == user.id:
        raise HTTPException(409, "You can't vote for your own note")
    existing = db.scalar(select(NoteVote).where(NoteVote.note_id == n.id, NoteVote.user_id == user.id))
    if existing:
        db.delete(existing)
    else:
        db.add(NoteVote(note_id=n.id, user_id=user.id))
    db.commit()
    return {"voted": not existing}


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    n = db.get(Note, note_id)
    if not n or (n.user_id != user.id and not user.is_admin):
        raise HTTPException(404, "Not found")
    n.hidden = True
    db.commit()
    return {"ok": True}


# ---------- reports and moderation ----------
@router.post("/reports/{kind}/{ref_id}")
def report(kind: str, ref_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if kind not in KINDS:
        raise HTTPException(404, "Not found")
    item = _visible(db, kind, ref_id, user)
    if not db.scalar(select(ContentReport).where(
            ContentReport.kind == kind, ContentReport.ref_id == ref_id, ContentReport.user_id == user.id)):
        db.add(ContentReport(kind=kind, ref_id=ref_id, user_id=user.id))
        db.flush()
        n = db.scalar(select(func.count(ContentReport.id)).where(
            ContentReport.kind == kind, ContentReport.ref_id == ref_id, ContentReport.resolved.is_(False)))
        if n >= HIDE_AFTER_REPORTS:
            item.hidden = True
        db.commit()
    return {"ok": True}


@router.get("/admin/content")
def reported(db: Session = Depends(get_db), _admin: User = Depends(admin_user)):
    rows = db.execute(select(ContentReport.kind, ContentReport.ref_id, func.count(ContentReport.id))
                      .where(ContentReport.resolved.is_(False))
                      .group_by(ContentReport.kind, ContentReport.ref_id)).all()
    out = []
    for kind, ref_id, count in rows:
        item = db.get(KINDS[kind], ref_id)
        if item:
            text = f"{item.title}\n{item.body}" if kind == "note" else item.text
            out.append({"kind": kind, "id": ref_id, "text": text, "hidden": item.hidden,
                        "reports": count, **_author(db, item.user_id)})
    return out


@router.patch("/admin/content/{kind}/{ref_id}")
def moderate(kind: str, ref_id: int, hidden: bool, db: Session = Depends(get_db),
             _admin: User = Depends(admin_user)):
    item = db.get(KINDS[kind], ref_id) if kind in KINDS else None
    if not item:
        raise HTTPException(404, "Not found")
    item.hidden = hidden
    for r in db.scalars(select(ContentReport).where(ContentReport.kind == kind,
                                                    ContentReport.ref_id == ref_id)):
        r.resolved = True
    db.commit()
    return {"ok": True}
