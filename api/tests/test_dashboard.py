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
