"""Topics for a subject that has no chapter list yet: propose them from its own questions, then sort
every question into one. An admin can rename or delete them afterwards."""
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm.client import LLM
from ..models import Course, Question, Topic

PROPOSE_SYSTEM = """You organise a university course's multiple-choice question bank (Persian).
From the sample questions, propose 7 to 12 topics, like the chapters of the course textbook, that
together cover the questions without overlapping. Short Persian titles (at most 6 words). No
"other" or "general" topic. Reply as JSON: {"topics": ["...", "..."]}"""

SORT_SYSTEM = """Assign each exam question to the one topic it tests. Use only the topic numbers given.
Use 0 if none fits or the text is too damaged to tell.
Reply as JSON: {"assignments": {"<question number>": <topic number>, ...}} with every question."""

SAMPLE = 300
BATCH = 40


def _line(q: Question) -> str:
    return f"{q.text[:240]} [{' | '.join(o[:50] for o in q.options)}]".replace("\n", " ")


def _questions(db: Session, course_id: int) -> list[Question]:
    return list(db.scalars(select(Question).where(
        Question.course_id == course_id, Question.status != "rejected").order_by(Question.id)))


def propose(db: Session, llm: LLM, course: Course) -> list[Topic]:
    """Creates topics only if the course has none: hand-made lists are never replaced."""
    existing = list(db.scalars(select(Topic).where(Topic.course_id == course.id)))
    qs = _questions(db, course.id)
    if existing or not qs:
        return existing
    sample = qs[::max(1, len(qs) // SAMPLE)]
    reply = llm.chat_json(PROPOSE_SYSTEM,
                          f"Course: {course.title}\n\n" + "\n".join(_line(q) for q in sample))
    titles = dict.fromkeys(t.strip()[:200] for t in reply.get("topics", []) if str(t).strip())
    topics = [Topic(course_id=course.id, title=t) for t in titles]
    db.add_all(topics)
    db.commit()
    return topics


def sort(db: Session, llm: LLM, course_id: int) -> tuple[int, int]:
    """Sorts the questions that have no topic. Returns (sorted, left without one)."""
    topics = list(db.scalars(select(Topic).where(Topic.course_id == course_id).order_by(Topic.id)))
    todo = [q for q in _questions(db, course_id) if q.topic_id is None]
    if not topics or not todo:
        return 0, len(todo)
    listing = "\n".join(f"{i}: {t.title}" for i, t in enumerate(topics, start=1))
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    prompts = [f"Topics:\n{listing}\n\nQuestions:\n" + "\n".join(
        f"{n}. {_line(q)}" for n, q in enumerate(batch, start=1)) for batch in batches]

    def ask(prompt: str) -> dict:
        for _ in range(2):
            try:
                return llm.chat_json(SORT_SYSTEM, prompt).get("assignments", {})
            except ValueError:
                pass
        return {}

    with ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(pool.map(ask, prompts))
    done = 0
    for batch, reply in zip(batches, replies, strict=True):
        for n, q in enumerate(batch, start=1):
            choice = str(reply.get(str(n), 0))
            if choice.isdigit() and 1 <= int(choice) <= len(topics):
                q.topic_id = topics[int(choice) - 1].id
                done += 1
    db.commit()
    return done, len(todo) - done
