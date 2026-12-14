from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import progress, services
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import Answer, Course, ExamAttempt, Question, Topic, User
from ..schemas import AnswerIn, ExamCreate

router = APIRouter(prefix="/exams", tags=["exams"])


def _attempt(db: Session, attempt_id: int, user: User) -> ExamAttempt:
    a = db.get(ExamAttempt, attempt_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Exam not found")
    return a


@router.post("")
def create_exam(body: ExamCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    course = db.get(Course, body.course_id)
    if not course:
        raise HTTPException(404, "Course not found")
    # practice adapts to the student; a mock exam has to look like the real one
    target = progress.target_difficulty(db, user.id, course.id) if body.kind != "mock" else None
    qs = services.build_exam(db, course, body.kind, body.topic_id, body.repeated_only,
                             body.term, body.count,
                             difficulty=progress.difficulty(db, course.id) if target else None, target=target)
    if not qs:
        raise HTTPException(409, "This course doesn't have enough approved questions yet")
    minutes = course.exam_minutes if body.kind == "mock" else max(5, len(qs))
    a = ExamAttempt(user_id=user.id, course_id=course.id, kind=body.kind,
                    question_ids=[q.id for q in qs], minutes=minutes)
    db.add(a)
    log_event(db, user.id, "exam_start", course_id=course.id, kind=body.kind)
    db.commit()
    counts = services.repeat_counts(db, course.id)
    return {"attempt_id": a.id, "kind": a.kind, "minutes": a.minutes,
            "started_at": a.started_at,
            "questions": [services.to_out(q, counts).model_dump() for q in qs]}


@router.post("/{attempt_id}/answer")
def answer(attempt_id: int, body: AnswerIn, db: Session = Depends(get_db),
           user: User = Depends(current_user)):
    a = _attempt(db, attempt_id, user)
    if a.finished_at:
        raise HTTPException(409, "This exam is already finished")
    if a.kind == "assignment" and datetime.now(timezone.utc) > services.aware(a.started_at) + timedelta(
            minutes=a.minutes, seconds=30):  # the time limit is enforced here, not only in the browser
        raise HTTPException(409, "Time is over")
    if body.question_id not in a.question_ids:
        raise HTTPException(422, "That question isn't part of this exam")
    q = db.get(Question, body.question_id)
    correct = body.chosen_index is not None and body.chosen_index == q.correct_index
    row = db.scalar(select(Answer).where(Answer.attempt_id == a.id, Answer.question_id == q.id))
    if not row:
        row = Answer(attempt_id=a.id, question_id=q.id)
        db.add(row)
    row.chosen_index, row.is_correct = body.chosen_index, correct
    db.commit()
    if a.kind in ("mock", "assignment"):  # no feedback until the end
        return {"saved": True}
    exp = q.explanation if q.explanation and q.explanation.status == "approved" else None
    return {"saved": True, "is_correct": correct, "correct_index": q.correct_index,
            "explanation": exp.text if exp else None, "citation": exp.citation if exp else None}


@router.post("/{attempt_id}/finish")
def finish(attempt_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = _attempt(db, attempt_id, user)
    answers = {r.question_id: r for r in db.scalars(select(Answer).where(Answer.attempt_id == a.id))}
    topics = {t.id: t.title for t in db.scalars(select(Topic).where(Topic.course_id == a.course_id))}
    per_topic: dict[str, list[int]] = {}
    items, correct_count = [], 0
    for qid in a.question_ids:
        q = db.get(Question, qid)
        r = answers.get(qid)
        ok = bool(r and r.is_correct)
        correct_count += ok
        title = topics.get(q.topic_id, "بدون مبحث")
        per_topic.setdefault(title, [0, 0])
        per_topic[title][1] += 1
        per_topic[title][0] += ok
        if not a.finished_at:  # only the first finish creates/advances review cards
            if r is not None and not ok:
                services.upsert_card(db, user.id, q, correct=False)
        exp = q.explanation if q.explanation and q.explanation.status == "approved" else None
        items.append({"question_id": qid, "text": q.text, "options": q.options,
                      "chosen_index": r.chosen_index if r else None,
                      "correct_index": q.correct_index, "is_correct": ok,
                      "explanation": exp.text if exp else None,
                      "citation": exp.citation if exp else None})
    if not a.finished_at:
        a.finished_at = datetime.now(timezone.utc)
        a.score = round(100 * correct_count / max(len(a.question_ids), 1), 1)
        log_event(db, user.id, "exam_finish", course_id=a.course_id, kind=a.kind, score=a.score)
    db.commit()
    return {"score": a.score, "correct": correct_count, "total": len(a.question_ids),
            "per_topic": [{"topic": k, "correct": v[0], "total": v[1],
                           "topic_id": next((i for i, t in topics.items() if t == k), None)}
                          for k, v in per_topic.items()],
            "items": items}


@router.get("/history")
def history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(ExamAttempt).where(ExamAttempt.user_id == user.id,
                                                ExamAttempt.finished_at.is_not(None))
                      .order_by(ExamAttempt.finished_at.desc()).limit(50))
    return [{"id": a.id, "course_id": a.course_id, "kind": a.kind, "score": a.score,
             "finished_at": a.finished_at} for a in rows]
