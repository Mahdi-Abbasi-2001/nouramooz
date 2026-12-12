from conftest import FakeLLM, login
from test_flow import OTHER, paper, setup_course, upload

NEW = {"text": "سؤال دستی آزمایشی؟", "options": ["a", "b", "c", "d"], "correct_index": 1}


def approved_course(client, admin):
    FakeLLM.papers = {"A": paper("14021", OTHER)}
    FakeLLM.term_a_images.clear()
    cid = setup_course(client, admin)
    upload(client, admin, 10, "A", "14021")
    for q in client.get("/admin/questions", headers=admin).json():
        client.patch(f"/admin/questions/{q['id']}", headers=admin, json={"status": "approved"})
    return cid


def take_exam(client, headers, cid):
    ex = client.post("/exams", headers=headers, json={"course_id": cid, "kind": "mock"}).json()
    for q in ex["questions"]:
        client.post(f"/exams/{ex['attempt_id']}/answer", headers=headers,
                    json={"question_id": q["id"], "chosen_index": 0})
    client.post(f"/exams/{ex['attempt_id']}/finish", headers=headers)
    return ex


def test_admin_adds_searches_and_deletes_questions(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    made = client.post("/admin/questions", headers=admin, json={"course_id": cid, **NEW}).json()
    assert made["status"] == "approved"
    found = client.get("/admin/bank", headers=admin, params={"q": "دستی"}).json()
    assert found["total"] == 1 and found["terms"] == ["14021"]
    assert client.delete(f"/admin/questions/{made['id']}", headers=admin).json() == {"deleted": True}

    ex = take_exam(client, student, cid)  # answered questions are archived, not destroyed
    qid = ex["questions"][0]["id"]
    assert client.delete(f"/admin/questions/{qid}", headers=admin).json() == {"archived": True}
    assert qid not in [q["id"] for q in client.get(f"/courses/{cid}/questions", headers=student).json()]
    bad = {**NEW, "options": ["a", "", "c", "d"], "course_id": cid}
    assert client.post("/admin/questions", headers=admin, json=bad).status_code == 422
    assert client.post("/admin/questions", headers=student, json=bad).status_code == 403


def test_teacher_sees_only_joined_students_and_that_course(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    assert client.get("/teacher/classes", headers=student).status_code == 403
    client.post("/admin/teachers", headers=admin, params={"phone": "09125555555", "name": "استاد"})
    teacher = login(client, "09125555555")
    assert client.get("/auth/me", headers=teacher).json()["is_teacher"]
    made = client.post("/teacher/classes", headers=teacher,
                       json={"title": "کلاس صبح", "course_id": cid}).json()

    # a student needs a name before joining, then joins with the code
    assert client.post("/me/classes", headers=student, json={"code": made["code"]}).status_code == 409
    client.patch("/me", headers=student, json={"nickname": "سارا"})
    assert client.get(f"/teacher/classes/{made['id']}/students", headers=teacher).json() == []
    assert client.post("/me/classes", headers=student, json={"code": made["code"].lower()}).status_code == 200
    take_exam(client, student, cid)

    rows = client.get(f"/teacher/classes/{made['id']}/students", headers=teacher).json()
    assert rows[0]["name"] == "سارا" and rows[0]["exams_finished"] == 1 and rows[0]["answers"] == 2
    assert "***" in rows[0]["phone"]
    detail = client.get(f"/teacher/classes/{made['id']}/students/{rows[0]['id']}", headers=teacher).json()
    assert len(detail["exams"]) == 1 and detail["topics"]
    overview = client.get("/me/overview", headers=student).json()
    assert overview["classes"][0]["title"] == "کلاس صبح" and overview["recent_exams"]

    # another teacher can't see it, and leaving removes the student
    client.post("/admin/teachers", headers=admin, params={"phone": "09126666666"})
    other = login(client, "09126666666")
    assert client.get(f"/teacher/classes/{made['id']}/students", headers=other).status_code == 404
    client.delete(f"/me/classes/{made['id']}", headers=student)
    assert client.get(f"/teacher/classes/{made['id']}/students", headers=teacher).json() == []


def test_students_and_teachers_never_see_where_questions_came_from(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    client.post("/admin/teachers", headers=admin, params={"phone": "09125555555"})
    teacher = login(client, "09125555555")
    ex = take_exam(client, student, cid)
    qid = ex["questions"][0]["id"]
    seen = [client.get(url, headers=student).text for url in (
        "/courses", f"/courses/{cid}/questions", f"/courses/{cid}/topic-map", f"/questions/{qid}",
        f"/coach/today?course_id={cid}", "/me/overview", "/review/queue", f"/review/progress/{cid}")]
    seen.append(client.get("/teacher/classes", headers=teacher).text)
    for word in ("file_path", "source", "paper_id", "page_id", ".png", ".pdf", "ocr_text"):
        assert not any(word in body for body in seen), word
    assert client.get("/admin/papers", headers=student).status_code == 403
    assert client.get("/admin/pages/1/image", headers=teacher).status_code == 403
