from datetime import datetime, timedelta, timezone

from conftest import FakeLLM
from test_flow import setup_course, upload

from app.db import SessionLocal
from app.models import Question, ReviewCard, Topic


def question(number, text):
    return {"number": number, "text": text, "options": ["a1", "b2", "c3", "d4"], "correct_index": 1}


def make_course(client, admin, per_topic=4):
    """Two topics: the first appears in both terms, the second in one."""
    a = [question(n, f"common A {n} zebra{n}") for n in range(per_topic)]
    b = [question(n, f"common B {n} quartz{n}") for n in range(per_topic)]
    rare = [question(9, "rare walrus question")]
    FakeLLM.papers = {"A": {"course_code": "1213004", "term": "14021", "questions": a + rare},
                      "B": {"course_code": "1213004", "term": "14031", "questions": b}}
    FakeLLM.term_a_images.clear()
    cid = setup_course(client, admin)
    upload(client, admin, 10, "A", "14021")
    upload(client, admin, 200, "B", "14031")
    db = SessionLocal()
    first = db.query(Topic).filter_by(course_id=cid).first()
    other = Topic(course_id=cid, title="واژگان", chapter="2")
    db.add(other)
    db.flush()
    for q in db.query(Question).all():
        q.status, q.repeat_group_id = "approved", None
        q.topic_id = other.id if "rare" in q.text else first.id
    db.commit()
    db.close()
    return cid


def plan(client, headers, cid):
    r = client.get("/coach/today", headers=headers, params={"course_id": cid})
    assert r.status_code == 200, r.text
    return r.json()


def test_new_student_gets_frequent_topic_first_within_time(client, admin, student, fresh_db):
    cid = make_course(client, admin, per_topic=8)
    p = plan(client, student, cid)
    assert [i["type"] for i in p["items"]] == ["practice", "practice"]
    assert p["items"][0]["title"] == "گرامر" and p["items"][0]["count"] == 10
    assert "۲ از ۲ ترم" in p["items"][0]["reason"]
    assert sum(i["count"] for i in p["items"]) <= p["minutes"]
    assert "question_ids" not in p["items"][0]
    assert plan(client, student, cid) == p  # same plan all day


def test_start_finish_marks_done_then_review_shows_up(client, admin, student, fresh_db):
    cid = make_course(client, admin)
    client.put("/coach/settings", headers=student, json={"minutes": 5})
    p = plan(client, student, cid)
    assert sum(i["count"] for i in p["items"]) == 5

    ex = client.post(f"/coach/today/{cid}/0/start", headers=student).json()
    assert ex["kind"] == "practice" and len(ex["questions"]) == p["items"][0]["count"]
    for q in ex["questions"]:  # all wrong
        client.post(f"/exams/{ex['attempt_id']}/answer", headers=student,
                    json={"question_id": q["id"], "chosen_index": 3})
    client.post(f"/exams/{ex['attempt_id']}/finish", headers=student)
    assert plan(client, student, cid)["items"][0]["status"] == "done"

    db = SessionLocal()
    cards = db.query(ReviewCard).all()
    for c in cards:
        c.due = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()
    client.put("/coach/settings", headers=student, json={"minutes": 20})  # rebuild today's plan
    again = plan(client, student, cid)
    assert again["items"][0]["type"] == "review" and again["items"][0]["count"] == len(cards)
    assert client.post(f"/coach/today/{cid}/0/start", headers=student).status_code == 422


def test_skip_and_bad_requests(client, admin, student, fresh_db):
    cid = make_course(client, admin)
    plan(client, student, cid)
    client.post(f"/coach/today/{cid}/0", headers=student, json={"status": "skipped"})
    assert plan(client, student, cid)["items"][0]["status"] == "skipped"
    assert client.post(f"/coach/today/{cid}/9", headers=student,
                       json={"status": "done"}).status_code == 404
    assert client.put("/coach/settings", headers=student, json={"minutes": 1}).status_code == 422
    # another user has no plan item to start
    assert client.post(f"/coach/today/{cid}/0/start", headers=admin).status_code == 404


def test_last_days_put_missed_questions_first(client, admin, student, fresh_db):
    cid = make_course(client, admin)
    ex = client.post("/exams", headers=student,
                     json={"course_id": cid, "kind": "practice", "count": 2}).json()
    for q in ex["questions"]:
        client.post(f"/exams/{ex['attempt_id']}/answer", headers=student,
                    json={"question_id": q["id"], "chosen_index": 0})
    exam = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    client.post(f"/courses/{cid}/enroll", headers=student, json={"exam_date": exam})
    p = plan(client, student, cid)
    assert p["cram"] and p["items"][0]["title"] == "سؤال‌هایی که اشتباه زده‌ای"
    assert p["items"][0]["count"] == 2


def test_course_without_questions_has_no_plan(client, admin, student, fresh_db):
    cid = setup_course(client, admin)
    assert plan(client, student, cid)["items"] == []
