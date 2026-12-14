import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import agent, coach, jobs, services
from ..config import get_settings
from ..db import get_db
from ..deps import admin_user
from ..llm.client import get_llm
from ..models import (
    AgentRun,
    Answer,
    BookChunk,
    ContentReport,
    Course,
    CourseAlias,
    Event,
    ExamAttempt,
    Explanation,
    Job,
    Lesson,
    Note,
    Page,
    Paper,
    PostReport,
    Question,
    QuestionReport,
    ReviewCard,
    StudyPlan,
    Teacher,
    Ticket,
    Topic,
    User,
    now,
)
from ..pipeline import approve, dedupe, tagging
from ..schemas import CourseIn, QuestionAdmin, QuestionNew, QuestionPatch, TopicIn
from ..security import normalize_phone

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_user)])


# ---------- courses, topics, aliases ----------
@router.post("/courses")
def create_course(body: CourseIn, db: Session = Depends(get_db)):
    c = Course(**body.model_dump())
    db.add(c)
    db.commit()
    return {"id": c.id}


@router.post("/courses/{course_id}/topics")
def add_topic(course_id: int, body: TopicIn, db: Session = Depends(get_db)):
    t = Topic(course_id=course_id, **body.model_dump())
    db.add(t)
    db.commit()
    return {"id": t.id}


@router.post("/courses/{course_id}/aliases")
def add_alias(course_id: int, alias_code: str, db: Session = Depends(get_db)):
    db.add(CourseAlias(course_id=course_id, alias_code=alias_code))
    db.commit()
    return {"ok": True}


@router.post("/courses/{course_id}/book")
def upload_book_text(course_id: int, pages: list[str] = Body(...), db: Session = Depends(get_db)):
    """Textbook text, one string per page (page numbers start at 1). Embedded for retrieval."""
    chunks = [BookChunk(course_id=course_id, page=i, text=t) for i, t in enumerate(pages, 1) if t.strip()]
    vectors = get_llm().embed([c.text[:2000] for c in chunks])
    for c, v in zip(chunks, vectors, strict=True):
        c.embedding = v
    db.add_all(chunks)
    db.commit()
    return {"chunks": len(chunks)}


class TopicName(BaseModel):
    title: str = Field(min_length=2, max_length=200)


@router.patch("/topics/{topic_id}")
def rename_topic(topic_id: int, body: TopicName, db: Session = Depends(get_db)):
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found")
    topic.title = body.title.strip()
    db.commit()
    return {"ok": True}


@router.delete("/topics/{topic_id}")
def delete_topic(topic_id: int, db: Session = Depends(get_db)):
    """Its questions stay, without a topic."""
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found")
    db.execute(update(Question).where(Question.topic_id == topic.id).values(topic_id=None))
    lesson = db.get(Lesson, topic.id)
    if lesson:
        db.delete(lesson)
    for note in db.scalars(select(Note).where(Note.topic_id == topic.id)):
        note.hidden = True
    db.delete(topic)
    db.commit()
    return {"ok": True}


# ---------- subjects and parsing jobs ----------
def _start_job(db: Session, paper: Paper, file_name: str) -> Job:
    job = Job(paper_id=paper.id, file_name=file_name)
    db.add(job)
    db.commit()
    jobs.enqueue(jobs.job_parse, job.id)
    db.refresh(job)
    return job


@router.get("/subjects")
def subjects(db: Session = Depends(get_db)):
    """Every subject with the size of its question bank."""
    counts: dict[tuple[int, str], int] = {}
    for course_id, status, n in db.execute(
            select(Question.course_id, Question.status, func.count(Question.id))
            .group_by(Question.course_id, Question.status)):
        counts[(course_id, status)] = n
    terms = dict(db.execute(select(Question.course_id, func.count(func.distinct(Question.term)))
                            .group_by(Question.course_id)).all())
    return [{"id": c.id, "code": c.code, "title": c.title, "terms": terms.get(c.id, 0),
             "approved": counts.get((c.id, "approved"), 0), "pending": counts.get((c.id, "pending"), 0),
             "archived": counts.get((c.id, "rejected"), 0)}
            for c in db.scalars(select(Course).order_by(Course.title))]


