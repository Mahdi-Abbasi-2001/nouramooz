"""Background jobs. RQ worker in production; inline when JOBS_INLINE=true (dev, tests)."""
from .config import get_settings
from .db import SessionLocal


def job_process_paper(paper_id: int) -> None:
    from .pipeline.ingest import process_paper

    db = SessionLocal()
    try:
        process_paper(db, paper_id)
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


def enqueue(fn, *args, background=None):
    s = get_settings()
    if s.jobs_inline:
        if background is not None:  # reply first: a whole booklet takes minutes
            background.add_task(_quietly, fn, *args)
        else:
            _quietly(fn, *args)
        return None
    from redis import Redis
    from rq import Queue

    return Queue("nouramooz", connection=Redis.from_url(s.redis_url)).enqueue(fn, *args, job_timeout=3600)


def _quietly(fn, *args) -> None:
    try:
        fn(*args)
    except Exception:  # failure is recorded on the paper by the pipeline; don't 500 the request
        pass
