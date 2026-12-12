"""Questions and answers on topics, class announcements, and their moderation."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_db
from ..deps import admin_user, current_user, teacher_user
from ..events import log_event
from ..models import (
    Announcement,
    ClassMember,
    ClassRoom,
    Post,
    PostReport,
    Teacher,
    Topic,
    User,
    now,
)
from .teacher import _own

router = APIRouter(tags=["community"])

DAILY_POSTS = 20
HIDE_AFTER_REPORTS = 3


class NewPost(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    parent_id: int | None = None


class Text(BaseModel):
    text: str = Field(min_length=2, max_length=1000)


def _author(db: Session, user_id: int) -> dict:
    """A name and a role. Never a phone number."""
    u = db.get(User, user_id)
    role = "admin" if u.is_admin else "teacher" if db.get(Teacher, u.id) else "student"
    return {"name": u.nickname or "دانشجو", "role": role}


def _post(db: Session, p: Post, viewer: User) -> dict:
    return {"id": p.id, "text": p.text, "accepted": p.accepted, "mine": p.user_id == viewer.id,
            "created_at": services.aware(p.created_at), **_author(db, p.user_id)}


def _thread(db: Session, q: Post, viewer: User) -> dict:
    answers = db.scalars(select(Post).where(Post.parent_id == q.id, Post.hidden.is_(False))
                         .order_by(Post.accepted.desc(), Post.id)).all()
    return {**_post(db, q, viewer), "topic_id": q.topic_id,
            "answers": [_post(db, a, viewer) for a in answers]}


def _can_moderate(db: Session, user: User) -> bool:
    return user.is_admin or db.get(Teacher, user.id) is not None


@router.get("/topics/{topic_id}/posts")
def posts(topic_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Post).where(Post.topic_id == topic_id, Post.parent_id.is_(None),
                                         Post.hidden.is_(False)).order_by(Post.id.desc()).limit(50))
    return [_thread(db, q, user) for q in rows]


@router.post("/topics/{topic_id}/posts")
def add_post(topic_id: int, body: NewPost, db: Session = Depends(get_db),
             user: User = Depends(current_user)):
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found")
    if not user.nickname:
        raise HTTPException(409, "Set your name first")
    if body.parent_id:
        parent = db.get(Post, body.parent_id)
        if not parent or parent.topic_id != topic_id or parent.parent_id or parent.hidden:
            raise HTTPException(404, "Question not found")
    today = db.scalar(select(func.count(Post.id)).where(
        Post.user_id == user.id, Post.created_at >= now() - timedelta(days=1)))
    if today >= DAILY_POSTS:
        raise HTTPException(429, "You've reached today's posting limit")
    p = Post(topic_id=topic.id, course_id=topic.course_id, user_id=user.id,
             parent_id=body.parent_id, text=body.text.strip())
    db.add(p)
    log_event(db, user.id, "post", topic_id=topic.id)
    db.commit()
    return {"id": p.id}


@router.post("/posts/{post_id}/accept")
def accept(post_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The asker, a teacher or an admin marks the answer that solved it."""
    a = db.get(Post, post_id)
    if not a or not a.parent_id or a.hidden:
        raise HTTPException(404, "Answer not found")
    question = db.get(Post, a.parent_id)
    if question.user_id != user.id and not _can_moderate(db, user):
        raise HTTPException(403, "Only the person who asked can do that")
    for other in db.scalars(select(Post).where(Post.parent_id == question.id)):
        other.accepted = other.id == a.id
    db.commit()
    return {"ok": True}


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = db.get(Post, post_id)
    if not p or (p.user_id != user.id and not user.is_admin):
        raise HTTPException(404, "Post not found")
    p.hidden = True
    db.commit()
    return {"ok": True}


