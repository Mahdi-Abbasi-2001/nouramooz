"""The student's own overview: profile, courses at a glance, recent exams and classes."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import progress, services
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import (
    ClassMember,
    ClassRoom,
    Course,
    Enrollment,
    ExamAttempt,
    ReviewCard,
    User,
)

router = APIRouter(prefix="/me", tags=["me"])


class Profile(BaseModel):
    nickname: str = Field(min_length=2, max_length=60)


class Join(BaseModel):
    code: str = Field(min_length=4, max_length=12)


@router.patch("")
def update_profile(body: Profile, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user.nickname = body.nickname.strip()
    db.commit()
    return {"ok": True}


def _top_topics(db: Session, course_id: int) -> dict:
    """The three topics that come up in the most terms, for the dashboard."""
    m = services.topic_map(db, course_id)
    named = [t for t in m["topics"] if t["topic_id"] is not None]
    return {"term_count": len(m["terms"]),
            "top_topics": [{"id": t["topic_id"], "title": t["title"], "terms": t["terms_present"]}
                           for t in named[:3]]}


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = datetime.now(timezone.utc)
    courses = []
    for e in db.scalars(select(Enrollment).where(Enrollment.user_id == user.id)):
        course = db.get(Course, e.course_id)
        exam = services.aware(e.exam_date)
        due = db.scalar(select(func.count(ReviewCard.id)).where(
            ReviewCard.user_id == user.id, ReviewCard.course_id == course.id, ReviewCard.due <= now))
        courses.append({"id": course.id, "title": course.title, "due_cards": due,
                        "days_left": (exam - now).days if exam and exam > now else None,
                        "readiness": services.readiness(db, user.id, course.id),
                        **_top_topics(db, course.id)})
    attempts = db.scalars(select(ExamAttempt).where(
        ExamAttempt.user_id == user.id, ExamAttempt.finished_at.is_not(None))
        .order_by(ExamAttempt.finished_at.desc()).limit(8))
    recent = [{"course": db.get(Course, a.course_id).title, "kind": a.kind, "score": a.score,
               "finished_at": services.aware(a.finished_at)} for a in attempts]
    classes = []
    for m in db.scalars(select(ClassMember).where(ClassMember.user_id == user.id)):
        c = db.get(ClassRoom, m.class_id)
        classes.append({"id": c.id, "title": c.title, "course": db.get(Course, c.course_id).title})
    return {"nickname": user.nickname, "streak": progress.streak(db, user.id), "courses": courses, "recent_exams": recent, "classes": classes}


@router.post("/classes")
def join_class(body: Join, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.scalar(select(ClassRoom).where(ClassRoom.code == body.code.strip().upper()))
    if not c:
        raise HTTPException(404, "No class with that code")
    if not user.nickname:
        raise HTTPException(409, "Set your name first so your teacher can recognise you")
    if not db.scalar(select(ClassMember).where(ClassMember.class_id == c.id,
                                               ClassMember.user_id == user.id)):
        db.add(ClassMember(class_id=c.id, user_id=user.id))
    if not db.scalar(select(Enrollment).where(Enrollment.user_id == user.id,
                                              Enrollment.course_id == c.course_id)):
        db.add(Enrollment(user_id=user.id, course_id=c.course_id))
    log_event(db, user.id, "class_join", class_id=c.id)
    db.commit()
    return {"class_id": c.id, "title": c.title}


@router.delete("/classes/{class_id}")
def leave_class(class_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    m = db.scalar(select(ClassMember).where(ClassMember.class_id == class_id,
                                            ClassMember.user_id == user.id))
    if m:
        db.delete(m)
        db.commit()
    return {"ok": True}