def _job_out(db: Session, job: Job) -> dict:
    paper = db.get(Paper, job.paper_id)
    course = db.get(Course, paper.course_id) if paper and paper.course_id else None
    return {"id": job.id, "file_name": job.file_name, "course": course.title if course else None,
            "course_id": course.id if course else None, "status": job.status,
            "total_exams": job.total_exams, "done_exams": job.done_exams, "added": job.added,
            "skipped": job.skipped, "error": job.error, "created_at": services.aware(job.created_at),
            "finished_at": services.aware(job.finished_at)}


@router.get("/jobs")
def list_jobs(db: Session = Depends(get_db)):
    return [_job_out(db, j) for j in db.scalars(select(Job).order_by(Job.id.desc()).limit(100))]


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: int, db: Session = Depends(get_db)):
    """Stops after the exam being read now; what's already saved stays."""
    job = db.get(Job, job_id)
    if not job or job.status not in ("queued", "running"):
        raise HTTPException(409, "That job isn't running")
    job.status = "cancelled"
    db.commit()
    return _job_out(db, job)


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job or job.status in ("queued", "running"):
        raise HTTPException(409, "That job can't be restarted now")
    job.status, job.finished_at = "queued", None
    db.commit()
    jobs.enqueue(jobs.job_parse, job.id)
    db.refresh(job)
    return _job_out(db, job)


# ---------- papers ----------
@router.post("/papers")
def upload_paper(file: UploadFile = File(...), course_id: int | None = Form(None),
                 term: str = Form(""), source: str = Form(""), db: Session = Depends(get_db)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".pdf", ".png", ".jpg", ".jpeg"}:
        raise HTTPException(422, "Upload a PDF, PNG or JPG file")
    dest_dir = Path(get_settings().upload_dir) / "papers"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex}{ext}"
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    paper = Paper(course_id=course_id, term=term, source=source, file_path=str(dest))
    db.add(paper)
    db.commit()
    job = _start_job(db, paper, Path(file.filename or "").name)
    db.refresh(paper)
    return {"paper_id": paper.id, "job_id": job.id, "status": paper.status}


@router.get("/papers")
def list_papers(db: Session = Depends(get_db)):
    rows = db.scalars(select(Paper).order_by(Paper.id.desc()).limit(200))
    return [{"id": p.id, "course_id": p.course_id, "term": p.term, "source": p.source,
             "status": p.status, "error": p.error} for p in rows]


@router.post("/papers/{paper_id}/reprocess")
def reprocess(paper_id: int, db: Session = Depends(get_db)):
    paper = db.get(Paper, paper_id)
    if not paper:
        raise HTTPException(404, "Paper not found")
    return {"job_id": _start_job(db, paper, Path(paper.file_path).name).id}


@router.get("/pages/{page_id}")
def page_info(page_id: int, db: Session = Depends(get_db)):
    p = db.get(Page, page_id)
    if not p:
        raise HTTPException(404, "Page not found")
    return {"id": p.id, "paper_id": p.paper_id, "number": p.number, "ocr_text": p.ocr_text,
            "image_url": f"/admin/pages/{p.id}/image"}


@router.get("/pages/{page_id}/image")
def page_image(page_id: int, db: Session = Depends(get_db)):
    from fastapi.responses import FileResponse

    p = db.get(Page, page_id)
    if not p or not Path(p.image_path).exists():
        raise HTTPException(404, "Image not found")
    return FileResponse(p.image_path, media_type="image/png")


# ---------- review of parsed questions ----------
@router.get("/questions", response_model=list[QuestionAdmin])
def review_queue(status: str = "pending", course_id: int | None = None, limit: int = 50,
                 db: Session = Depends(get_db)):
    """Shakiest first, so reviewers fix the likely OCR/parse errors before the easy ones."""
    stmt = select(Question).where(Question.status == status)
    if course_id:
        stmt = stmt.where(Question.course_id == course_id)
    return db.scalars(stmt.order_by(Question.confidence, Question.id).limit(limit)).all()


