"""Explanations grounded in textbook passages (retrieval by embedding similarity)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm.client import LLM
from ..llm.prompts import EXPLAIN_SYSTEM
from ..models import BookChunk, Explanation, Question
from .dedupe import cosine, question_text_for_embedding


def top_chunks(db: Session, llm: LLM, q: Question, k: int = 3) -> list[BookChunk]:
    chunks = db.scalars(select(BookChunk).where(
        BookChunk.course_id == q.course_id, BookChunk.embedding.is_not(None))).all()
    if not chunks:
        return []
    qv = llm.embed([question_text_for_embedding(q)])[0]
    return sorted(chunks, key=lambda c: cosine(qv, c.embedding), reverse=True)[:k]


def generate_explanation(db: Session, llm: LLM, q: Question) -> Explanation | None:
    if q.correct_index is None:
        return None
    chunks = top_chunks(db, llm, q)
    passages = "\n\n".join(f"[page {c.page}]\n{c.text}" for c in chunks) or "(no textbook passages available)"
    opts = "\n".join(f"{i + 1}) {o}" for i, o in enumerate(q.options))
    prompt = (f"Question:\n{q.text}\n{opts}\nCorrect option: {q.correct_index + 1}\n\n"
              f"Textbook passages:\n{passages}")
    data = llm.chat_json(EXPLAIN_SYSTEM, prompt)
    page = data.get("cited_page")
    valid_pages = {c.page for c in chunks}
    citation = f"کتاب درسی، ص {page}" if page in valid_pages else ""
    exp = q.explanation or Explanation(question_id=q.id, text="")
    exp.text = str(data.get("explanation", "")).strip()
    exp.citation = citation
    exp.status = "draft"
    db.add(exp)
    return exp
