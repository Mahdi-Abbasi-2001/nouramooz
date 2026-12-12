from datetime import datetime, timedelta, timezone

from conftest import login
from test_roles import approved_course

from app.db import SessionLocal
from app.models import ExamAttempt


def later(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def make_class(client, admin, student, cid):
    client.post("/admin/teachers", headers=admin, params={"phone": "09125555555"})
    teacher = login(client, "09125555555")
    room = client.post("/teacher/classes", headers=teacher,
                       json={"title": "کلاس", "course_id": cid}).json()
    client.patch("/me", headers=student, json={"nickname": "سارا"})
    client.post("/me/classes", headers=student, json={"code": room["code"]})
    return teacher, room["id"]


def test_assignment_flow_one_attempt_and_results(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    teacher, room = make_class(client, admin, student, cid)
    url = f"/teacher/classes/{room}/assignments"
    body = {"title": "تمرین ۱", "count": 2, "minutes": 10, "due_at": later(2)}
    assert client.post(url, headers=teacher, json={**body, "count": 50}).status_code == 409
    assert client.post(url, headers=teacher, json={**body, "due_at": later(-1)}).status_code == 422
    assert client.post(url, headers=student, json=body).status_code == 403
    aid = client.post(url, headers=teacher, json=body).json()["id"]

    assert client.get("/me/assignments", headers=student).json()[0]["status"] == "new"
    first = client.post(f"/me/assignments/{aid}/start", headers=student).json()
    q = first["questions"][0]["id"]
    r = client.post(f"/exams/{first['attempt_id']}/answer", headers=student,
                    json={"question_id": q, "chosen_index": 0})
    assert r.json() == {"saved": True}  # no feedback during an assignment
    again = client.post(f"/me/assignments/{aid}/start", headers=student).json()
    assert again["attempt_id"] == first["attempt_id"] and again["chosen"] == {str(q): 0}
    client.post(f"/exams/{first['attempt_id']}/finish", headers=student)
    assert client.post(f"/me/assignments/{aid}/start", headers=student).status_code == 409

    row = client.get(url, headers=teacher).json()[0]
    assert row["submitted"] == 1 and row["students"] == 1 and row["average_score"] is not None
    detail = client.get(f"/teacher/assignments/{aid}", headers=teacher).json()
    assert detail["students"][0]["status"] == "done" and len(detail["hardest"]) == 2


def test_time_limit_is_enforced_and_outsiders_blocked(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    teacher, room = make_class(client, admin, student, cid)
    aid = client.post(f"/teacher/classes/{room}/assignments", headers=teacher,
                      json={"title": "تمرین", "count": 1, "minutes": 5, "due_at": later(1)}).json()["id"]
    outsider = login(client, "09127777777")
    assert client.post(f"/me/assignments/{aid}/start", headers=outsider).status_code == 404
    client.post("/admin/teachers", headers=admin, params={"phone": "09126666666"})
    other = login(client, "09126666666")
    assert client.get(f"/teacher/assignments/{aid}", headers=other).status_code == 404

    ex = client.post(f"/me/assignments/{aid}/start", headers=student).json()
    db = SessionLocal()
    attempt = db.get(ExamAttempt, ex["attempt_id"])
    attempt.started_at = datetime.now(timezone.utc) - timedelta(minutes=20)
    db.commit()
    db.close()
    late = client.post(f"/exams/{ex['attempt_id']}/answer", headers=student,
                       json={"question_id": ex["questions"][0]["id"], "chosen_index": 0})
    assert late.status_code == 409
    assert client.get("/me/assignments", headers=student).json()[0]["status"] == "closed"
    assert client.delete(f"/teacher/assignments/{aid}", headers=teacher).status_code == 200
    assert client.get("/me/assignments", headers=student).json() == []