@router.post("/posts/{post_id}/report")
def report(post_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = db.get(Post, post_id)
    if not p or p.hidden:
        raise HTTPException(404, "Post not found")
    if not db.scalar(select(PostReport).where(PostReport.post_id == p.id, PostReport.user_id == user.id)):
        db.add(PostReport(post_id=p.id, user_id=user.id))
        db.flush()
        n = db.scalar(select(func.count(PostReport.id)).where(PostReport.post_id == p.id,
                                                              PostReport.resolved.is_(False)))
        if n >= HIDE_AFTER_REPORTS:  # enough people object: hide until an admin looks
            p.hidden = True
        db.commit()
    return {"ok": True}


@router.get("/admin/posts")
def reported_posts(db: Session = Depends(get_db), _admin: User = Depends(admin_user)):
    rows = db.execute(select(PostReport.post_id, func.count(PostReport.id))
                      .where(PostReport.resolved.is_(False)).group_by(PostReport.post_id)).all()
    out = []
    for post_id, n in rows:
        p = db.get(Post, post_id)
        out.append({"id": p.id, "text": p.text, "hidden": p.hidden, "reports": n,
                    **_author(db, p.user_id)})
    return out


@router.patch("/admin/posts/{post_id}")
def moderate(post_id: int, hidden: bool, db: Session = Depends(get_db),
             _admin: User = Depends(admin_user)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    p.hidden = hidden
    for r in db.scalars(select(PostReport).where(PostReport.post_id == p.id)):
        r.resolved = True
    db.commit()
    return {"ok": True}


@router.get("/teacher/classes/{class_id}/questions")
def class_questions(class_id: int, db: Session = Depends(get_db), teacher: User = Depends(teacher_user)):
    """Unanswered topic questions in this class's course: where a teacher can help."""
    room = _own(db, class_id, teacher)
    answered = select(Post.parent_id).where(Post.parent_id.is_not(None), Post.hidden.is_(False))
    rows = db.scalars(select(Post).where(
        Post.course_id == room.course_id, Post.parent_id.is_(None), Post.hidden.is_(False),
        Post.id.not_in(answered)).order_by(Post.id.desc()).limit(10))
    return [{**_thread(db, q, teacher), "topic": t.title if (t := db.get(Topic, q.topic_id)) else ""}
            for q in rows]


# ---------- announcements ----------
@router.post("/teacher/classes/{class_id}/announcements")
def announce(class_id: int, body: Text, db: Session = Depends(get_db),
             teacher: User = Depends(teacher_user)):
    room = _own(db, class_id, teacher)
    a = Announcement(class_id=room.id, text=body.text.strip())
    db.add(a)
    db.commit()
    return {"id": a.id}


@router.get("/teacher/classes/{class_id}/announcements")
def announcements(class_id: int, db: Session = Depends(get_db), teacher: User = Depends(teacher_user)):
    room = _own(db, class_id, teacher)
    rows = db.scalars(select(Announcement).where(Announcement.class_id == room.id)
                      .order_by(Announcement.id.desc()).limit(20))
    return [{"id": a.id, "text": a.text, "created_at": services.aware(a.created_at)} for a in rows]


@router.delete("/teacher/announcements/{announcement_id}")
def remove_announcement(announcement_id: int, db: Session = Depends(get_db),
                        teacher: User = Depends(teacher_user)):
    a = db.get(Announcement, announcement_id)
    if not a:
        raise HTTPException(404, "Announcement not found")
    _own(db, a.class_id, teacher)
    db.delete(a)
    db.commit()
    return {"ok": True}


@router.get("/me/announcements")
def my_announcements(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(
        select(Announcement, ClassRoom.title).join(ClassRoom, ClassRoom.id == Announcement.class_id)
        .join(ClassMember, ClassMember.class_id == ClassRoom.id)
        .where(ClassMember.user_id == user.id, Announcement.created_at >= now() - timedelta(days=30))
        .order_by(Announcement.id.desc()).limit(10)).all()
    return [{"id": a.id, "class": title, "text": a.text, "created_at": services.aware(a.created_at)}
            for a, title in rows]
