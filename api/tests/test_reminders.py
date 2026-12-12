from datetime import datetime, timedelta, timezone

from conftest import login
from test_assignments import later, make_class
from test_roles import approved_course

from app import reminders
from app.coach import TEHRAN
from app.db import SessionLocal

BOT = {"X-Bot-Secret": "dev-bot-secret"}


def link(client, headers, chat_id):
    code = client.post("/auth/bale-link-code", headers=headers).json()["code"]
    client.post("/auth/bot/link", headers=BOT, params={"chat_id": chat_id, "code": code})


def at(hour):
    """Today at this Tehran hour, or tomorrow if that is already past."""
    t = datetime.now(TEHRAN).replace(hour=hour, minute=0)
    return (t if t > datetime.now(TEHRAN) else t + timedelta(days=1)).astimezone(timezone.utc)


def pending(hour):
    db = SessionLocal()
    try:
        return reminders.pending(db, at(hour))
    finally:
        db.close()


def test_class_news_is_sent_once_and_never_at_night(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    teacher, room = make_class(client, admin, student, cid)
    link(client, student, "c1")
    client.post(f"/teacher/classes/{room}/announcements", headers=teacher, json={"text": "جلسه فردا"})
    client.post(f"/teacher/classes/{room}/assignments", headers=teacher,
                json={"title": "تمرین", "count": 1, "minutes": 5, "due_at": later(2.5)})
    assert pending(23) == [] and pending(3) == []
    keys = sorted(n["key"].split(":")[0] for n in pending(12))
    assert keys == ["announce", "assign-new"]
    items = [{"chat_id": n["chat_id"], "key": n["key"]} for n in pending(12)]
    assert client.post("/bot/outbox/sent", headers=BOT, json=items + items).status_code == 200
    assert pending(12) == []
    assert client.get("/bot/outbox").status_code == 403


def test_replies_settings_and_one_chat_per_account(client, admin, student, fresh_db):
    from app.models import Topic

    cid = approved_course(client, admin)
    db = SessionLocal()
    topic = Topic(course_id=cid, title="مبحث")
    db.add(topic)
    db.commit()
    tid = topic.id
    db.close()
    link(client, student, "c1")
    client.patch("/me", headers=student, json={"nickname": "سارا"})
    other = login(client, "09127777777")
    client.patch("/me", headers=other, json={"nickname": "علی"})
    q = client.post(f"/topics/{tid}/posts", headers=student, json={"text": "سؤال دارم"}).json()["id"]
    client.post(f"/topics/{tid}/posts", headers=student, json={"text": "خودم", "parent_id": q})
    client.post(f"/topics/{tid}/posts", headers=other, json={"text": "جواب", "parent_id": q})
    assert [n["key"].split(":")[0] for n in pending(12)] == ["reply"]

    body = {"daily": False, "hour": 9, "classes": True, "replies": False}
    assert client.put("/me/reminders", headers=student, json=body).status_code == 200
    assert pending(12) == []
    assert client.put("/me/reminders", headers=student, json={**body, "hour": 23}).status_code == 422
    client.post("/bot/reminders", headers=BOT, params={"chat_id": "c1", "on": True})
    assert client.get("/me/reminders", headers=student).json()["replies"] is True

    link(client, other, "c1")  # the same chat moves to the other account instead of failing
    assert client.get("/me/reminders", headers=student).json()["linked"] is False
    assert client.get("/me/reminders", headers=other).json()["linked"] is True


def test_daily_reminder_only_after_the_chosen_hour(client, admin, student, fresh_db):
    cid = approved_course(client, admin)
    link(client, student, "c1")
    soon = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    client.post(f"/courses/{cid}/enroll", headers=student, json={"exam_date": soon})
    assert pending(10) == []
    assert pending(19)[0]["key"].startswith("daily:")


def test_group_messages_come_as_one_daily_summary(client, admin, fresh_db):
    cid = approved_course(client, admin)
    a, b = login(client, "09128000000"), login(client, "09128000001")
    client.patch("/me", headers=a, json={"nickname": "آرش"})
    client.patch("/me", headers=b, json={"nickname": "بهار"})
    gid = client.post("/groups", headers=a, json={"course_id": cid, "name": "گروه ما"}).json()["id"]
    client.post(f"/groups/{gid}/join", headers=b)
    link(client, a, "c1")
    client.post(f"/groups/{gid}/messages", headers=a, json={"text": "پیام خودم"})
    assert pending(19) == []  # your own messages aren't news
    for text in ("متن محرمانه", "دومی"):
        client.post(f"/groups/{gid}/messages", headers=b, json={"text": text})
    assert pending(9) == []  # before the chosen hour
    [note] = pending(19)
    assert note["key"].startswith("groups:") and "گروه ما: ۲ پیام" in note["text"]
    assert "محرمانه" not in note["text"]
    client.post("/bot/outbox/sent", headers=BOT, json=[{"chat_id": "c1", "key": note["key"]}])
    assert pending(20) == []

    client.post("/bot/reminders", headers=BOT, params={"chat_id": "c1", "on": False})
    assert client.get("/me/reminders", headers=a).json()["groups"] is False
    body = {"daily": True, "hour": 18, "classes": True, "replies": True}
    assert client.put("/me/reminders", headers=a, json=body).json()["groups"] is False
    assert client.put("/me/reminders", headers=a, json={**body, "groups": True}).json()["groups"] is True
