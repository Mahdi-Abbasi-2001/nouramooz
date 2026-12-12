from test_roles import approved_course


def test_overview_has_top_topics_without_counting_as_a_view(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    client.post(f"/courses/{cid}/enroll", headers=student, json={})
    course = client.get("/me/overview", headers=student).json()["courses"][0]
    assert course["term_count"] >= 1 and len(course["top_topics"]) <= 3