@router.patch("/questions/{question_id}", response_model=QuestionAdmin)
def patch_question(question_id: int, body: QuestionPatch, db: Session = Depends(get_db)):
    q = db.get(Question, question_id)
    if not q:
        raise HTTPException(404, "Question not found")
    data = body.model_dump(exclude_unset=True)
    text_changed = "text" in data or "options" in data
    for k, v in data.items():
        setattr(q, k, v)
    if "correct_index" in data and data["correct_index"] is not None and not 0 <= data["correct_index"] <= 3:
        raise HTTPException(422, "correct_index must be 0 to 3")
    if text_changed:
        q.embedding = None
        q.repeat_group_id = None
    if q.status == "approved" and (q.course_id is None or len(q.options) != 4
                                   or not all(str(o).strip() for o in q.options)):
        raise HTTPException(422, "Approved questions need a course and exactly 4 options")
    db.commit()
    return q


@router.get("/courses/{course_id}/bulk-approve")
def bulk_approve_preview(course_id: int, db: Session = Depends(get_db)):
    ready, incomplete, conflicting = approve.sort_pending(db, course_id)
    return {"ready": len(ready), "incomplete": incomplete, "conflicting": conflicting}


@router.post("/courses/{course_id}/bulk-approve")
def bulk_approve(course_id: int, db: Session = Depends(get_db)):
    """Approves only complete pending questions; the rest stay pending for a human."""
    ready, incomplete, conflicting = approve.sort_pending(db, course_id)
    for q in ready:
        q.status = "approved"
    db.commit()
    return {"approved": len(ready), "incomplete": incomplete, "conflicting": conflicting}


@router.post("/courses/{course_id}/finalize")
def finalize_course(course_id: int, db: Session = Depends(get_db)):
    """After review edits: re-embed, re-tag untagged questions and rebuild repeat groups."""
    llm = get_llm()
    qs = db.scalars(select(Question).where(Question.course_id == course_id,
                                           Question.status != "rejected")).all()
    dedupe.embed_questions(db, llm, qs)
    for q in qs:
        if q.topic_id is None:
            tagging.tag_question(db, llm, q)
    groups = dedupe.assign_repeat_groups(db, course_id)
    db.commit()
    return {"questions": len(qs), "new_group_members": groups}


@router.post("/courses/{course_id}/lessons")
def make_lessons(course_id: int):
    """Draft a study note for every topic of the course that has none published."""
    jobs.enqueue(jobs.job_generate_lessons, course_id)
    return {"queued": True}


@router.get("/lessons")
def list_lessons(course_id: int | None = None, db: Session = Depends(get_db)):
    stmt = select(Lesson, Topic).join(Topic, Topic.id == Lesson.topic_id).order_by(Topic.course_id, Topic.id)
    if course_id:
        stmt = stmt.where(Topic.course_id == course_id)
    return [{"topic_id": t.id, "topic": t.title, "course_id": t.course_id, "course": t.course.title,
             "summary": x.summary, "points": x.points, "pitfalls": x.pitfalls, "status": x.status}
            for x, t in db.execute(stmt)]


class LessonPatch(BaseModel):
    summary: str = Field(min_length=10, max_length=4000)
    points: list[str]
    pitfalls: list[str]
    status: str = Field(pattern="^(draft|published)$")


