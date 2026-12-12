"""Demo data so the whole app can be tried without an LLM key.

Run:  python -m scripts.seed_demo
Creates a demo course with 3 terms of approved questions (some repeated), topics and explanations.
Real questions must come from real papers through the ingestion pipeline.
"""
from app.db import Base, SessionLocal, engine
from app.models import Course, Explanation, Question, RepeatGroup, Topic

TOPICS = [("زمان‌ها", "فصل ۱"), ("حروف اضافه", "فصل ۲"), ("درک مطلب", "فصل ۳")]

Q = {  # key -> (topic index, text, options, correct)
    "perfect": (0, "She ___ here since 2020.", ["lives", "has lived", "lived", "is living"], 1),
    "past": (0, "Yesterday he ___ to the market.", ["go", "goes", "went", "has gone"], 2),
    "prep": (1, "I am interested ___ music.", ["on", "in", "at", "for"], 1),
    "prep2": (1, "He arrived ___ Tehran last night.", ["at", "on", "to", "in"], 3),
    "read": (2, "The main idea of a paragraph is usually found in its ___ sentence.", ["topic", "last", "middle", "second"], 0),
}
TERMS = {"14021": ["perfect", "prep", "read"], "14022": ["perfect", "past", "prep2"],
         "14031": ["perfect", "prep", "past", "read"]}
EXPL = {"perfect": ("از since برای حال کامل استفاده می‌شود: have/has + اسم مفعول.", "کتاب درسی، ص ۲۱"),
        "prep": ("بعد از interested همیشه حرف اضافه in می‌آید.", "کتاب درسی، ص ۴۷")}


def main() -> None:
    Base.metadata.create_all(engine)
    db = SessionLocal()
    if db.query(Course).filter_by(code="DEMO-101").first():
        print("Demo data already exists")
        return
    course = Course(code="DEMO-101", title="زبان عمومی (نمونه آزمایشی)", exam_question_count=8, exam_minutes=15)
    db.add(course)
    db.flush()
    topics = []
    for title, chapter in TOPICS:
        t = Topic(course_id=course.id, title=title, chapter=chapter)
        db.add(t)
        topics.append(t)
    db.flush()
    groups: dict[str, RepeatGroup] = {}
    seen_count: dict[str, int] = {}
    for term, keys in TERMS.items():
        for n, key in enumerate(keys, 1):
            ti, text, options, correct = Q[key]
            seen_count[key] = seen_count.get(key, 0) + 1
            q = Question(course_id=course.id, term=term, number=n, text=text, options=options,
                         correct_index=correct, confidence=1.0, status="approved", topic_id=topics[ti].id)
            db.add(q)
            db.flush()
            if key in EXPL and seen_count[key] == 1:
                text_e, cite = EXPL[key]
                db.add(Explanation(question_id=q.id, text=text_e, citation=cite, status="approved"))
            if key in ("perfect", "prep", "past", "read"):
                g = groups.setdefault(key, RepeatGroup(course_id=course.id))
                if g.id is None:
                    db.add(g)
                    db.flush()
                q.repeat_group_id = g.id
    db.commit()
    print("Seeded demo course DEMO-101")


if __name__ == "__main__":
    main()
