"""Teacher dashboard: own classes and the activity of students who joined them, per class course."""
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_db
from ..deps import teacher_user
from ..models import (
    Answer,
    ClassMember,
    ClassRoom,
    Course,
    ExamAttempt,
    Question,
    Topic,
    User,
)

router = APIRouter(prefix="/teacher", tags=["teacher"])


class NewClass(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    course_id: int


def _own(db: Session, class_id: int, teacher: User) -> ClassRoom:
    c = db.get(ClassRoom, class_id)
    if not c or c.teacher_id != teacher.id:
        raise HTTPException(404, "Class not found")
    return c


def _masked(phone: str) -> str:
    return f"{phone[:4]}***{phone[-4:]}"


def _activity(db: Session, user_id: int, course_id: int) -> dict:
    """What one student did in one course. Nothing from other courses."""
    exams = db.scalar(select(func.count(ExamAttempt.id)).where(
        ExamAttempt.user_id == user_id, ExamAttempt.course_id == course_id,
        ExamAttempt.finished_at.is_not(None)))
    score = db.scalar(select(func.avg(ExamAttempt.score)).where(
        ExamAttempt.user_id == user_id, ExamAttempt.course_id == course_id,
        ExamAttempt.finished_at.is_not(None)))
    rows = db.execute(
        select(Answer.is_correct, Answer.answered_at).join(ExamAttempt, ExamAttempt.id == Answer.attempt_id)
        .where(ExamAttempt.user_id == user_id, ExamAttempt.course_id == course_id,
               Answer.chosen_index.is_not(None))).all()
    last = max((services.aware(at) for _, at in rows), default=None)
    return {"exams_finished": exams, "average_score": round(score, 1) if score is not None else None,
            "answers": len(rows),
            "accuracy": round(sum(ok for ok, _ in rows) / len(rows), 3) if rows else None,
            "readiness": services.readiness(db, user_id, course_id), "last_active": last}


@router.get("/classes")
def classes(db: Session = Depends(get_db), teacher: User = Depends(teacher_user)):
    out = []
    for c in db.scalars(select(ClassRoom).where(ClassRoom.teacher_id == teacher.id)
                        .order_by(ClassRoom.id.desc())):
        n = db.scalar(select(func.count(ClassMember.id)).where(ClassMember.class_id == c.id))
        out.append({"id": c.id, "title": c.title, "code": c.code, "students": n,
                    "course_id": c.course_id, "course": db.get(Course, c.course_id).title})
    return out


@router.post("/classes")
def create_class(body: NewClass, db: Session = Depends(get_db), teacher: User = Depends(teacher_user)):
    if not db.get(Course, body.course_id):
        raise HTTPException(404, "Course not found")
    c = ClassRoom(teacher_id=teacher.id, course_id=body.course_id, title=body.title,
                  code=secrets.token_hex(3).upper())
    db.add(c)
    db.commit()
    return {"id": c.id, "code": c.code}


@router.get("/classes/{class_id}/students")
def students(class_id: int, db: Session = Depends(get_db), teacher: User = Depends(teacher_user)):
    c = _own(db, class_id, teacher)
    out = []
    for m in db.scalars(select(ClassMember).where(ClassMember.class_id == c.id)):
        u = db.get(User, m.user_id)
        out.append({"id": u.id, "name": u.nickname, "phone": _masked(u.phone),
                    "joined_at": services.aware(m.joined_at), **_activity(db, u.id, c.course_id)})
    return sorted(out, key=lambda s: s["name"])


@router.get("/classes/{class_id}/weak-topics")
def weak_topics(class_id: int, db: Session = Depends(get_db), teacher: User = Depends(teacher_user)):
    """The three topics this class gets wrong most, in the class's course only."""
    c = _own(db, class_id, teacher)
    members = select(ClassMember.user_id).where(ClassMember.class_id == c.id)
    rows = db.execute(
        select(Topic.title, Answer.is_correct)
        .join(Question, Question.topic_id == Topic.id).join(Answer, Answer.question_id == Question.id)
        .join(ExamAttempt, ExamAttempt.id == Answer.attempt_id)
        .where(ExamAttempt.user_id.in_(members), ExamAttempt.course_id == c.course_id,
               Answer.chosen_index.is_not(None))).all()
    topics: dict[str, list[bool]] = {}
    for title, ok in rows:
        topics.setdefault(title, []).append(bool(ok))
    out = [{"topic": t, "answered": len(v), "accuracy": round(sum(v) / len(v), 2)}
           for t, v in topics.items()]
    return sorted(out, key=lambda r: (r["accuracy"], -r["answered"]))[:3]


@router.get("/classes/{class_id}/students/{user_id}")
def student(class_id: int, user_id: int, db: Session = Depends(get_db),
            teacher: User = Depends(teacher_user)):
    c = _own(db, class_id, teacher)
    if not db.scalar(select(ClassMember).where(ClassMember.class_id == c.id,
                                               ClassMember.user_id == user_id)):
        raise HTTPException(404, "That student isn't in this class")
    attempts = db.scalars(select(ExamAttempt).where(
        ExamAttempt.user_id == user_id, ExamAttempt.course_id == c.course_id,
        ExamAttempt.finished_at.is_not(None)).order_by(ExamAttempt.finished_at.desc()).limit(20))
    exams = [{"kind": a.kind, "score": a.score, "questions": len(a.question_ids),
              "finished_at": services.aware(a.finished_at)} for a in attempts]
    rows = db.execute(
        select(Topic.title, Answer.is_correct)
        .join(Question, Question.topic_id == Topic.id).join(Answer, Answer.question_id == Question.id)
        .join(ExamAttempt, ExamAttempt.id == Answer.attempt_id)
        .where(ExamAttempt.user_id == user_id, ExamAttempt.course_id == c.course_id,
               Answer.chosen_index.is_not(None))).all()
    topics: dict[str, list[bool]] = {}
    for title, ok in rows:
        topics.setdefault(title, []).append(ok)
    u = db.get(User, user_id)
    return {"name": u.nickname, **_activity(db, user_id, c.course_id), "exams": exams,
            "topics": sorted(({"topic": t, "answered": len(v), "accuracy": round(sum(v) / len(v), 2)}
                              for t, v in topics.items()), key=lambda r: r["accuracy"])}


@router.delete("/classes/{class_id}/students/{user_id}")
def remove_student(class_id: int, user_id: int, db: Session = Depends(get_db),
                   teacher: User = Depends(teacher_user)):
    c = _own(db, class_id, teacher)
    m = db.scalar(select(ClassMember).where(ClassMember.class_id == c.id,
                                            ClassMember.user_id == user_id))
    if m:
        db.delete(m)
        db.commit()
    return {"ok": True}
