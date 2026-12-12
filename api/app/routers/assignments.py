"""Exams a teacher assigns to a class: create and follow (teacher), list and take (student)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_db
from ..deps import current_user, teacher_user
from ..events import log_event
from ..models import (
    Answer,
    Assignment,
    AssignmentAttempt,
    ClassMember,
    ClassRoom,
    Course,
    ExamAttempt,
    Question,
    User,
)
from .teacher import _own

router = APIRouter(tags=["assignments"])


class NewAssignment(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    count: int = Field(ge=1, le=60)
    minutes: int = Field(ge=1, le=180)
    due_at: datetime
    topic_id: int | None = None
    repeated_only: bool = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _attempts(db: Session, assignment_id: int) -> dict[int, ExamAttempt]:
    rows = db.execute(
        select(AssignmentAttempt.user_id, ExamAttempt)
        .join(ExamAttempt, ExamAttempt.id == AssignmentAttempt.attempt_id)
        .where(AssignmentAttempt.assignment_id == assignment_id)).all()
    return {user_id: attempt for user_id, attempt in rows}


def _members(db: Session, class_id: int) -> list[User]:
    return list(db.scalars(select(User).join(ClassMember, ClassMember.user_id == User.id)
                           .where(ClassMember.class_id == class_id)))


def _time_left(a: Assignment, attempt: ExamAttempt) -> int:
    """Seconds left: the student's own time limit, never past the deadline."""
    end = min(services.aware(attempt.started_at) + timedelta(minutes=a.minutes),
              services.aware(a.due_at))
    return int((end - _now()).total_seconds())


# ---------- teacher ----------
@router.post("/teacher/classes/{class_id}/assignments")
def create(class_id: int, body: NewAssignment, db: Session = Depends(get_db),
           teacher: User = Depends(teacher_user)):
    room = _own(db, class_id, teacher)
    due = services.aware(body.due_at)
    if due <= _now():
        raise HTTPException(422, "The deadline must be in the future")
    course = db.get(Course, room.course_id)
    qs = services.build_exam(db, course, "mock", body.topic_id, body.repeated_only, None, body.count)
    if len(qs) < body.count:
        raise HTTPException(409, f"Only {len(qs)} approved questions match; lower the number")
    a = Assignment(class_id=room.id, title=body.title.strip(), question_ids=[q.id for q in qs],
                   minutes=body.minutes, due_at=due)
    db.add(a)
    db.commit()
    return {"id": a.id}


@router.get("/teacher/classes/{class_id}/assignments")
def for_class(class_id: int, db: Session = Depends(get_db), teacher: User = Depends(teacher_user)):
    room = _own(db, class_id, teacher)
    members = {u.id for u in _members(db, room.id)}
    out = []
    for a in db.scalars(select(Assignment).where(Assignment.class_id == room.id)
                        .order_by(Assignment.id.desc())):
        scores = [x.score for uid, x in _attempts(db, a.id).items()
                  if uid in members and x.finished_at]
        out.append({"id": a.id, "title": a.title, "questions": len(a.question_ids),
                    "minutes": a.minutes, "due_at": services.aware(a.due_at),
                    "submitted": len(scores), "students": len(members),
                    "average_score": round(sum(scores) / len(scores), 1) if scores else None})
    return out


def _owned_assignment(db: Session, assignment_id: int, teacher: User) -> Assignment:
    a = db.get(Assignment, assignment_id)
    if not a:
        raise HTTPException(404, "Assignment not found")
    _own(db, a.class_id, teacher)
    return a


