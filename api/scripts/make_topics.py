"""Propose topics for subjects that have none and sort unsorted questions.

    python -m scripts.make_topics            # every subject
    python -m scripts.make_topics 1211661    # one subject, by code
"""
import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.llm.client import get_llm
from app.models import Course
from app.pipeline import topics


def main() -> None:
    db = SessionLocal()
    stmt = select(Course).where(Course.code != "DEMO-101")
    if sys.argv[1:]:
        stmt = stmt.where(Course.code.in_(sys.argv[1:]))
    llm = get_llm()
    for course in db.scalars(stmt).all():
        made = topics.propose(db, llm, course)
        done, left = topics.sort(db, llm, course.id)
        print(f"{course.title}: {len(made)} topics, {done} questions sorted, {left} without a topic")
    db.close()


if __name__ == "__main__":
    main()
