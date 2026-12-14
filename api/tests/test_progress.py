from datetime import date, datetime, timedelta, timezone

from conftest import login
from test_assignments import make_class
from test_coach import make_course
from test_reminders import link, pending

from app import progress, reminders
from app.coach import TEHRAN
from app.db import SessionLocal
from app.models import Event


def answer_exam(client, headers, cid, kind="quick", choice=1, count=None):
    exam = client.post("/exams", headers=headers, json={"course_id": cid, "kind": kind, "count": count}).json()
    for q in exam["questions"]:
        client.post(f"/exams/{exam['attempt_id']}/answer", headers=headers,
                    json={"question_id": q["id"], "chosen_index": choice})
    client.post(f"/exams/{exam['attempt_id']}/finish", headers=headers)
    return exam


def test_streak_counts_consecutive_days(client, student, fresh_db):
    db = SessionLocal()
    today = date(2026, 5, 10)
    for back in (1, 2, 3, 6, 7, 8, 9):
        at = datetime(2026, 5, 10, 8, tzinfo=timezone.utc) - timedelta(days=back)
        db.add(Event(user_id=1, name="review_answer", data={}, created_at=at))
    db.commit()
    assert progress.streak(db, 1, today) == {"current": 3, "best": 4, "today": False}
    assert progress.streak(db, 1, today + timedelta(days=2))["current"] == 0
    db.close()


def test_leaderboard_is_opt_in_and_counts_each_question_once(client, admin, student, fresh_db):
    cid = make_course(client, admin)
    assert client.put("/me/leaderboard", headers=student, json={"on": True}).status_code == 409
    client.patch("/me", headers=student, json={"nickname": "سارا"})
    for _ in range(2):
        answer_exam(client, student, cid, kind="mock")
    url = f"/courses/{cid}/leaderboard"
    assert client.get(url, headers=student).json() == {"joined": False, "top": [], "mine": None}
    client.put("/me/leaderboard", headers=student, json={"on": True})
    board = client.get(url, headers=student).json()
    assert board["mine"]["rank"] == 1 and board["mine"]["solved"] <= 9 and "0912" not in str(board)


def test_exam_night_puts_missed_questions_first(client, admin, student, fresh_db):
    cid = make_course(client, admin)
    wrong = answer_exam(client, student, cid, choice=0)
    night = client.get(f"/courses/{cid}/exam-night", headers=student).json()
    assert night["questions"] == 9 and night["topics"][0]["points"] == []
    exam = client.post(f"/courses/{cid}/exam-night/start", headers=student).json()
    missed = {q["id"] for q in wrong["questions"]}
    assert {q["id"] for q in exam["questions"][: len(missed)]} == missed


def test_difficulty_needs_several_students_and_steers_practice(client, admin, fresh_db):
    cid = make_course(client, admin)
    for i in range(progress.MIN_ANSWERS):
        answer_exam(client, login(client, f"0912444000{i}"), cid, kind="practice", choice=0, count=20)
    db = SessionLocal()
    measured = progress.difficulty(db, cid)
    assert measured and set(measured.values()) == {1.0}
    assert progress.target_difficulty(db, 999, cid) is None
    db.close()


def friday(hour):
    now = datetime.now(TEHRAN)
    day = now + timedelta(days=(4 - now.weekday()) % 7 or 7)
    return day.replace(hour=hour).astimezone(timezone.utc)


def test_bale_gets_todays_plan_and_teachers_a_friday_summary(client, admin, student, fresh_db):
    cid = make_course(client, admin)
    teacher, _room = make_class(client, admin, student, cid)
    link(client, student, "s")
    link(client, teacher, "t")
    daily = next(n for n in pending(19) if n["chat_id"] == "s" and n["key"].startswith("daily:"))
    assert "برنامه امروز" in daily["text"]
    answer_exam(client, student, cid)
    db = SessionLocal()
    week = [n for n in reminders.pending(db, friday(19)) if n["key"].startswith("week:")]
    assert [n["chat_id"] for n in week] == ["t"] and "۱ از ۱" in week[0]["text"]
    assert not [n for n in reminders.pending(db, friday(9)) if n["key"].startswith("week:")]
    db.close()


def test_a_topic_answered_well_is_not_called_weak(client, admin, student, fresh_db):
    cid = make_course(client, admin)
    answer_exam(client, student, cid, choice=1)
    p = client.get(f"/review/progress/{cid}", headers=student).json()
    assert p["topics"]
    assert p["weak_topics"] == [t for t in p["topics"] if t["accuracy"] < 0.7]
    assert all(t["accuracy"] < 0.7 for t in p["weak_topics"])
