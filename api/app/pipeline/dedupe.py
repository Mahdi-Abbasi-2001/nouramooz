"""Near-duplicate detection across terms using embeddings (cosine similarity)."""
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm.client import LLM
from ..models import Question, RepeatGroup

SIMILARITY_THRESHOLD = 0.92


def question_text_for_embedding(q: Question) -> str:
    return q.text + " | " + " | ".join(q.options)


def cosine(a: list[float], b: list[float]) -> float:
    va, vb = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    return float(va @ vb / denom) if denom else 0.0


def embed_questions(db: Session, llm: LLM, questions: list[Question]) -> None:
    todo = [q for q in questions if q.embedding is None]
    if not todo:
        return
    vectors = llm.embed([question_text_for_embedding(q) for q in todo])
    for q, v in zip(todo, vectors, strict=True):
        q.embedding = v


def assign_repeat_groups(db: Session, course_id: int, threshold: float = SIMILARITY_THRESHOLD) -> int:
    """Group questions of one course whose embeddings are near-identical. Returns groups touched."""
    db.flush()  # autoflush is off; make freshly computed embeddings visible to the query
    qs = db.scalars(select(Question).where(
        Question.course_id == course_id, Question.status != "rejected",
        Question.embedding.is_not(None))).all()
    qs = [q for q in qs if q.embedding]  # belt and braces: skip empty vectors
    touched = 0
    for q in qs:
        if q.repeat_group_id is not None:
            continue
        match = next((o for o in qs if o.id != q.id and o.term != q.term
                      and cosine(q.embedding, o.embedding) >= threshold), None)
        if not match:
            continue
        if match.repeat_group_id is None:
            g = RepeatGroup(course_id=course_id)
            db.add(g)
            db.flush()
            match.repeat_group_id = g.id
        q.repeat_group_id = match.repeat_group_id
        touched += 1
    return touched
