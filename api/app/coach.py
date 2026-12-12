"""Rule-based daily study plan (step 1 of docs/study-coach-plan.md). No model involved.

Due review cards come first; the rest of the student's time goes to the topics with the highest
priority = (share of exam terms the topic appeared in) x (1 - the student's accuracy on it).
In the last days before the exam, frequency alone ranks topics and missed questions are added.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import services
from .models import Enrollment, Question

TEHRAN = timezone(timedelta(hours=3, minutes=30))
DEFAULT_MINUTES = 15
CRAM_DAYS = 3
MINUTES_PER_CARD = 0.5
MINUTES_PER_QUESTION = 1.0
MAX_PER_TOPIC = 10
_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa(value) -> str:
    return str(value).translate(_FA)


def today() -> str:
    return datetime.now(TEHRAN).date().isoformat()


def days_to_exam(db: Session, user_id: int, course_id: int) -> int | None:
    e = db.scalar(select(Enrollment).where(Enrollment.user_id == user_id,
                                           Enrollment.course_id == course_id))
    if not e or not e.exam_date:
        return None
    days = (services.aware(e.exam_date).astimezone(TEHRAN).date() - datetime.now(TEHRAN).date()).days
    return days if days >= 0 else None  # a past exam date no longer drives the plan


def _ordered(questions: list[Question], latest: dict, repeats: dict) -> list[Question]:
    """Missed first, then never tried, then already right; repeated questions first within each."""
    def rank(q: Question):
        state = 1 if q.id not in latest else (0 if not latest[q.id][1] else 2)
        return state, -repeats.get(q.repeat_group_id, 1), q.id

    seen: set[int] = set()
    out = []
    for q in sorted(questions, key=rank):
        if q.repeat_group_id is not None:
            if q.repeat_group_id in seen:
                continue
            seen.add(q.repeat_group_id)
        out.append(q)
    return out


def build_items(db: Session, user_id: int, course_id: int, minutes: int) -> list[dict]:
    qs = [q for q in db.scalars(services.approved(course_id)).all() if q.correct_index is not None]
    if not qs:
        return []
    latest = services.latest_answers(db, user_id, course_id, {q.id for q in qs})
    cards = services.user_cards(db, user_id, course_id)
    repeats = services.repeat_counts(db, course_id)
    days = days_to_exam(db, user_id, course_id)
    cram = days is not None and days <= CRAM_DAYS
    now = datetime.now(timezone.utc)

    items: list[dict] = []
    remaining = float(minutes)
    used: set[int] = set()

    due = [c for c in cards.values() if services.aware(c.due) <= now]
    if due:
        n = min(len(due), max(1, int(minutes / MINUTES_PER_CARD)))
        remaining -= n * MINUTES_PER_CARD
        used |= {c.question_id for c in due}
        items.append({"type": "review", "title": "مرور کارت‌ها", "count": n,
                      "reason": "وقت مرور این سؤال‌ها رسیده است."})

    def add_practice(title: str, reason: str, pool: list[Question]) -> None:
        nonlocal remaining
        n = min(len(pool), int(remaining / MINUTES_PER_QUESTION), MAX_PER_TOPIC)
        if n < 1:
            return
        chosen = pool[:n]
        remaining -= n * MINUTES_PER_QUESTION
        used.update(q.id for q in chosen)
        items.append({"type": "practice", "title": title, "count": n, "reason": reason,
                      "question_ids": [q.id for q in chosen]})

    if cram:
        missed = [q for q in _ordered(qs, latest, repeats)
                  if q.id not in used and q.id in latest and not latest[q.id][1]]
        add_practice("سؤال‌هایی که اشتباه زده‌ای", f"فقط {fa(days)} روز تا امتحان مانده است.", missed)

    tm = services.topic_map(db, course_id)
    by_topic: dict[int, list[Question]] = defaultdict(list)
    for q in qs:
        if q.topic_id:
            by_topic[q.topic_id].append(q)

    ranked = []
    for row in tm["topics"]:
        tid = row["topic_id"]
        if tid not in by_topic:
            continue
        answered = [latest[q.id][1] for q in by_topic[tid] if q.id in latest]
        accuracy = sum(answered) / len(answered) if answered else None
        weakness = 1.0 if cram else 1 - (accuracy if accuracy is not None else 0.5)
        ranked.append((row["share_of_terms"] * weakness, row["share_of_terms"], row, accuracy))
    ranked.sort(key=lambda r: (r[0], r[1], r[2]["question_count"]), reverse=True)

    topics_added = 0
    for _priority, _share, row, accuracy in ranked:
        if topics_added == 2 or remaining < MINUTES_PER_QUESTION:
            break
        pool = [q for q in _ordered(by_topic[row["topic_id"]], latest, repeats) if q.id not in used]
        if not pool:
            continue
        seen = f"در {fa(row['terms_present'])} از {fa(len(tm['terms']))} ترم آمده"
        mine = ("هنوز تمرینش نکرده‌ای" if accuracy is None
                else f"دقت تو در آن {fa(round(accuracy * 100))}٪ است")
        add_practice(row["title"], f"این مبحث {seen} و {mine}.", pool)
        topics_added += 1

    if not ranked:  # course without tagged topics: a mixed set is still useful
        add_practice("سؤال‌های ترکیبی", "برای این درس هنوز مبحثی تعریف نشده است.",
                     [q for q in _ordered(qs, latest, repeats) if q.id not in used])
    return items
