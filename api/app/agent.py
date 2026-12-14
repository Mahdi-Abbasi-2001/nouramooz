"""The study coach agent: it looks at one student's state through a few tools, then saves today's plan.

The model chooses topics, amounts and a short why. The server chooses the questions, writes every number
in the reasons, and checks the plan; if anything goes wrong the rule-based plan stays.
No tool returns sources, papers, files, question text, names or phone numbers.
"""
import json
import logging
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import coach, services
from .config import get_settings
from .db import SessionLocal
from .llm.client import get_llm
from .models import AgentOptIn, AgentRun, ExamAttempt, StudyPlan
from .tutor import _LEAKS

log = logging.getLogger("nouramooz")
_pool = ThreadPoolExecutor(max_workers=2)  # separate from parsing jobs, which can take an hour

MAX_TURNS = 6
RUNS_PER_DAY = 6  # per student, over all courses
STALE = timedelta(minutes=5)
_SOURCE_WORDS = re.compile(r"منبع|فایل|جزوه|نمونه ?سو?ؤ?ال|pdf|source|file", re.I)

SYSTEM = """You are the study coach of one Persian university student, for one course. Plan today's study.
1. Look before you decide: get_progress, get_topics and get_recent_plans.
2. Finish by calling save_plan once. If it returns an error, fix the plan and call it again.
How to choose: prefer topics that appear in many terms and where accuracy is low or unknown. Near the exam,
favour frequent topics and missed questions. If the student skipped or left something on recent days, make it
smaller or try another topic. Do not exceed minutes_left_for_practice (one question takes one minute).
Due review cards are added automatically; do not plan them.
The "why" and "note" texts are short, warm, plain Persian addressed to the student. They must contain no
digits or statistics and must never mention where questions come from. After each "why" the app adds how often
the topic appeared and the student's accuracy, so don't repeat those: say what this step will do for them."""

_EMPTY = {"type": "object", "properties": {}}


def _tool(name: str, description: str, parameters: dict = _EMPTY) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}


TOOLS = [
    _tool("get_progress", "Days to the exam, time budget, due review cards and readiness."),
    _tool("get_topics", "Each topic: how often it appears across terms and how the student does on it."),
    _tool("get_recent_plans", "What was planned in the last seven days and whether it was done."),
    _tool("save_plan", "Save today's practice plan.", {
        "type": "object", "required": ["items", "note"], "properties": {
            "note": {"type": "string", "description": "one sentence about today, in Persian"},
            "items": {"type": "array", "maxItems": 4, "items": {
                "type": "object", "required": ["kind", "count", "why"], "properties": {
                    "kind": {"type": "string", "enum": ["topic", "missed"],
                             "description": "topic: practise one topic. missed: questions answered wrongly."},
                    "topic_id": {"type": "integer"},
                    "count": {"type": "integer", "minimum": 1, "maximum": coach.MAX_PER_TOPIC},
                    "why": {"type": "string"}}}}}}),
]


def available() -> bool:
    return bool(get_settings().llm_base_url)


def enabled(db: Session, user_id: int) -> bool:
    return available() and db.get(AgentOptIn, user_id) is not None


def item_status(db: Session, item: dict) -> str:
    status = item.get("status", "pending")
    if status == "pending" and item.get("attempt_id"):
        attempt = db.get(ExamAttempt, item["attempt_id"])
        if attempt and attempt.finished_at:
            return "done"
    return status


def clean(text: object, limit: int = 160) -> str:
    """The model's own words are shown only if they can't mislead or leak; otherwise dropped."""
    s = " ".join(str(text or "").split())
    if not s or len(s) > limit or re.search(r"\d", s) or _LEAKS.search(s) or _SOURCE_WORDS.search(s):
        return ""
    return s