@router.put("/lessons/{topic_id}")
def save_lesson(topic_id: int, body: LessonPatch, db: Session = Depends(get_db)):
    lesson = db.get(Lesson, topic_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found")
    lesson.summary, lesson.status = body.summary.strip(), body.status
    lesson.points = [p.strip() for p in body.points if p.strip()]
    lesson.pitfalls = [p.strip() for p in body.pitfalls if p.strip()]
    lesson.updated_at = now()
    db.commit()
    return {"ok": True}


@router.post("/courses/{course_id}/explanations")
def make_explanations(course_id: int):
    jobs.enqueue(jobs.job_generate_explanations, course_id)
    return {"queued": True}


@router.get("/explanations")
def list_explanations(status: str = "draft", limit: int = 50, db: Session = Depends(get_db)):
    rows = db.scalars(select(Explanation).where(Explanation.status == status)
                      .order_by(Explanation.id).limit(limit))
    return [{"question_id": e.question_id, "question_text": e.question.text,
             "options": e.question.options, "correct_index": e.question.correct_index,
             "text": e.text, "citation": e.citation, "status": e.status} for e in rows]


@router.patch("/explanations/{question_id}")
def set_explanation(question_id: int, status: str, text: str | None = None,
                    db: Session = Depends(get_db)):
    e = db.scalar(select(Explanation).where(Explanation.question_id == question_id))
    if not e or status not in {"approved", "draft", "flagged"}:
        raise HTTPException(404, "Explanation not found")
    e.status = status
    if text is not None:
        e.text = text
    db.commit()
    return {"ok": True}


@router.get("/coach-runs")
def coach_runs(db: Session = Depends(get_db)):
    """What the agent decided and why, plus how often each kind of plan gets done."""
    since = (now() - timedelta(days=30)).date().isoformat()
    totals = {"agent": {"done": 0, "items": 0}, "rules": {"done": 0, "items": 0}}
    for plan in db.scalars(select(StudyPlan).where(StudyPlan.day >= since, StudyPlan.day < coach.today())):
        row = totals.get(plan.source, totals["rules"])
        row["items"] += len(plan.items)
        row["done"] += sum(agent.item_status(db, i) == "done" for i in plan.items)
    runs = db.scalars(select(AgentRun).order_by(AgentRun.id.desc()).limit(50))
    return {"completion": totals, "runs": [
        {"id": r.id, "student": r.user_id, "course": db.get(Course, r.course_id).title, "day": r.day,
         "status": r.status, "note": r.note, "trace": r.trace} for r in runs]}


@router.get("/reports")
def reports(resolved: bool = False, db: Session = Depends(get_db)):
    rows = db.scalars(select(QuestionReport).where(QuestionReport.resolved == resolved).limit(100))
    out = []
    for r in rows:
        q = db.get(Question, r.question_id)
        out.append({"id": r.id, "question_id": r.question_id, "reason": r.reason,
                    "question_text": q.text if q else ""})
    return out


@router.post("/reports/{report_id}/resolve")
def resolve_report(report_id: int, db: Session = Depends(get_db)):
    r = db.get(QuestionReport, report_id)
    if r:
        r.resolved = True
        db.commit()
    return {"ok": True}


# ---------- question bank ----------
@router.get("/bank")
def bank(course_id: int | None = None, status: str | None = None, term: str | None = None,
         q: str = "", offset: int = 0, limit: int = 30, db: Session = Depends(get_db)):
    """Every question, filtered and paged."""
    stmt = select(Question)
    if course_id:
        stmt = stmt.where(Question.course_id == course_id)
    if status:
        stmt = stmt.where(Question.status == status)
    if term:
        stmt = stmt.where(Question.term == term)
    if q.strip():
        stmt = stmt.where(Question.text.contains(q.strip()))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Question.term.desc(), Question.number, Question.id)
                      .offset(offset).limit(min(limit, 100)))
    terms_stmt = select(Question.term).distinct()
    if course_id:
        terms_stmt = terms_stmt.where(Question.course_id == course_id)
    return {"total": total, "items": [QuestionAdmin.model_validate(x).model_dump() for x in rows],
            "terms": sorted((t for t in db.scalars(terms_stmt) if t), reverse=True)}


@router.post("/questions", response_model=QuestionAdmin)
def create_question(body: QuestionNew, db: Session = Depends(get_db)):
    if not db.get(Course, body.course_id):
        raise HTTPException(404, "Course not found")
    if any(not o.strip() for o in body.options):
        raise HTTPException(422, "Fill in all four options")
    q = Question(**body.model_dump(), status="approved", confidence=1.0)
    db.add(q)
    db.commit()
    return q


@router.delete("/questions/{question_id}")
def delete_question(question_id: int, db: Session = Depends(get_db)):
    """Removes a question. One that students already answered is archived instead, so their exam
    history stays intact."""
    q = db.get(Question, question_id)
    if not q:
        raise HTTPException(404, "Question not found")
    used = db.scalar(select(func.count(Answer.id)).where(Answer.question_id == question_id)) or \
        db.scalar(select(func.count(ReviewCard.id)).where(ReviewCard.question_id == question_id))
    if used:
        q.status, q.repeat_group_id = "rejected", None
        db.commit()
        return {"archived": True}
    for model in (Explanation, QuestionReport):
        for row in db.scalars(select(model).where(model.question_id == question_id)):
            db.delete(row)
    db.delete(q)
    db.commit()
    return {"deleted": True}


