from test_coach import make_course
from test_progress import answer_exam


def test_report_and_evidence_hold_counts_only(client, admin, student, fresh_db):
    cid = make_course(client, admin)
    answer_exam(client, student, cid)
    report = client.get(f"/admin/courses/{cid}/repetition-report", headers=admin).json()
    assert report["questions"] == 9 and report["terms"] == 2 and "zebra" not in str(report)
    [week] = client.get("/admin/evidence", headers=admin).json()
    assert week["active_users"] == 1 and week["exams_finished"] == 1 and week["new_users"] == 1
    assert "0912" not in str(week)
    assert client.get("/admin/evidence", headers=student).status_code == 403


def test_feedback_reaches_the_admin_and_is_limited(client, admin, student, fresh_db):
    for _ in range(5):
        assert client.post("/feedback", headers=student, json={"text": "عالی بود"}).status_code == 200
    assert client.post("/feedback", headers=student, json={"text": "دوباره"}).status_code == 429
    items = client.get("/admin/feedback", headers=admin).json()
    assert client.get("/admin/stats", headers=admin).json()["todo"]["feedback"] == len(items)
    client.post(f"/admin/feedback/{items[0]['id']}/resolve", headers=admin)
    assert client.get("/admin/stats", headers=admin).json()["todo"]["feedback"] == len(items) - 1
    assert client.get("/admin/feedback", headers=admin).json()[-1]["resolved"] is True
    assert client.get("/admin/feedback", headers=student).status_code == 403
