from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm.client import LLM
from ..llm.prompts import TAG_SYSTEM
from ..models import Question, Topic


def tag_question(db: Session, llm: LLM, q: Question) -> None:
    if not q.course_id:
        return
    topics = db.scalars(select(Topic).where(Topic.course_id == q.course_id)).all()
    if not topics:
        return
    listing = "\n".join(f"{t.id}: {t.chapter} - {t.title}" for t in topics)
    prompt = f"Topics:\n{listing}\n\nQuestion:\n{q.text}\n" + "\n".join(
        f"{i + 1}) {o}" for i, o in enumerate(q.options))
    try:
        data = llm.chat_json(TAG_SYSTEM, prompt)
    except ValueError:
        return
    tid = data.get("topic_id")
    if tid in {t.id for t in topics} and float(data.get("confidence", 0)) >= 0.4:
        q.topic_id = tid
