import hashlib

from conftest import FakeLLM, png_bytes

QUESTION = {"number": 1, "text": "کدام گزینه زمان حال کامل است؟",
            "options": ["She goes", "She went", "She has gone", "She is going"], "correct_index": 2}
OTHER = {"number": 2, "text": "پایتخت ایران کدام شهر است؟",
         "options": ["تهران", "شیراز", "تبریز", "اصفهان"], "correct_index": 0}


def paper(term, extra):
    return {"course_code": "1213004", "course_title": "زبان عمومی", "term": term,
            "questions": [QUESTION, extra]}


def setup_course(client, admin):
    cid = client.post("/admin/courses", headers=admin, json={
        "code": "1213004", "title": "زبان عمومی", "exam_question_count": 2, "exam_minutes": 10}).json()["id"]
    client.post(f"/admin/courses/{cid}/topics", headers=admin, json={"title": "گرامر", "chapter": "1"})
    return cid


def upload(client, admin, color, term_key, term):
    png = png_bytes(color)
    if term_key == "A":
        FakeLLM.term_a_images.add(hashlib.md5(png).hexdigest())
    r = client.post("/admin/papers", headers=admin, data={"term": term},
                    files={"file": ("p.png", png, "image/png")})
    assert r.status_code == 200, r.text
    return r.json()["paper_id"]


def test_full_flow(client, admin, student, fresh_db):
    FakeLLM.papers = {"A": paper("14021", OTHER), "B": paper("14031", {**OTHER, "number": 3})}
    FakeLLM.term_a_images.clear()
    cid = setup_course(client, admin)

    # ingestion creates pending questions, the repeated one is grouped across terms
    upload(client, admin, 10, "A", "14021")
    upload(client, admin, 200, "B", "14031")
    papers = client.get("/admin/papers", headers=admin).json()
    assert {p["status"] for p in papers} == {"parsed"}
    pending = client.get("/admin/questions", headers=admin).json()
    assert len(pending) == 4
    assert len({q["repeat_group_id"] for q in pending if q["repeat_group_id"]}) >= 1

    # students can't see unapproved questions
    assert client.get(f"/courses/{cid}/questions", headers=student).json() == []

    for q in pending:
        r = client.patch(f"/admin/questions/{q['id']}", headers=admin, json={"status": "approved"})
        assert r.status_code == 200

    # topic map shows repetition
    tm = client.get(f"/courses/{cid}/topic-map", headers=student).json()
    assert tm["total_questions"] == 4 and tm["repetition_rate"] == 1.0

    # student list never leaks the answer
    qs = client.get(f"/courses/{cid}/questions", headers=student).json()
    assert qs and all("correct_index" not in q for q in qs)
    assert max(q["repeat_count"] for q in qs) == 2

    # mock exam: one question per repeat group, so only 2 unique questions
    ex = client.post("/exams", headers=student, json={"course_id": cid, "kind": "mock"}).json()
    assert len(ex["questions"]) == 2
    for q in ex["questions"]:
        r = client.post(f"/exams/{ex['attempt_id']}/answer", headers=student,
                        json={"question_id": q["id"], "chosen_index": 3})
        assert r.json() == {"saved": True}  # no feedback in a mock
    res = client.post(f"/exams/{ex['attempt_id']}/finish", headers=student).json()
    assert res["score"] == 0 and res["total"] == 2
    assert all(i["correct_index"] is not None for i in res["items"])

    # wrong answers became review cards
    from datetime import datetime, timedelta, timezone

    from app.db import SessionLocal
    from app.models import ReviewCard
    db = SessionLocal()
    cards = db.query(ReviewCard).all()
    assert len(cards) == 2
    for c in cards:
        c.due = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()

    queue = client.get("/review/queue", headers=student).json()
    assert queue["due_count"] == 2
    card = queue["cards"][0]
    qd = client.get(f"/questions/{card['question_id']}", headers=student).json()
    r = client.post(f"/review/{card['card_id']}/answer", headers=student,
                    json={"chosen_index": qd["correct_index"]}).json()
    assert r["is_correct"] is True

    # enroll with exam date and read progress
    client.post(f"/courses/{cid}/enroll", headers=student, json={"exam_date": "2027-02-01T00:00:00Z"})
    prog = client.get(f"/review/progress/{cid}", headers=student).json()
    assert prog["days_left"] is not None and prog["readiness_today"] is not None

    # admin stats work as Harekat evidence
    st = client.get("/admin/stats", headers=admin).json()
    assert st["users"] == 2 and st["mock_exams_finished"] == 1


