"""Background jobs. RQ worker in production; inline when JOBS_INLINE=true (dev, tests)."""
import queue
import threading

from .config import get_settings
from .db import SessionLocal


def job_parse(job_id: int) -> None:
    from .models import Job, now
    from .pipeline.ingest import process_paper

    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if not job or job.status == "cancelled":
            return
        job.status, job.error, job.done_exams, job.added, job.skipped = "running", "", 0, 0, 0
        db.commit()
        try:
            process_paper(db, job.paper_id, job_id=job_id)
            job = db.get(Job, job_id)
            db.refresh(job)
            if job.status == "running":
                job.status = "done"
        except Exception as e:
            db.rollback()
            job = db.get(Job, job_id)
            job.status, job.error = "failed", str(e)[:1000]
        job.finished_at = now()
        db.commit()
    finally:
        db.close()


def job_book(job_id: int) -> None:
    from .llm.client import get_llm
    from .models import BookJob, now
    from .pipeline import book

    db = SessionLocal()
    try:
        job = db.get(BookJob, job_id)
        if not job or job.status == "cancelled":
            return
        job.status, job.error = "running", ""
        job.done_pages = job.ocr_pages = job.empty_pages = 0
        db.commit()
        try:
            book.process(db, get_llm(), job)
        except Exception as e:
            db.rollback()
            job = db.get(BookJob, job_id)
            job.status, job.error = "failed", str(e)[:1000]
        job.finished_at = now()
        db.commit()
    finally:
        db.close()


def job_generate_lessons(course_id: int) -> None:
    from sqlalchemy import select

    from .llm.client import get_llm
    from .models import Topic
    from .pipeline import lessons

    db = SessionLocal()
    try:
        llm = get_llm()
        for topic in db.scalars(select(Topic).where(Topic.course_id == course_id)).all():
            try:
                lessons.generate(db, llm, topic)
                db.commit()  # keep each finished lesson even if a later one fails
            except ValueError:
                db.rollback()
    finally:
        db.close()


def job_generate_explanations(course_id: int) -> int:
    """Draft explanations for every approved question that has a key and none yet."""
    from sqlalchemy import select

    from .llm.client import get_llm
    from .models import Question
    from .pipeline.explain import generate_explanation

    db = SessionLocal()
    n = 0
    try:
        llm = get_llm()
        qs = db.scalars(select(Question).where(
            Question.course_id == course_id, Question.status == "approved",
            Question.correct_index.is_not(None))).all()
        for q in qs:
            if q.explanation is None and generate_explanation(db, llm, q):
                n += 1
        db.commit()
    finally:
        db.close()
    return n


_queue: "queue.Queue[tuple]" = queue.Queue()
_worker: threading.Thread | None = None
_lock = threading.Lock()


def _work() -> None:
    while True:
        fn, args = _queue.get()
        _quietly(fn, *args)


def enqueue(fn, *args):
    """RQ in production. Inline (no Redis): one background thread that runs jobs in order."""
    global _worker
    s = get_settings()
    if s.jobs_sync:
        _quietly(fn, *args)
    elif s.jobs_inline:
        with _lock:
            if _worker is None:
                _worker = threading.Thread(target=_work, daemon=True)
                _worker.start()
        _queue.put((fn, args))
    else:
        from redis import Redis
        from rq import Queue

        Queue("nouramooz", connection=Redis.from_url(s.redis_url)).enqueue(fn, *args, job_timeout=7200)


def resume_interrupted() -> None:
    """Inline jobs die with the server. Run unfinished ones again: questions already saved are
    recognised and skipped."""
    from sqlalchemy import select

    from .models import BookJob, Job

    s = get_settings()
    if not s.jobs_inline or s.jobs_sync:
        return
    db = SessionLocal()
    try:
        for job in db.scalars(select(Job).where(Job.status.in_(["queued", "running"]))):
            enqueue(job_parse, job.id)
        for job in db.scalars(select(BookJob).where(BookJob.status.in_(["queued", "running"]))):
            enqueue(job_book, job.id)
    finally:
        db.close()


def _quietly(fn, *args) -> None:
    try:
        fn(*args)
    except Exception:  # failure is recorded on the job/paper; a job must never take the server down
        pass
