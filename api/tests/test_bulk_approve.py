from app.db import SessionLocal
from app.models import Course, Question


def add(db, cid, text="a question long enough", options=("a1", "b2", "c3", "d4"), key=0, group=None,
        status="pending"):
    q = Question(course_id=cid, text=text, options=list(options), correct_index=key, term="14041",
                 repeat_group_id=group, status=status)
    db.add(q)
    return q


def test_only_complete_questions_are_approved(client, admin, student, fresh_db):
    db = SessionLocal()
    course = Course(code="T1", title="t")
    db.add(course)
    db.flush()
    cid = course.id
    add(db, cid)
    add(db, cid, key=None)  # no answer
    add(db, cid, options=("a", "b", "c", ""))  # unreadable option
    add(db, cid, options=("a", "a", "c", "d"))  # copied option
    add(db, cid, status="rejected")
    db.flush()
    from app.models import RepeatGroup

    groups = [RepeatGroup(course_id=cid), RepeatGroup(course_id=cid)]
    db.add_all(groups)
    db.flush()
    # same answer in another order: fine. Different answers: a human decides.
    add(db, cid, options=("tehran", "shiraz", "tabriz", "yazd"), key=0, group=groups[0].id)
    add(db, cid, options=("yazd", "tehran", "shiraz", "tabriz"), key=1, group=groups[0].id)
    add(db, cid, options=("tehran", "shiraz", "tabriz", "yazd"), key=0, group=groups[1].id)
    add(db, cid, options=("tehran", "shiraz", "tabriz", "yazd"), key=2, group=groups[1].id)
    db.commit()
    db.close()

    url = f"/admin/courses/{cid}/bulk-approve"
    assert client.get(url, headers=admin).json() == {"ready": 3, "incomplete": 3, "conflicting": 2}
    assert client.post(url, headers=student).status_code == 403
    assert client.post(url, headers=admin).json()["approved"] == 3
    assert client.get(url, headers=admin).json()["ready"] == 0
    assert client.get("/admin/bank?status=rejected", headers=admin).json()["total"] == 1
