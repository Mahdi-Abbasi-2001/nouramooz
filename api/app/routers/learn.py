"""Topic pages and the tutor."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import services, tutor
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..llm.client import get_llm
from ..models import Course, Lesson, Question, Topic, TutorMessage, User, now

router = APIRouter(tags=["learn"])


def _topic(db: Session, topic_id: int) -> Topic:
    t = db.get(Topic, topic_id)
    if not t:
        raise HTTPException(404, "Topic not found")
    return t


@router.get("/topics/{topic_id}")
def topic_page(topic_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    t = _topic(db, topic_id)
    qs = db.scalars(services.approved(t.course_id).where(Question.topic_id == t.id)).all()
    latest = services.latest_answers(db, user.id, t.course_id, {q.id for q in qs})
    terms = db.scalars(select(func.count(func.distinct(Question.term))).where(
        Question.course_id == t.course_id, Question.status == "approved", Question.term != "")).one()
    counts = services.repeat_counts(db, t.course_id)
    seen: set[int] = set()
    frequent = []
    for q in sorted(qs, key=lambda q: -counts.get(q.repeat_group_id, 1)):
        if q.repeat_group_id in seen or q.correct_index is None or counts.get(q.repeat_group_id, 1) < 2:
            continue
        seen.add(q.repeat_group_id)
        frequent.append({**services.to_out(q, counts).model_dump(), "correct_index": q.correct_index})
        if len(frequent) == 5:
            break
    lesson = db.get(Lesson, t.id)
    answered = [latest[q.id][1] for q in qs if q.id in latest]
    log_event(db, user.id, "view_topic", topic_id=t.id)
    db.commit()
    return {"id": t.id, "title": t.title, "course_id": t.course_id, "course": t.course.title,
            "questions": len(qs), "terms_present": len({q.term for q in qs if q.term}), "term_count": terms,
            "mine": {"answered": len(answered), "missed": answered.count(False),
                     "accuracy": round(sum(answered) / len(answered), 2) if answered else None},
            "lesson": {"summary": lesson.summary, "points": lesson.points, "pitfalls": lesson.pitfalls}
            if lesson and lesson.status == "published" else None,
            "frequent": frequent}


class Ask(BaseModel):
    message: str = Field(min_length=2, max_length=1000)
    course_id: int | None = None
    topic_id: int | None = None
    question_id: int | None = None


def _used_today(db: Session, user_id: int) -> int:
    return db.scalar(select(func.count(TutorMessage.id)).where(
        TutorMessage.user_id == user_id, TutorMessage.role == "student",
        TutorMessage.created_at >= now() - timedelta(days=1)))


@router.get("/tutor/history")
def history(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(TutorMessage).where(
        TutorMessage.user_id == user.id, TutorMessage.course_id == course_id)
        .order_by(TutorMessage.id.desc()).limit(40)).all()
    return {"left_today": max(0, tutor.DAILY_LIMIT - _used_today(db, user.id)),
            "messages": [{"role": m.role, "text": m.text, "grounded": m.grounded} for m in reversed(rows)]}


@router.get("/tutor/suggestions")
def suggest(course_id: int, topic_id: int | None = None, question_id: int | None = None,
            db: Session = Depends(get_db), user: User = Depends(current_user)):
    question = db.get(Question, question_id) if question_id else None
    if question and question.status != "approved":
        question = None
    topic = db.get(Topic, topic_id) if topic_id else None
    if topic and topic.course_id != course_id:
        topic = None
    return tutor.suggestions(topic, question)


@router.post("/tutor/ask")
def ask(body: Ask, db: Session = Depends(get_db), user: User = Depends(current_user)):
    question = db.get(Question, body.question_id) if body.question_id else None
    if body.question_id and (not question or question.status != "approved"):
        raise HTTPException(404, "Question not found")
    topic = _topic(db, body.topic_id) if body.topic_id else None
    course_id = question.course_id if question else topic.course_id if topic else body.course_id
    if not course_id or not db.get(Course, course_id):
        raise HTTPException(404, "Course not found")
    if tutor.exam_in_progress(db, user.id):
        raise HTTPException(409, "The tutor is off while a timed exam is running")
    if _used_today(db, user.id) >= tutor.DAILY_LIMIT:
        raise HTTPException(429, "You've reached today's question limit")
    past = [(m.role, m.text) for m in reversed(db.scalars(select(TutorMessage).where(
        TutorMessage.user_id == user.id, TutorMessage.course_id == course_id)
        .order_by(TutorMessage.id.desc()).limit(6)).all())]
    message = body.message.strip()
    text, grounded = tutor.answer(db, get_llm(), course_id, message, past, topic, question)
    db.add(TutorMessage(user_id=user.id, course_id=course_id, role="student", text=message))
    db.add(TutorMessage(user_id=user.id, course_id=course_id, role="tutor", text=text, grounded=grounded))
    log_event(db, user.id, "tutor_ask", course_id=course_id)
    db.commit()
    return {"answer": text, "grounded": grounded,
            "left_today": max(0, tutor.DAILY_LIMIT - _used_today(db, user.id))}
