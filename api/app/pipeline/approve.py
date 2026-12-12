"""Which pending questions are complete enough to publish without reading them one by one."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm.client import local_embedding
from ..models import Question
from . import dedupe

SAME_ANSWER = 0.8


def is_complete(q: Question) -> bool:
    options = [o.strip() for o in q.options]
    return (len(options) == 4 and all(options) and len(set(options)) == 4
            and q.correct_index is not None and 0 <= q.correct_index <= 3
            and len(q.text.strip()) >= 10 and q.text != "(unreadable)")


def _conflicting_groups(db: Session, course_id: int) -> set[int]:
    """Repeat groups whose copies disagree about the answer: someone has to look at those.
    Compared by the answer's text, because the order of options changes between terms."""
    answers: dict[int, list] = {}
    for q in db.scalars(select(Question).where(
            Question.course_id == course_id, Question.status != "rejected",
            Question.repeat_group_id.is_not(None))):
        if q.correct_index is not None and q.correct_index < len(q.options):
            answers.setdefault(q.repeat_group_id, []).append(
                local_embedding(q.options[q.correct_index]))
    return {group for group, vectors in answers.items()
            if any(dedupe.cosine(vectors[0], v) < SAME_ANSWER for v in vectors[1:])}


def sort_pending(db: Session, course_id: int) -> tuple[list[Question], int, int]:
    """(ready to approve, how many are incomplete, how many have conflicting answers)."""
    conflicts = _conflicting_groups(db, course_id)
    ready, incomplete, conflicting = [], 0, 0
    for q in db.scalars(select(Question).where(Question.course_id == course_id,
                                               Question.status == "pending")):
        if not is_complete(q):
            incomplete += 1
        elif q.repeat_group_id in conflicts:
            conflicting += 1
        else:
            ready.append(q)
    return ready, incomplete, conflicting