def test_students_cannot_use_admin_endpoints(client, student):
    assert client.get("/admin/papers", headers=student).status_code == 403
    assert client.get("/courses").status_code == 401


def test_practice_mode_gives_instant_feedback_and_explanation(client, admin, student, fresh_db):
    FakeLLM.papers = {"A": paper("14021", OTHER)}
    FakeLLM.term_a_images.clear()
    cid = setup_course(client, admin)
    upload(client, admin, 10, "A", "14021")
    for q in client.get("/admin/questions", headers=admin).json():
        client.patch(f"/admin/questions/{q['id']}", headers=admin, json={"status": "approved"})
    client.post(f"/admin/courses/{cid}/book", headers=admin, json=["متن صفحه اول", "متن صفحه دوم"] + [""] * 10 + ["متن صفحه سیزدهم"])
    assert client.post(f"/admin/courses/{cid}/explanations", headers=admin).json() == {"queued": True}
    from app.db import SessionLocal
    from app.models import Explanation
    db = SessionLocal()
    exps = db.query(Explanation).all()
    assert exps, "explanations should be drafted"
    for e in exps:
        client.patch(f"/admin/explanations/{e.question_id}", headers=admin, params={"status": "approved"})
    db.close()

    ex = client.post("/exams", headers=student, json={"course_id": cid, "kind": "practice"}).json()
    q = ex["questions"][0]
    fb = client.post(f"/exams/{ex['attempt_id']}/answer", headers=student,
                     json={"question_id": q["id"], "chosen_index": 0}).json()
    assert "is_correct" in fb and fb["explanation"]


def test_bad_uploads_and_otp(client, admin):
    r = client.post("/admin/papers", headers=admin, files={"file": ("x.txt", b"hi", "text/plain")})
    assert r.status_code == 422
    assert client.post("/auth/verify", json={"phone": "09123334444", "code": "00000"}).status_code == 401
    assert client.post("/auth/request-otp", json={"phone": "123"}).status_code == 422


def test_only_admins_upload_and_others_send_a_ticket(client, admin, student):
    files = {"file": ("p.png", png_bytes(50), "image/png")}
    assert client.post("/admin/papers", headers=student, files=files).status_code == 403
    assert client.post("/papers/submit", headers=student, files=files).status_code == 404

    made = client.post("/tickets", headers=student, json={"course_name": "ریاضی عمومی", "message": "ترم ۱۴۰۴"})
    assert made.status_code == 200 and made.json()["status"] == "open"
    waiting = client.get("/admin/tickets", headers=admin).json()
    assert waiting[0]["course_name"] == "ریاضی عمومی" and waiting[0]["role"] == "student"
    assert client.get("/admin/tickets", headers=student).status_code == 403
    client.patch(f"/admin/tickets/{waiting[0]['id']}", headers=admin,
                 json={"status": "done", "reply": "اضافه شد"})
    mine = client.get("/tickets/mine", headers=student).json()
    assert mine[0]["status"] == "done" and mine[0]["reply"] == "اضافه شد"


