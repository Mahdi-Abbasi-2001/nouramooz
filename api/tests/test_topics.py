from app.db import SessionLocal
from app.models import Course, Question
from app.pipeline import topics


class Sorter:
    def chat_json(self, system, user):
        if "propose" in system:
            return {"topics": ["اول", "دوم", "اول"]}
        return {"assignments": {"1": 1, "2": 2, "3": 0}}


def test_topics_are_proposed_sorted_and_editable(client, admin, fresh_db):
    db = SessionLocal()
    course = Course(code="T1", title="t")
    db.add(course)
    db.flush()
    for i in range(3):
        db.add(Question(course_id=course.id, text=f"question {i}", options=["a", "b", "c", "d"]))
    db.commit()
    made = topics.propose(db, Sorter(), course)
    assert [t.title for t in made] == ["اول", "دوم"]
    assert topics.sort(db, Sorter(), course.id) == (2, 1)
    assert len(topics.propose(db, Sorter(), course)) == 2  # never replaced
    first = made[0].id
    db.close()

    assert client.patch(f"/admin/topics/{first}", headers=admin, json={"title": "نو"}).status_code == 200
    assert client.delete(f"/admin/topics/{first}", headers=admin).status_code == 200
    items = client.get("/admin/bank", headers=admin).json()
    assert items["total"] == 3 and sum(q["topic_id"] is None for q in items["items"]) == 2