@router.get("/teacher/assignments/{assignment_id}")
def results(assignment_id: int, db: Session = Depends(get_db),
            teacher: User = Depends(teacher_user)):
    a = _owned_assignment(db, assignment_id, teacher)
    attempts = _attempts(db, a.id)
    members = _members(db, a.class_id)
    students = []
    for u in sorted(members, key=lambda u: u.nickname):
        x = attempts.get(u.id)
        if x and x.finished_at:
            status = "done"
        elif x:
            status = "working" if _time_left(a, x) > 0 else "unfinished"
        else:
            status = "not_started" if services.aware(a.due_at) > _now() else "missed"
        students.append({"id": u.id, "name": u.nickname, "status": status,
                         "score": x.score if x else None,
                         "finished_at": services.aware(x.finished_at) if x else None})
    finished = [x.id for uid, x in attempts.items()
                if x.finished_at and uid in {u.id for u in members}]
    right: dict[int, int] = {}
    for ans in db.scalars(select(Answer).where(Answer.attempt_id.in_(finished))):
        right[ans.question_id] = right.get(ans.question_id, 0) + bool(ans.is_correct)
    questions = [{"text": db.get(Question, qid).text,
                  "correct_share": round(right.get(qid, 0) / len(finished), 2) if finished else None}
                 for qid in a.question_ids]
    questions.sort(key=lambda q: q["correct_share"] if q["correct_share"] is not None else 1)
    return {"id": a.id, "title": a.title, "due_at": services.aware(a.due_at),
            "students": students, "hardest": questions[:5]}


@router.delete("/teacher/assignments/{assignment_id}")
def delete(assignment_id: int, db: Session = Depends(get_db), teacher: User = Depends(teacher_user)):
    """Students keep the exam in their own history; only the assignment goes away."""
    a = _owned_assignment(db, assignment_id, teacher)
    for link in db.scalars(select(AssignmentAttempt).where(AssignmentAttempt.assignment_id == a.id)):
        db.delete(link)
    db.delete(a)
    db.commit()
    return {"ok": True}


# ---------- student ----------
@router.get("/me/assignments")
def mine(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(
        select(Assignment, ClassRoom).join(ClassRoom, ClassRoom.id == Assignment.class_id)
        .join(ClassMember, ClassMember.class_id == ClassRoom.id)
        .where(ClassMember.user_id == user.id).order_by(Assignment.due_at)).all()
    out = []
    for a, room in rows:
        x = _attempts(db, a.id).get(user.id)
        if x and x.finished_at:
            status = "done"
        elif services.aware(a.due_at) <= _now() or (x and _time_left(a, x) <= 0):
            status = "closed"
        else:
            status = "in_progress" if x else "new"
        out.append({"id": a.id, "title": a.title, "class": room.title,
                    "questions": len(a.question_ids), "minutes": a.minutes,
                    "due_at": services.aware(a.due_at), "status": status,
                    "score": x.score if x else None})
    return out


@router.post("/me/assignments/{assignment_id}/start")
def start(assignment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Starts the student's one attempt, or resumes it with the time that is left."""
    a = db.get(Assignment, assignment_id)
    member = a and db.scalar(select(ClassMember).where(ClassMember.class_id == a.class_id,
                                                       ClassMember.user_id == user.id))
    if not member:
        raise HTTPException(404, "Assignment not found")
    x = _attempts(db, a.id).get(user.id)
    if x and x.finished_at:
        raise HTTPException(409, "You have already submitted this assignment")
    if services.aware(a.due_at) <= _now():
        raise HTTPException(409, "The deadline has passed")
    course_id = db.get(ClassRoom, a.class_id).course_id
    if not x:
        x = ExamAttempt(user_id=user.id, course_id=course_id, kind="assignment",
                        question_ids=a.question_ids, minutes=a.minutes)
        db.add(x)
        db.flush()
        db.add(AssignmentAttempt(assignment_id=a.id, user_id=user.id, attempt_id=x.id))
        log_event(db, user.id, "assignment_start", assignment_id=a.id)
        db.commit()
    left = _time_left(a, x)
    if left <= 0:
        raise HTTPException(409, "Your time for this assignment is over")
    counts = services.repeat_counts(db, course_id)
    chosen = {r.question_id: r.chosen_index
              for r in db.scalars(select(Answer).where(Answer.attempt_id == x.id))}
    return {"attempt_id": x.id, "kind": x.kind, "minutes": a.minutes, "seconds_left": left,
            "chosen": chosen,
            "questions": [services.to_out(db.get(Question, q), counts).model_dump()
                          for q in x.question_ids]}
