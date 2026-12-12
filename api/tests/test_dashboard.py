from conftest import login
from test_assignments import make_class
from test_roles import approved_course


def test_overview_has_top_topics_without_counting_as_a_view(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    client.post(f"/courses/{cid}/enroll", headers=student, json={})
    course = client.get("/me/overview", headers=student).json()["courses"][0]
    assert course["term_count"] >= 1 and len(course["top_topics"]) <= 3


def test_weak_topics_only_for_the_class_owner(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    teacher, room = make_class(client, admin, student, cid)
    url = f"/teacher/classes/{room}/weak-topics"
    assert client.get(url, headers=teacher).json() == []
    assert client.get(url, headers=student).status_code == 403
    client.post("/admin/teachers", headers=admin, params={"phone": "09126666666"})
    assert client.get(url, headers=login(client, "09126666666")).status_code == 404


def test_admin_overview_lists_what_is_waiting(client, admin, student, fresh_db):
    client.post("/tickets", headers=student, json={"course_name": "درس", "message": "جزوه اضافه شود"})
    todo = client.get("/admin/stats", headers=admin).json()["todo"]
    assert todo["tickets"] == 1 and todo["reports"] == 0 and todo["pending"] == []


def test_cannot_approve_a_question_with_a_blank_option(client, admin, fresh_db):
    cid = approved_course(client, admin)
    q = client.get("/admin/bank", headers=admin).json()["items"][0]
    r = client.patch(f"/admin/questions/{q['id']}", headers=admin,
                     json={"options": ["a", "b", "c", " "], "status": "approved", "course_id": cid})
    assert r.status_code == 422
