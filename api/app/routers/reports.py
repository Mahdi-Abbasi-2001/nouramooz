"""Numbers for the festival report and research, and in-app feedback. Nothing here identifies a person."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import services
from ..coach import TEHRAN
from ..db import get_db
from ..deps import admin_user, current_user
from ..models import Answer, Course, Event, ExamAttempt, Feedback, User, now

router = APIRouter(tags=["reports"])
DAILY_FEEDBACK = 5


class Say(BaseModel):
    text: str = Field(min_length=5, max_length=2000)
    page: str = Field(default="", max_length=100)


@router.post("/feedback")
def send(body: Say, db: Session = Depends(get_db), user: User = Depends(current_user)):
    today = db.scalar(select(func.count(Feedback.id)).where(
        Feedback.user_id == user.id, Feedback.created_at >= now() - timedelta(days=1)))
    if today >= DAILY_FEEDBACK:
        raise HTTPException(429, "You've sent several messages today; thank you")
    db.add(Feedback(user_id=user.id, text=body.text.strip(), page=body.page))
    db.commit()
    return {"ok": True}


@router.get("/admin/feedback", dependencies=[Depends(admin_user)])
def inbox(db: Session = Depends(get_db)):
    rows = db.scalars(select(Feedback).order_by(Feedback.resolved, Feedback.id.desc()).limit(100))
    return [{"id": f.id, "user": f.user_id, "text": f.text, "page": f.page, "resolved": f.resolved,
             "created_at": services.aware(f.created_at)} for f in rows]


@router.post("/admin/feedback/{feedback_id}/resolve", dependencies=[Depends(admin_user)])
def resolve(feedback_id: int, db: Session = Depends(get_db)):
    f = db.get(Feedback, feedback_id)
    if not f:
        raise HTTPException(404, "Not found")
    f.resolved = True
    db.commit()
    return {"ok": True}


@router.get("/admin/courses/{course_id}/repetition-report", dependencies=[Depends(admin_user)])
def repetition(course_id: int, db: Session = Depends(get_db)):
    """How much past exams repeat. Counts only: no question text, so it can be published."""
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Course not found")
    m = services.topic_map(db, course_id)
    terms_per_group = services.repeat_counts(db, course_id)
    spread = Counter(terms_per_group.values())
    return {"course": course.title, "terms": len(m["terms"]), "questions": m["total_questions"],
            "repeated_questions": m["repeated_questions"], "repetition_rate": m["repetition_rate"],
            "groups_by_terms": [{"terms": k, "groups": spread[k]} for k in sorted(spread)],
            "topics": [{"title": t["title"], "questions": t["question_count"], "terms_present": t["terms_present"],
                        "share_of_terms": t["share_of_terms"]} for t in m["topics"]]}


def _week(dt: datetime) -> str:
    day = services.aware(dt).astimezone(TEHRAN).date()
    return (day - timedelta(days=(day.weekday() + 2) % 7)).isoformat()  # Iran's week starts on Saturday


@router.get("/admin/evidence", dependencies=[Depends(admin_user)])
def evidence(db: Session = Depends(get_db)):
    """Weekly use, as totals only. Staff accounts are left out."""
    staff = set(db.scalars(select(User.id).where(User.is_admin)))
    weeks: dict[str, dict] = defaultdict(lambda: {"active": set(), "new": 0, "exams": 0, "answers": 0})
    since = datetime.now(timezone.utc) - timedelta(days=180)
    for user_id, at in db.execute(select(Event.user_id, Event.created_at).where(Event.created_at >= since)):
        if user_id and user_id not in staff:
            weeks[_week(at)]["active"].add(user_id)
    for user_id, at in db.execute(select(User.id, User.created_at).where(User.created_at >= since)):
        if user_id not in staff:
            weeks[_week(at)]["new"] += 1
    for user_id, at in db.execute(select(ExamAttempt.user_id, ExamAttempt.finished_at)
                                  .where(ExamAttempt.finished_at >= since)):
        if user_id not in staff:
            weeks[_week(at)]["exams"] += 1
    for user_id, at in db.execute(select(ExamAttempt.user_id, Answer.answered_at)
                                  .join(Answer, Answer.attempt_id == ExamAttempt.id)
                                  .where(Answer.answered_at >= since, Answer.chosen_index.is_not(None))):
        if user_id not in staff:
            weeks[_week(at)]["answers"] += 1
    out, before = [], set()
    for week in sorted(weeks):
        w = weeks[week]
        out.append({"week": week, "active_users": len(w["active"]), "returning_users": len(w["active"] & before),
                    "new_users": w["new"], "exams_finished": w["exams"], "answers": w["answers"]})
        before |= w["active"]
    return out
