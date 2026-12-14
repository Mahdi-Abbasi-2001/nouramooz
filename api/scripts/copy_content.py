"""Fill an empty server database with the question bank from a local SQLite file.

    python -m scripts.copy_content /path/to/demo.db [--courses 1,2]

The target is DATABASE_URL. Only study content is copied: courses, topics, questions, explanations,
lessons, written questions and textbook passages. No users and nothing they did. Uploaded files are not copied.
"""
import sys

from sqlalchemy import create_engine, func, select, text

from app.db import engine
from app.migrate import migrate
from app.models import (
    BookChunk,
    Course,
    CourseAlias,
    Essay,
    Explanation,
    Lesson,
    Page,
    Paper,
    Question,
    RepeatGroup,
    Topic,
)


def copy(source_url: str, courses: list[int] | None = None) -> dict[str, int]:
    migrate()
    source = create_engine(source_url)
    with source.connect() as src, engine.begin() as dst:
        if dst.execute(select(func.count()).select_from(Course.__table__)).scalar():
            raise SystemExit("The target already has courses; this only fills an empty database")

        def rows(model, column=None, wanted=None):
            query = select(model.__table__)
            if column is not None and wanted is not None:
                query = query.where(model.__table__.c[column].in_(wanted))
            return [dict(r) for r in src.execute(query).mappings()]

        picked = {"course": rows(Course, "id", courses)}
        ids = [c["id"] for c in picked["course"]] if courses else None
        topics = rows(Topic, "course_id", ids)
        questions = rows(Question, "course_id", ids)
        used = {key: {q[key] for q in questions if q[key]} for key in ("paper_id", "page_id")}
        papers = rows(Paper, "id", used["paper_id"] if courses else None)
        for p in papers:
            p["uploaded_by"] = None
            if ids and p["course_id"] not in ids:
                p["course_id"] = None
        topic_ids = [t["id"] for t in topics] if courses else None
        plan = [
            (Course, picked["course"]),
            (CourseAlias, rows(CourseAlias, "course_id", ids)),
            (Topic, topics),
            (Paper, papers),
            (Page, rows(Page, "id", used["page_id"] if courses else None)),
            (RepeatGroup, rows(RepeatGroup, "course_id", ids)),
            (Question, questions),
            (Explanation, rows(Explanation, "question_id", [q["id"] for q in questions] if courses else None)),
            (Lesson, rows(Lesson, "topic_id", topic_ids)),
            (Essay, rows(Essay, "course_id", ids)),
            (BookChunk, rows(BookChunk, "course_id", ids)),
        ]
        done = {}
        for model, batch in plan:
            table = model.__table__
            if batch:
                dst.execute(table.insert(), batch)
            done[table.name] = len(batch)
            # rows kept their ids, so PostgreSQL's counters must be moved past them
            if dst.dialect.name == "postgresql" and "id" in table.c and batch:
                dst.execute(text(f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                                 f"(SELECT max(id) FROM {table.name}))"))
    return done


def main(argv: list[str]) -> None:
    if not argv:
        raise SystemExit(__doc__)
    courses = [int(x) for x in argv[argv.index("--courses") + 1].split(",")] if "--courses" in argv else None
    for name, n in copy(f"sqlite:///{argv[0]}", courses).items():
        print(f"{name}: {n}")


if __name__ == "__main__":
    main(sys.argv[1:])