class Student:
    """Everything the tools can see or do, fixed to one student and one course."""

    def __init__(self, db: Session, user_id: int, course_id: int, minutes: int):
        self.db, self.user_id, self.course_id, self.minutes = db, user_id, course_id, minutes
        self.questions = [q for q in db.scalars(services.approved(course_id)) if q.correct_index is not None]
        self.latest = services.latest_answers(db, user_id, course_id, {q.id for q in self.questions})
        self.repeats = services.repeat_counts(db, course_id)
        self.by_topic = defaultdict(list)
        for q in self.questions:
            if q.topic_id:
                self.by_topic[q.topic_id].append(q)
        self.map = services.topic_map(db, course_id)
        self.rows = {r["topic_id"]: r for r in self.map["topics"] if r["topic_id"] in self.by_topic}
        now = datetime.now(timezone.utc)
        cards = services.user_cards(db, user_id, course_id).values()
        self.due = sum(services.aware(c.due) <= now for c in cards)
        self.review = min(self.due, int(minutes / coach.MINUTES_PER_CARD))
        self.left = int(minutes - self.review * coach.MINUTES_PER_CARD)

    def accuracy(self, topic_id: int) -> float | None:
        done = [self.latest[q.id][1] for q in self.by_topic[topic_id] if q.id in self.latest]
        return sum(done) / len(done) if done else None

    def missed(self) -> list:
        return [q for q in coach._ordered(self.questions, self.latest, self.repeats)
                if q.id in self.latest and not self.latest[q.id][1]]

    # ---------- tools ----------
    def get_progress(self) -> dict:
        return {"days_to_exam": coach.days_to_exam(self.db, self.user_id, self.course_id),
                "minutes_today": self.minutes, "due_review_cards": self.due,
                "minutes_left_for_practice": self.left, "missed_questions": len(self.missed()),
                "readiness_0_to_1": services.readiness(self.db, self.user_id, self.course_id)}

    def get_topics(self) -> dict:
        out = []
        for tid, row in self.rows.items():
            accuracy = self.accuracy(tid)
            out.append({"topic_id": tid, "title": row["title"], "share_of_terms": row["share_of_terms"],
                        "questions": len(self.by_topic[tid]),
                        "never_tried": sum(q.id not in self.latest for q in self.by_topic[tid]),
                        "accuracy_0_to_1": None if accuracy is None else round(accuracy, 2)})
        return {"topics": out}

    def get_recent_plans(self) -> dict:
        plans = self.db.scalars(select(StudyPlan).where(
            StudyPlan.user_id == self.user_id, StudyPlan.course_id == self.course_id,
            StudyPlan.day < coach.today()).order_by(StudyPlan.day.desc()).limit(7))
        return {"plans": [{"day": p.day, "items": [
            {"title": i["title"], "count": i["count"], "status": item_status(self.db, i)}
            for i in p.items]} for p in plans]}

    def build(self, proposed: list) -> list[dict]:
        """Turn the model's choice into plan items, or raise ValueError saying what is wrong."""
        if not isinstance(proposed, list) or len(proposed) > 4:
            raise ValueError("items must be a list of at most 4")
        used: set[int] = set()
        seen: set = set()
        items = []
        if self.review:
            items.append({"type": "review", "title": "مرور کارت‌ها", "count": self.review,
                          "reason": "وقت مرور این سؤال‌ها رسیده است."})
            used = {c.question_id for c in services.user_cards(
                self.db, self.user_id, self.course_id).values()
                if services.aware(c.due) <= datetime.now(timezone.utc)}
        total = 0
        for p in proposed:
            if not isinstance(p, dict):
                raise ValueError("each item must be an object")
            kind, count = p.get("kind"), p.get("count")
            if not isinstance(count, int) or not 1 <= count <= coach.MAX_PER_TOPIC:
                raise ValueError(f"count must be between 1 and {coach.MAX_PER_TOPIC}")
            key = p.get("topic_id") if kind == "topic" else kind
            if kind == "topic":
                if key not in self.rows:
                    raise ValueError(f"unknown topic_id {key}")
                title = self.rows[key]["title"]
                pool = coach._ordered(self.by_topic[key], self.latest, self.repeats)
                accuracy = self.accuracy(key)
                facts = (f"این مبحث در {coach.fa(self.rows[key]['terms_present'])} از "
                         f"{coach.fa(len(self.map['terms']))} ترم آمده و "
                         + ("هنوز تمرینش نکرده‌ای." if accuracy is None
                            else f"دقت تو در آن {coach.fa(round(accuracy * 100))}٪ است."))
            elif kind == "missed":
                title, pool = "سؤال‌هایی که اشتباه زده‌ای", self.missed()
                facts = f"{coach.fa(len(pool))} سؤال را آخرین بار اشتباه جواب داده‌ای."
            else:
                raise ValueError("kind must be topic or missed")
            if key in seen:
                raise ValueError("don't repeat a topic")
            seen.add(key)
            chosen = [q for q in pool if q.id not in used][:count]
            if not chosen:
                raise ValueError(f"no questions available for {title}")
            used.update(q.id for q in chosen)
            total += len(chosen)
            items.append({"type": "practice", "title": title, "count": len(chosen),
                          "reason": " ".join(filter(None, [clean(p.get("why")), facts])),
                          "question_ids": [q.id for q in chosen]})
        if total > self.left:
            raise ValueError(f"{total} questions planned but only {self.left} minutes are left")
        if not items or (self.left >= 1 and total == 0):
            raise ValueError("plan at least one practice item")
        return items


