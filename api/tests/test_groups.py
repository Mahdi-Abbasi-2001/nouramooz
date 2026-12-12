from conftest import login
from test_roles import approved_course

from app.db import SessionLocal
from app.models import Topic


def named(client, phone, name):
    h = login(client, phone)
    client.patch("/me", headers=h, json={"nickname": name})
    return h


def setup(client, admin):
    cid = approved_course(client, admin)
    db = SessionLocal()
    topic = Topic(course_id=cid, title="مبحث")
    db.add(topic)
    db.commit()
    tid = topic.id
    db.close()
    return cid, tid


def test_groups_are_private_to_members_and_show_no_phones(client, admin, fresh_db):
    cid, _ = setup(client, admin)
    a, b, c = (named(client, f"0912800000{i}", n) for i, n in enumerate(["آرش", "بهار", "جواد"]))
    gid = client.post("/groups", headers=a, json={"course_id": cid, "name": "گروه ما", "private": True}).json()["id"]
    assert client.get(f"/groups/{gid}", headers=b).status_code == 404
    assert client.post(f"/groups/{gid}/join", headers=b).status_code == 404  # private: code only
    assert client.get("/groups", headers=b).json()["open"] == []
    code = client.get(f"/groups/{gid}", headers=a).json()["code"]
    assert client.post("/groups/join", headers=b, json={"code": code.lower()}).status_code == 200
    client.post(f"/groups/{gid}/messages", headers=b, json={"text": "سلام"})
    view = client.get(f"/groups/{gid}", headers=a).json()
    assert view["messages"][0]["text"] == "سلام" and len(view["members"]) == 2
    assert "0912" not in str(view)
    assert client.post(f"/groups/{gid}/messages", headers=c, json={"text": "x"}).status_code == 404

    ids = {m["name"]: m["id"] for m in view["members"]}
    assert client.delete(f"/groups/{gid}/members/{ids['آرش']}", headers=b).status_code == 403
    client.delete(f"/groups/{gid}/members/{ids['بهار']}", headers=a)  # removed by the owner
    assert client.get(f"/groups/{gid}", headers=b).status_code == 404
    assert client.post("/groups/join", headers=b, json={"code": code}).status_code == 404
    client.delete(f"/groups/{gid}/members/{ids['آرش']}", headers=a)  # last one out removes the group
    assert client.get("/groups", headers=a).json()["mine"] == []


def test_ownership_passes_on(client, admin, fresh_db):
    cid, _ = setup(client, admin)
    a, b = named(client, "09128000000", "آرش"), named(client, "09128000001", "بهار")
    gid = client.post("/groups", headers=a, json={"course_id": cid, "name": "گروه باز"}).json()["id"]
    client.post(f"/groups/{gid}/join", headers=b)
    me = next(m for m in client.get(f"/groups/{gid}", headers=a).json()["members"] if m["me"])
    client.delete(f"/groups/{gid}/members/{me['id']}", headers=a)
    assert client.get(f"/groups/{gid}", headers=b).json()["owner"] is True


def test_notes_visibility_votes_and_moderation(client, admin, student, fresh_db):
    cid, tid = setup(client, admin)
    a, b = named(client, "09128000000", "آرش"), named(client, "09128000001", "بهار")
    gid = client.post("/groups", headers=a, json={"course_id": cid, "name": "گروه ما"}).json()["id"]
    url = f"/topics/{tid}/notes"
    body = {"title": "نکته من", "body": "توضیحی که خودم نوشته‌ام"}
    assert client.post(url, headers=student, json=body).status_code == 409  # no name yet
    public = client.post(url, headers=a, json=body).json()["id"]
    private = client.post(url, headers=a, json={**body, "title": "فقط گروه", "group_id": gid}).json()["id"]
    assert client.post(url, headers=b, json={**body, "group_id": gid}).status_code == 404
    assert [n["id"] for n in client.get(url, headers=b).json()] == [public]
    assert client.get(f"/groups/{gid}", headers=a).json()["notes"][0]["id"] == private
    assert client.post(f"/notes/{private}/vote", headers=b).status_code == 404
    assert client.post(f"/reports/note/{private}", headers=b).status_code == 404
    assert client.post(f"/notes/{public}/vote", headers=a).status_code == 409
    assert client.post(f"/notes/{public}/vote", headers=b).json()["voted"] is True
    assert client.get(url, headers=b).json()[0]["votes"] == 1

    for i in range(3):
        client.post(f"/reports/note/{public}", headers=login(client, f"0912900000{i}"))
    assert client.get(url, headers=b).json() == []
    assert client.get("/admin/stats", headers=admin).json()["todo"]["posts"] == 1
    assert client.get("/admin/content", headers=b).status_code == 403
    client.patch(f"/admin/content/note/{public}?hidden=false", headers=admin)
    assert len(client.get(url, headers=b).json()) == 1
    assert client.delete(f"/notes/{public}", headers=b).status_code == 404
    assert client.delete(f"/notes/{public}", headers=a).status_code == 200
