"""Leaderboard and exam-night mode."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import coach, progress, services
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import Course, ExamAttempt, LeaderboardOptIn, Lesson, Topic, User

router = APIRouter(tags=["progress"])


class Join(BaseModel):
    on: bool


def _course(db: Session, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Course not found")
    return course


@router.get("/courses/{course_id}/leaderboard")
def leaderboard(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _course(db, course_id)
    return progress.leaderboard(db, course_id, user.id)


@router.put("/me/leaderboard")
def join(body: Join, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if body.on and not user.nickname:
        raise HTTPException(409, "Set your name first")
    row = db.get(LeaderboardOptIn, user.id)
    if body.on and not row:
        db.add(LeaderboardOptIn(user_id=user.id))
    elif not body.on and row:
        db.delete(row)
    db.commit()
    return {"on": body.on}


@router.get("/courses/{course_id}/exam-night")
def exam_night(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The most frequent topics with their published lessons, for one last pass."""
    course = _course(db, course_id)
    m = services.topic_map(db, course_id)
    topics = []
    for row in [r for r in m["topics"] if r["topic_id"] is not None][:6]:
        lesson = db.get(Lesson, row["topic_id"])
        published = lesson if lesson and lesson.status == "published" else None
        topics.append({"id": row["topic_id"], "title": db.get(Topic, row["topic_id"]).title,
                       "terms": row["terms_present"], "points": published.points if published else [],
                       "pitfalls": published.pitfalls if published else []})
    return {"title": course.title, "term_count": len(m["terms"]), "topics": topics,
            "days_left": coach.days_to_exam(db, user.id, course_id),
            "questions": len(progress.night_pick(db, user.id, course_id))}


@router.post("/courses/{course_id}/exam-night/start")
def start(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _course(db, course_id)
    qs = progress.night_pick(db, user.id, course_id)
    if not qs:
        raise HTTPException(409, "This course doesn't have enough approved questions yet")
    a = ExamAttempt(user_id=user.id, course_id=course_id, kind="practice",
                    question_ids=[q.id for q in qs], minutes=max(5, len(qs)))
    db.add(a)
    log_event(db, user.id, "exam_night", course_id=course_id)
    db.commit()
    counts = services.repeat_counts(db, course_id)
    return {"attempt_id": a.id, "kind": a.kind, "minutes": a.minutes, "started_at": a.started_at,
            "questions": [services.to_out(q, counts).model_dump() for q in qs]}
