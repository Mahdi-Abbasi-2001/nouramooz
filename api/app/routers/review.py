from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import Answer, Enrollment, ExamAttempt, Question, ReviewCard, Topic, User
from ..schemas import ReviewAnswer

router = APIRouter(prefix="/review", tags=["review"])


@router.get("/queue")
def queue(course_id: int | None = None, limit: int = 20, db: Session = Depends(get_db),
          user: User = Depends(current_user)):
    stmt = select(ReviewCard).where(ReviewCard.user_id == user.id,
                                    ReviewCard.due <= datetime.now(timezone.utc))
    if course_id:
        stmt = stmt.where(ReviewCard.course_id == course_id)
    cards = db.scalars(stmt.order_by(ReviewCard.due).limit(limit)).all()
    out = []
    for c in cards:
        q = db.get(Question, c.question_id)
        out.append({"card_id": c.id, "question_id": q.id, "text": q.text, "options": q.options,
                    "course_id": c.course_id})
    return {"due_count": len(out), "cards": out}


@router.post("/{card_id}/answer")
def answer_card(card_id: int, body: ReviewAnswer, db: Session = Depends(get_db),
                user: User = Depends(current_user)):
    card = db.get(ReviewCard, card_id)
    if not card or card.user_id != user.id:
        raise HTTPException(404, "Card not found")
    q = db.get(Question, card.question_id)
    correct = body.chosen_index == q.correct_index
    services.upsert_card(db, user.id, q, correct)
    log_event(db, user.id, "review_answer", correct=correct)
    db.commit()
    exp = q.explanation if q.explanation and q.explanation.status == "approved" else None
    return {"is_correct": correct, "correct_index": q.correct_index,
            "explanation": exp.text if exp else None, "citation": exp.citation if exp else None,
            "next_due": card.due}


@router.get("/progress/{course_id}")
def progress(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    enr = db.scalar(select(Enrollment).where(Enrollment.user_id == user.id,
                                             Enrollment.course_id == course_id))
    exam_date = services.aware(enr.exam_date) if enr else None
    today = datetime.now(timezone.utc)
    days_left = max((exam_date - today).days, 0) if exam_date else None
    rows = db.execute(
        select(Topic.title, func.count(Answer.id), func.sum(cast(Answer.is_correct, Integer)))
        .join(Question, Question.topic_id == Topic.id)
        .join(Answer, Answer.question_id == Question.id)
        .join(ExamAttempt, ExamAttempt.id == Answer.attempt_id)
        .where(ExamAttempt.user_id == user.id, Topic.course_id == course_id)
        .group_by(Topic.title)).all()
    topics = [{"topic": t, "answered": n, "accuracy": round((c or 0) / n, 2)} for t, n, c in rows]
    topics.sort(key=lambda r: r["accuracy"])
    due = db.scalar(select(func.count(ReviewCard.id)).where(
        ReviewCard.user_id == user.id, ReviewCard.course_id == course_id, ReviewCard.due <= today))
    return {"days_left": days_left, "due_cards": due or 0,
            "readiness_today": services.readiness(db, user.id, course_id),
            "readiness_on_exam_day": services.readiness(db, user.id, course_id, exam_date) if exam_date else None,
            "weak_topics": [t for t in topics if t["accuracy"] < 0.7][:5], "topics": topics}