# ---------- teachers ----------
@router.get("/teachers")
def list_teachers(db: Session = Depends(get_db)):
    rows = db.scalars(select(User).join(Teacher, Teacher.user_id == User.id).order_by(User.id))
    return [{"id": u.id, "phone": u.phone, "name": u.nickname} for u in rows]


@router.post("/teachers")
def add_teacher(phone: str, name: str = "", db: Session = Depends(get_db)):
    phone = normalize_phone(phone)
    if not (phone.startswith("09") and len(phone) == 11 and phone.isdigit()):
        raise HTTPException(422, "Enter a valid mobile number like 09123456789")
    u = db.scalar(select(User).where(User.phone == phone))
    if not u:
        u = User(phone=phone)
        db.add(u)
        db.flush()
    u.nickname = name.strip() or u.nickname
    if not db.get(Teacher, u.id):
        db.add(Teacher(user_id=u.id))
    db.commit()
    return {"id": u.id}


@router.delete("/teachers/{user_id}")
def remove_teacher(user_id: int, db: Session = Depends(get_db)):
    t = db.get(Teacher, user_id)
    if t:
        db.delete(t)
        db.commit()
    return {"ok": True}


def _todo(db: Session) -> dict:
    """What is waiting for an admin."""
    def count(model, *where) -> int:
        return db.scalar(select(func.count(model.id)).where(*where))

    pending = db.execute(
        select(Course.id, Course.title, func.count(Question.id)).join(Question, Question.course_id == Course.id)
        .where(Question.status == "pending").group_by(Course.id, Course.title)).all()
    return {"tickets": count(Ticket, Ticket.status == "open"),
            "reports": count(QuestionReport, QuestionReport.resolved.is_(False)),
            "failed_jobs": count(Job, Job.status == "failed"),
            "running_jobs": count(Job, Job.status.in_(["queued", "running"])),
            "lessons": db.scalar(select(func.count()).select_from(Lesson).where(Lesson.status == "draft")),
            "posts": db.scalar(select(func.count(func.distinct(PostReport.post_id)))
                               .where(PostReport.resolved.is_(False)))
            + len(db.execute(select(ContentReport.kind, ContentReport.ref_id).distinct()
                             .where(ContentReport.resolved.is_(False))).all()),
            "explanations": db.scalar(select(func.count()).select_from(Explanation)
                                      .where(Explanation.status == "draft")),
            "pending": [{"course_id": i, "course": t, "count": n} for i, t, n in pending]}


# ---------- Harekat evidence ----------
@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    week = now - timedelta(days=7)
    users = db.scalar(select(func.count(User.id)))
    active7 = db.scalar(select(func.count(func.distinct(Event.user_id))).where(Event.created_at >= week))
    exams = db.scalar(select(func.count(ExamAttempt.id)).where(ExamAttempt.finished_at.is_not(None)))
    answers = db.scalar(select(func.count(Answer.id)))
    # returning users = users with events on 2+ different days
    day = func.date(Event.created_at)
    per_user_days = db.execute(select(Event.user_id, func.count(func.distinct(day)))
                               .where(Event.user_id.is_not(None)).group_by(Event.user_id)).all()
    returning = sum(1 for _u, d in per_user_days if d >= 2)
    courses = []
    for c in db.scalars(select(Course)):
        t = services.topic_map(db, c.id)
        courses.append({"course": c.title, "approved_questions": t["total_questions"],
                        "terms": len(t["terms"]), "repetition_rate": t["repetition_rate"]})
    return {"users": users, "active_last_7_days": active7, "returning_users": returning,
            "mock_exams_finished": exams, "answers_given": answers, "courses": courses,
            "open_reports": db.scalar(select(func.count(QuestionReport.id)).where(
                QuestionReport.resolved.is_(False))),
            "todo": _todo(db)}