def think(student: Student, trace: list) -> tuple[list[dict], str]:
    """The loop: the model calls tools until it saves a valid plan."""
    llm = get_llm()
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": "Plan today's study."}]
    for _turn in range(MAX_TURNS):
        reply = llm.chat_tools(messages, TOOLS)
        messages.append(reply)
        calls = reply.get("tool_calls") or []
        if not calls:
            messages.append({"role": "user", "content": "Call save_plan to finish."})
            continue
        for call in calls:
            name = call["function"]["name"]
            entry = {"tool": name}
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
                if name == "save_plan":
                    entry["arguments"] = args
                    items = student.build(args.get("items"))
                    trace.append(entry)
                    return items, clean(args.get("note"), 200)
                if name not in ("get_progress", "get_topics", "get_recent_plans"):
                    raise ValueError("unknown tool")
                result = getattr(student, name)()
            except (ValueError, TypeError, AttributeError) as e:
                result = {"error": str(e)}
                entry["error"] = str(e)
            trace.append(entry)
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps(result, ensure_ascii=False)})
    raise ValueError("no valid plan within the step limit")


def run(run_id: int, minutes: int) -> None:
    db = SessionLocal()
    try:
        record = db.get(AgentRun, run_id)
        trace: list = []
        try:
            student = Student(db, record.user_id, record.course_id, minutes)
            items, note = think(student, trace)
            plan = db.scalar(select(StudyPlan).where(
                StudyPlan.user_id == record.user_id, StudyPlan.course_id == record.course_id,
                StudyPlan.day == record.day))
            if plan:
                db.refresh(plan)
            # never pull a plan out from under a student who has already acted on it
            if not plan or any(i.get("attempt_id") or i.get("status", "pending") != "pending"
                               for i in plan.items):
                record.status = "unused"
            else:
                plan.items, plan.source = items, "agent"
                record.status, record.note = "ok", note
        except Exception as e:  # any failure leaves the rule-based plan in place
            log.warning("coach agent failed: %s", e)
            db.rollback()
            record = db.get(AgentRun, run_id)
            record.status, record.note = "failed", ""
            trace.append({"error": str(e)[:300]})
        record.trace = trace
        db.commit()
    finally:
        db.close()


def _runs(db: Session, user_id: int, course_id: int) -> list[AgentRun]:
    return db.scalars(select(AgentRun).where(
        AgentRun.user_id == user_id, AgentRun.course_id == course_id, AgentRun.day == coach.today())
        .order_by(AgentRun.id)).all()


def maybe_start(db: Session, plan: StudyPlan, minutes: int) -> None:
    """One attempt for each fresh rule-based plan, within the daily limit."""
    if plan.source == "agent" or not enabled(db, plan.user_id):
        return
    made = services.aware(plan.created_at)
    if any(services.aware(r.created_at) >= made for r in _runs(db, plan.user_id, plan.course_id)):
        return
    today = db.scalar(select(func.count(AgentRun.id)).where(
        AgentRun.user_id == plan.user_id, AgentRun.day == coach.today()))
    if today >= RUNS_PER_DAY or not any(i["type"] == "practice" for i in plan.items):
        return
    record = AgentRun(user_id=plan.user_id, course_id=plan.course_id, day=coach.today())
    db.add(record)
    db.commit()
    if get_settings().jobs_sync:
        run(record.id, minutes)
        db.expire_all()
    else:
        _pool.submit(run, record.id, minutes)


def state(db: Session, user_id: int, course_id: int) -> tuple[bool, str]:
    """(still thinking?, today's note)"""
    runs = _runs(db, user_id, course_id)
    if not runs:
        return False, ""
    last = runs[-1]
    thinking = (last.status == "running"
                and datetime.now(timezone.utc) - services.aware(last.created_at) < STALE)
    return thinking, last.note
