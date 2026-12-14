import json

import pytest
from test_coach import make_course, plan

from app import agent
from app.llm import client as llm_client


def call(name, **args):
    return {"role": "assistant", "tool_calls": [
        {"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


class Scripted:
    """Plays back tool calls and remembers everything the model was shown."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def chat_tools(self, messages, tools):
        self.seen = [dict(m) for m in messages]
        reply = self.replies.pop(0)
        return reply(self) if callable(reply) else reply


def topic_ids(model):
    result = next(m for m in model.seen if m.get("tool_call_id") == "get_topics")
    return {t["title"]: t["topic_id"] for t in json.loads(result["content"])["topics"]}


def save(title, count, why="این را امروز مرور کن.", note="امروز سبک و مفید بخوان."):
    return lambda m: call("save_plan", note=note, items=[
        {"kind": "topic", "topic_id": topic_ids(m)[title], "count": count, "why": why}])


@pytest.fixture
def course(client, admin, fresh_db):
    return make_course(client, admin)


def opt_in(client, headers):
    assert client.put("/coach/settings", headers=headers, json={"agent": True}).json()["agent"] is True


def use(*replies):
    model = Scripted(*replies)
    llm_client.set_llm(model)
    return model


LOOK = (call("get_progress"), call("get_topics"), call("get_recent_plans"))


def test_off_by_default_and_the_model_is_not_called(client, admin, student, course):
    use()  # any call would fail
    p = plan(client, student, course)
    assert p["made_by"] == "rules" and p["agent"] == {"available": True, "on": False}


def test_agent_plan_replaces_the_rules_once(client, admin, student, course):
    opt_in(client, student)
    model = use(*LOOK, save("واژگان", 1))
    p = plan(client, student, course)
    assert p["made_by"] == "agent" and [i["title"] for i in p["items"]] == ["واژگان"]
    assert p["note"] == "امروز سبک و مفید بخوان."
    assert p["items"][0]["reason"].startswith("این را امروز مرور کن. این مبحث در ۱ از ۲ ترم")
    shown = json.dumps(model.seen, ensure_ascii=False)
    assert "0912" not in shown and "walrus" not in shown and "14021" not in shown  # no phone, text, term
    assert plan(client, student, course)["items"] == p["items"]  # no second run
    started = client.post(f"/coach/today/{course}/0/start", headers=student).json()
    assert len(started["questions"]) == 1
    runs = client.get("/admin/coach-runs", headers=admin).json()["runs"]
    assert len(runs) == 1 and runs[0]["status"] == "ok"
    assert [t["tool"] for t in runs[0]["trace"]][-1] == "save_plan"
    assert client.get("/admin/coach-runs", headers=student).status_code == 403


def test_invalid_plans_are_sent_back_and_unsafe_words_dropped(client, admin, student, course):
    opt_in(client, student)
    over = call("save_plan", note="", items=[{"kind": "topic", "topic_id": 999, "count": 1, "why": ""}])
    use(*LOOK, over, save("گرامر", 2, why="دقت تو ۹۰٪ است", note="از فایل جزوه"))
    p = plan(client, student, course)
    assert p["made_by"] == "agent" and p["note"] == ""
    assert p["items"][0]["reason"].startswith("این مبحث")  # the invented number is gone
    trace = client.get("/admin/coach-runs", headers=admin).json()["runs"][0]["trace"]
    assert "unknown topic_id" in next(t["error"] for t in trace if "error" in t)


@pytest.mark.parametrize("replies", [
    (),  # the provider raises
    ({"role": "assistant", "content": "no tools"},) * agent.MAX_TURNS,
])
def test_failure_keeps_the_rule_plan_without_retrying(client, admin, student, course, replies):
    opt_in(client, student)
    use(*replies)
    p = plan(client, student, course)
    assert p["made_by"] == "rules" and p["items"] and p["thinking"] is False
    assert plan(client, student, course)["items"] == p["items"]
    runs = client.get("/admin/coach-runs", headers=admin).json()["runs"]
    assert [r["status"] for r in runs] == ["failed"]


def test_a_started_plan_is_left_alone_and_runs_are_capped(client, admin, student, course, monkeypatch):
    plan(client, student, course)
    client.post(f"/coach/today/{course}/0/start", headers=student)
    opt_in(client, student)
    use(*LOOK, save("واژگان", 1))
    assert plan(client, student, course)["made_by"] == "rules"
    monkeypatch.setattr(agent, "RUNS_PER_DAY", 1)
    client.put("/coach/settings", headers=student, json={"minutes": 20})  # a fresh plan
    use()
    assert plan(client, student, course)["made_by"] == "rules"
    assert len(client.get("/admin/coach-runs", headers=admin).json()["runs"]) == 1
