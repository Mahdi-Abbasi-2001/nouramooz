from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import agent, coach, services
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import AgentOptIn, CoachSetting, Course, ExamAttempt, StudyPlan, User

router = APIRouter(prefix="/coach", tags=["coach"])


class Settings(BaseModel):
    minutes: int | None = Field(default=None, ge=5, le=120)
    agent: bool | None = None


class ItemStatus(BaseModel):
    status: str = Field(pattern="^(done|skipped|pending)$")


def _minutes(db: Session, user_id: int) -> int:
    s = db.get(CoachSetting, user_id)
    return s.minutes if s else coach.DEFAULT_MINUTES


def _plan(db: Session, user_id: int, course_id: int) -> StudyPlan | None:
    return db.scalar(select(StudyPlan).where(
        StudyPlan.user_id == user_id, StudyPlan.course_id == course_id,
        StudyPlan.day == coach.today()))


def _item(db: Session, user: User, course_id: int, index: int) -> tuple[StudyPlan, dict]:
    plan = _plan(db, user.id, course_id)
    if not plan or not 0 <= index < len(plan.items):
        raise HTTPException(404, "That item isn't in today's plan")
    return plan, plan.items[index]


def _save(plan: StudyPlan, index: int, **changes) -> None:
    items = [dict(i) for i in plan.items]  # reassign so SQLAlchemy notices the JSON change
    items[index].update(changes)
    plan.items = items


def _view(db: Session, user: User, plan: StudyPlan | None, item: dict, index: int) -> dict:
    status = item.get("status", "pending")
    if status == "pending":
        if item["type"] == "practice" and item.get("attempt_id"):
            a = db.get(ExamAttempt, item["attempt_id"])
            status = "done" if a and a.finished_at else status
        elif item["type"] == "review" and plan:
            now = datetime.now(timezone.utc)
            cards = services.user_cards(db, user.id, plan.course_id).values()
            status = "done" if not any(services.aware(c.due) <= now for c in cards) else status
    return {"index": index, "type": item["type"], "title": item["title"], "count": item["count"],
            "reason": item["reason"], "status": status}


@router.get("/today")
def today(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not db.get(Course, course_id):
        raise HTTPException(404, "Course not found")
    plan = _plan(db, user.id, course_id)
    minutes = _minutes(db, user.id)
    if not plan:
        items = coach.build_items(db, user.id, course_id, minutes)
        if items:  # don't freeze an empty plan: the course may get questions later today
            plan = StudyPlan(user_id=user.id, course_id=course_id, day=coach.today(), items=items)
            db.add(plan)
            log_event(db, user.id, "coach_plan", course_id=course_id, items=len(items))
            db.commit()
    elif not any(i["type"] == "review" for i in plan.items):
        review = [i for i in coach.build_items(db, user.id, course_id, minutes) if i["type"] == "review"]
        if review:  # appended, so the other items keep their positions
            plan.items = [*plan.items, *review]
            db.commit()
    if plan:
        agent.maybe_start(db, plan, minutes)
    thinking, note = agent.state(db, user.id, course_id)
    days = coach.days_to_exam(db, user.id, course_id)
    return {"day": coach.today(), "minutes": minutes,
            "agent": {"available": agent.available(), "on": agent.enabled(db, user.id)},
            "thinking": thinking, "made_by": plan.source if plan else "rules",
            "note": note if plan and plan.source == "agent" else "",
            "cram": days is not None and days <= coach.CRAM_DAYS,
            "items": [_view(db, user, plan, i, n) for n, i in enumerate(plan.items)] if plan else []}


@router.post("/today/{course_id}/{index}/start")
def start(course_id: int, index: int, db: Session = Depends(get_db),
          user: User = Depends(current_user)):
    """Open a practice item as an exam with exactly the planned questions."""
    plan, item = _item(db, user, course_id, index)
    if item["type"] != "practice":
        raise HTTPException(422, "Review items are done on the review page")
    by_id = {q.id: q for q in db.scalars(services.approved(course_id))}
    qs = [by_id[i] for i in item["question_ids"] if i in by_id]
    if not qs:
        raise HTTPException(409, "These questions are no longer available")
    a = ExamAttempt(user_id=user.id, course_id=course_id, kind="practice",
                    question_ids=[q.id for q in qs], minutes=max(5, 2 * len(qs)))
    db.add(a)
    db.flush()
    _save(plan, index, attempt_id=a.id, status="pending")
    log_event(db, user.id, "coach_start", course_id=course_id)
    db.commit()
    counts = services.repeat_counts(db, course_id)
    return {"attempt_id": a.id, "kind": a.kind, "minutes": a.minutes, "started_at": a.started_at,
            "questions": [services.to_out(q, counts).model_dump() for q in qs]}


@router.post("/today/{course_id}/{index}")
def set_status(course_id: int, index: int, body: ItemStatus, db: Session = Depends(get_db),
               user: User = Depends(current_user)):
    plan, _ = _item(db, user, course_id, index)
    _save(plan, index, status=body.status)
    log_event(db, user.id, f"coach_item_{body.status}", course_id=course_id)
    db.commit()
    return {"ok": True}


@router.put("/settings")
def settings(body: Settings, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if body.agent is not None:
        row = db.get(AgentOptIn, user.id)
        if body.agent and not row:
            db.add(AgentOptIn(user_id=user.id))
        elif not body.agent and row:
            db.delete(row)
    if body.minutes is not None:
        s = db.get(CoachSetting, user.id) or CoachSetting(user_id=user.id)
        s.minutes = body.minutes
        db.add(s)
        # rebuild today's plans with the new time budget
        db.execute(delete(StudyPlan).where(StudyPlan.user_id == user.id, StudyPlan.day == coach.today()))
    db.commit()
    return {"minutes": _minutes(db, user.id), "agent": agent.enabled(db, user.id)}
