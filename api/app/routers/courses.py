from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import services, tutor
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import Course, Enrollment, Lesson, Question, QuestionReport, Topic, User
from ..schemas import EnrollIn, QuestionOut, ReportIn

router = APIRouter(tags=["courses"])


def _course(db: Session, course_id: int) -> Course:
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(404, "Course not found")
    return c


@router.get("/courses")
def list_courses(db: Session = Depends(get_db), user: User = Depends(current_user)):
    enrolled = {e.course_id: e for e in db.scalars(select(Enrollment).where(Enrollment.user_id == user.id))}
    out = []
    for c in db.scalars(select(Course).order_by(Course.title)):
        n = len(db.scalars(services.approved(c.id)).all())
        e = enrolled.get(c.id)
        out.append({"id": c.id, "code": c.code, "title": c.title, "question_count": n,
                    "exam_question_count": c.exam_question_count, "exam_minutes": c.exam_minutes,
                    "enrolled": bool(e), "exam_date": e.exam_date if e else None})
    return out


@router.post("/courses/{course_id}/enroll")
def enroll(course_id: int, body: EnrollIn, db: Session = Depends(get_db),
           user: User = Depends(current_user)):
    _course(db, course_id)
    e = db.scalar(select(Enrollment).where(Enrollment.user_id == user.id,
                                           Enrollment.course_id == course_id))
    if not e:
        e = Enrollment(user_id=user.id, course_id=course_id)
        db.add(e)
    if body.exam_date:
        e.exam_date = body.exam_date if body.exam_date.tzinfo else body.exam_date.replace(tzinfo=timezone.utc)
    log_event(db, user.id, "enroll", course_id=course_id)
    db.commit()
    return {"ok": True}


@router.get("/courses/{course_id}/topic-map")
def topic_map(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _course(db, course_id)
    log_event(db, user.id, "view_topic_map", course_id=course_id)
    db.commit()
    return services.topic_map(db, course_id)


@router.get("/courses/{course_id}/topics")
def topics(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [{"id": t.id, "title": t.title, "chapter": t.chapter}
            for t in db.scalars(select(Topic).where(Topic.course_id == course_id))]


@router.get("/courses/{course_id}/questions", response_model=list[QuestionOut])
def questions(course_id: int, topic_id: int | None = None, term: str | None = None,
              repeated_only: bool = False, limit: int = Query(50, le=200), offset: int = 0,
              db: Session = Depends(get_db), user: User = Depends(current_user)):
    _course(db, course_id)
    stmt = services.approved(course_id)
    if topic_id:
        stmt = stmt.where(Question.topic_id == topic_id)
    if term:
        stmt = stmt.where(Question.term == term)
    if repeated_only:
        stmt = stmt.where(Question.repeat_group_id.is_not(None))
    counts = services.repeat_counts(db, course_id)
    rows = db.scalars(stmt.order_by(Question.term.desc(), Question.number).limit(limit).offset(offset))
    return [services.to_out(q, counts) for q in rows]


@router.get("/questions/{question_id}")
def question_detail(question_id: int, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    """Reveals the answer and explanation, so only call it after the student answered."""
    if tutor.exam_in_progress(db, user.id, ("assignment",)):
        raise HTTPException(409, "Finish your exam first")
    q = db.get(Question, question_id)
    if not q or q.status != "approved":
        raise HTTPException(404, "Question not found")
    exp = q.explanation if q.explanation and q.explanation.status == "approved" else None
    return {"id": q.id, "correct_index": q.correct_index,
            "explanation": exp.text if exp else None, "citation": exp.citation if exp else None}


@router.get("/courses/{course_id}/offline")
def offline_pack(course_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Everything needed to study one course without a connection."""
    course = _course(db, course_id)
    if tutor.exam_in_progress(db, user.id, ("assignment",)):
        raise HTTPException(409, "Finish your exam first")
    topics = []
    for t in db.scalars(select(Topic).where(Topic.course_id == course_id).order_by(Topic.id)):
        lesson = db.get(Lesson, t.id)
        lesson = lesson if lesson and lesson.status == "published" else None
        topics.append({"id": t.id, "title": t.title, "summary": lesson.summary if lesson else "",
                       "points": lesson.points if lesson else [], "pitfalls": lesson.pitfalls if lesson else []})
    counts = services.repeat_counts(db, course_id)
    questions, seen = [], set()
    for q in db.scalars(services.approved(course_id).order_by(Question.term.desc(), Question.number)):
        if q.correct_index is None or (q.repeat_group_id and q.repeat_group_id in seen):
            continue
        seen.add(q.repeat_group_id)
        exp = q.explanation if q.explanation and q.explanation.status == "approved" else None
        questions.append({"id": q.id, "topic_id": q.topic_id, "text": q.text, "options": q.options,
                          "correct_index": q.correct_index, "repeats": counts.get(q.repeat_group_id, 1),
                          "explanation": exp.text if exp else None, "citation": exp.citation if exp else None})
    log_event(db, user.id, "offline_save", course_id=course_id)
    db.commit()
    return {"id": course.id, "title": course.title, "topics": topics, "questions": questions}


@router.post("/questions/{question_id}/report")
def report_question(question_id: int, body: ReportIn, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    db.add(QuestionReport(question_id=question_id, user_id=user.id, reason=body.reason))
    db.commit()
    return {"ok": True}