def test_bot_linking_and_digest(client, student):
    # bot linking via code + shared secret
    code = client.post("/auth/bale-link-code", headers=student).json()["code"]
    bad = client.post("/auth/bot/link", params={"chat_id": "42", "code": code})
    assert bad.status_code == 403
    ok = client.post("/auth/bot/link", params={"chat_id": "42", "code": code},
                     headers={"X-Bot-Secret": "dev-bot-secret"})
    assert ok.status_code == 200
    tok = client.post("/auth/bot/token", params={"chat_id": "42"},
                      headers={"X-Bot-Secret": "dev-bot-secret"}).json()["token"]
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()["bale_linked"]
    digest = client.get("/bot/digest", headers={"X-Bot-Secret": "dev-bot-secret"}).json()
    assert digest == [{"chat_id": "42", "due_cards": 0, "days_to_exam": None}]


def test_editing_question_text_then_finalize_does_not_crash(client, admin, fresh_db):
    FakeLLM.papers = {"A": paper("14021", OTHER), "B": paper("14031", OTHER)}
    FakeLLM.term_a_images.clear()
    cid = setup_course(client, admin)
    upload(client, admin, 10, "A", "14021")
    upload(client, admin, 200, "B", "14031")
    q = client.get("/admin/questions", headers=admin).json()[0]
    r = client.patch(f"/admin/questions/{q['id']}", headers=admin,
                     json={"text": q["text"] + " (اصلاح‌شده)"})
    assert r.status_code == 200 and r.json()["repeat_group_id"] is None
    r = client.post(f"/admin/courses/{cid}/finalize", headers=admin)
    assert r.status_code == 200, r.text


def test_design_data_per_term_counts_drafts_and_report_text(client, admin, student, fresh_db):
    FakeLLM.papers = {"A": paper("14021", OTHER)}
    FakeLLM.term_a_images.clear()
    cid = setup_course(client, admin)
    upload(client, admin, 10, "A", "14021")
    for q in client.get("/admin/questions", headers=admin).json():
        client.patch(f"/admin/questions/{q['id']}", headers=admin, json={"status": "approved"})
    tm = client.get(f"/courses/{cid}/topic-map", headers=student).json()
    assert tm["topics"][0]["per_term"] == {"14021": 2}

    client.post(f"/admin/courses/{cid}/explanations", headers=admin)
    drafts = client.get("/admin/explanations", headers=admin).json()
    assert len(drafts) == 2 and drafts[0]["question_text"] and drafts[0]["status"] == "draft"
    assert client.get("/admin/explanations", headers=student).status_code == 403

    client.post(f"/questions/{drafts[0]['question_id']}/report", headers=student, json={"reason": "غلط"})
    assert client.get("/admin/reports", headers=admin).json()[0]["question_text"] == drafts[0]["question_text"]


def test_readiness_is_low_after_wrong_answers_and_rises_when_corrected(client, admin, student, fresh_db):
    FakeLLM.papers = {"A": paper("14021", OTHER)}
    FakeLLM.term_a_images.clear()
    cid = setup_course(client, admin)
    upload(client, admin, 10, "A", "14021")
    for q in client.get("/admin/questions", headers=admin).json():
        client.patch(f"/admin/questions/{q['id']}", headers=admin, json={"status": "approved"})
    assert client.get(f"/review/progress/{cid}", headers=student).json()["readiness_today"] is None

    def take(choose):
        ex = client.post("/exams", headers=student, json={"course_id": cid, "kind": "mock"}).json()
        for q in ex["questions"]:
            right = client.get(f"/questions/{q['id']}", headers=student).json()["correct_index"]
            client.post(f"/exams/{ex['attempt_id']}/answer", headers=student,
                        json={"question_id": q["id"], "chosen_index": choose(right)})
        client.post(f"/exams/{ex['attempt_id']}/finish", headers=student)
        return client.get(f"/review/progress/{cid}", headers=student).json()["readiness_today"]

    assert take(lambda right: (right + 1) % 4) == 0
    assert take(lambda right: right) > 0.5
