"""A short study note per topic, drafted from the topic's approved questions and any textbook text.
It is a draft until an admin publishes it."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm.client import LLM
from ..models import BookChunk, Lesson, Question, Topic, now
from .dedupe import cosine

LESSON_SYSTEM = """You write a short Persian study note for one topic of a university course.
Base it on the given exam questions with their correct answers, and on the textbook passages if any.
Teach the ideas; do not list the questions. Do not state facts the material does not support.
Never mention exams files, booklets, sources or where the questions came from.
Return ONLY JSON: {"summary": "4 to 6 sentences", "points": ["5 to 8 key facts to remember"],
"pitfalls": ["2 to 4 mistakes or mix-ups students make"]}"""

MAX_QUESTIONS = 60


def material(db: Session, llm: LLM, topic: Topic) -> str:
    qs = db.scalars(select(Question).where(
        Question.topic_id == topic.id, Question.status == "approved",
        Question.correct_index.is_not(None)).order_by(Question.id)).all()
    if not qs:
        return ""
    sample = qs[::max(1, len(qs) // MAX_QUESTIONS)][:MAX_QUESTIONS]
    lines = [f"- {q.text[:250]} => {q.options[q.correct_index][:120]}" for q in sample]
    text = f"Course: {topic.course.title}\nTopic: {topic.title}\n\nQuestions and correct answers:\n" + "\n".join(lines)
    chunks = db.scalars(select(BookChunk).where(BookChunk.course_id == topic.course_id,
                                                BookChunk.embedding.is_not(None))).all()
    if chunks:
        vector = llm.embed([topic.title])[0]
        best = sorted(chunks, key=lambda c: cosine(vector, c.embedding), reverse=True)[:4]
        text += "\n\nTextbook passages:\n" + "\n\n".join(c.text[:1500] for c in best)
    return text


def generate(db: Session, llm: LLM, topic: Topic) -> Lesson | None:
    """Writes or replaces the draft. A published lesson is never overwritten."""
    lesson = db.get(Lesson, topic.id)
    if lesson and lesson.status == "published":
        return lesson
    prompt = material(db, llm, topic)
    if not prompt:
        return None
    data = llm.chat_json(LESSON_SYSTEM, prompt)
    summary = str(data.get("summary", "")).strip()
    if not summary:
        return None
    lesson = lesson or Lesson(topic_id=topic.id)
    lesson.summary = summary
    lesson.points = [str(p).strip() for p in data.get("points", []) if str(p).strip()]
    lesson.pitfalls = [str(p).strip() for p in data.get("pitfalls", []) if str(p).strip()]
    lesson.status, lesson.updated_at = "draft", now()
    db.add(lesson)
    return lesson
