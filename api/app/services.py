"""Shared logic used by routers and the Bale bot."""
import random
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Answer, Course, ExamAttempt, Question, ReviewCard, Topic
from .schemas import QuestionOut
from .srs import fsrs_wrapper as srs


def aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; Postgres returns aware ones. Treat naive as UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def approved(course_id: int):
    return select(Question).where(Question.course_id == course_id, Question.status == "approved")


def repeat_counts(db: Session, course_id: int) -> dict[int, int]:
    """repeat_group_id -> number of distinct terms the group appears in."""
    rows = db.execute(
        select(Question.repeat_group_id, func.count(func.distinct(Question.term)))
        .where(Question.course_id == course_id, Question.status == "approved",
               Question.repeat_group_id.is_not(None))
        .group_by(Question.repeat_group_id)).all()
    return {g: n for g, n in rows}


def to_out(q: Question, counts: dict[int, int]) -> QuestionOut:
    return QuestionOut(id=q.id, number=q.number, text=q.text, options=q.options, term=q.term,
                       topic_id=q.topic_id, repeat_count=counts.get(q.repeat_group_id, 1))


def topic_map(db: Session, course_id: int) -> dict:
    """Frequency of each topic across exam terms + overall repetition rate."""
    qs = db.scalars(approved(course_id)).all()
    terms = {q.term for q in qs if q.term}
    topics = {t.id: t for t in db.scalars(select(Topic).where(Topic.course_id == course_id))}
    per_topic_terms: dict[int | None, set[str]] = defaultdict(set)
    per_topic_count: dict[int | None, int] = defaultdict(int)
    per_term: dict[int | None, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for q in qs:
        if q.term:
            per_term[q.topic_id][q.term] += 1
        per_topic_terms[q.topic_id].add(q.term)
        per_topic_count[q.topic_id] += 1
    rows = []
    for tid, count in per_topic_count.items():
        t = topics.get(tid)
        rows.append({
            "topic_id": tid, "title": t.title if t else "بدون مبحث", "chapter": t.chapter if t else "",
            "question_count": count, "terms_present": len(per_topic_terms[tid]),
            "per_term": dict(per_term[tid]),
            "share_of_terms": round(len(per_topic_terms[tid]) / len(terms), 2) if terms else 0,
        })
    rows.sort(key=lambda r: (r["share_of_terms"], r["question_count"]), reverse=True)
    in_groups = [q for q in qs if q.repeat_group_id is not None]
    return {"terms": sorted(terms), "total_questions": len(qs),
            "repeated_questions": len(in_groups),
            "repetition_rate": round(len(in_groups) / len(qs), 3) if qs else 0, "topics": rows}


def build_exam(db: Session, course: Course, kind: str, topic_id: int | None = None,
               repeated_only: bool = False, term: str | None = None,
               count: int | None = None, rng: random.Random | None = None,
               difficulty: dict[int, float] | None = None, target: float | None = None) -> list[Question]:
    """Pick questions. Mock exams mirror the historical topic mix and avoid repeat-group twins."""
    rng = rng or random.Random()
    n = count or (5 if kind == "quick" else course.exam_question_count)
    stmt = approved(course.id).where(Question.correct_index.is_not(None))
    if topic_id:
        stmt = stmt.where(Question.topic_id == topic_id)
    if term:
        stmt = stmt.where(Question.term == term)
    if repeated_only:
        stmt = stmt.where(Question.repeat_group_id.is_not(None))
    pool = db.scalars(stmt).all()
    # keep one question per repeat group so a mock never shows the same item twice
    seen_groups: set[int] = set()
    unique: list[Question] = []
    rng.shuffle(pool)
    for q in pool:
        if q.repeat_group_id is not None:
            if q.repeat_group_id in seen_groups:
                continue
            seen_groups.add(q.repeat_group_id)
        unique.append(q)
    if kind != "mock" and difficulty and target is not None:
        # nearest to the wanted difficulty first; unmeasured questions count as average
        unique.sort(key=lambda q: round(abs(difficulty.get(q.id, 0.5) - target), 1))
    if kind != "mock" or topic_id or len(unique) <= n:
        return unique[:n]
    # topic-weighted sampling for mocks
    by_topic: dict[int | None, list[Question]] = defaultdict(list)
    for q in unique:
        by_topic[q.topic_id].append(q)
    chosen: list[Question] = []
    total = len(unique)
    for items in by_topic.values():
        take = max(1, round(n * len(items) / total))
        chosen.extend(items[:take])
    rng.shuffle(chosen)
    if len(chosen) < n:
        rest = [q for q in unique if q not in chosen]
        chosen.extend(rest[: n - len(chosen)])
    return chosen[:n]


def upsert_card(db: Session, user_id: int, q: Question, correct: bool) -> ReviewCard:
    """Wrong answers create/advance a card; FSRS decides the next due time."""
    card = db.scalar(select(ReviewCard).where(ReviewCard.user_id == user_id,
                                              ReviewCard.question_id == q.id))
    if not card:
        state, due = srs.new_card_state()
        card = ReviewCard(user_id=user_id, question_id=q.id, course_id=q.course_id,
                          fsrs_state=state, due=due, reps=0, lapses=0)
        db.add(card)
    state, due = srs.review(card.fsrs_state, "good" if correct else "again")
    card.fsrs_state, card.due = {**state, "last_correct": correct}, due
    card.reps += 1
    if not correct:
        card.lapses += 1
    return card


def user_cards(db: Session, user_id: int, course_id: int) -> dict[int, ReviewCard]:
    return {c.question_id: c for c in db.scalars(select(ReviewCard).where(
        ReviewCard.user_id == user_id, ReviewCard.course_id == course_id))}


def latest_answers(db: Session, user_id: int, course_id: int,
                   ids: set[int]) -> dict[int, tuple[datetime, bool]]:
    """question_id -> (when, was it correct) from exams and daily review, newest wins."""
    latest: dict[int, tuple[datetime, bool]] = {}
    for a in db.scalars(select(Answer).join(ExamAttempt, ExamAttempt.id == Answer.attempt_id)
                        .where(ExamAttempt.user_id == user_id, ExamAttempt.course_id == course_id,
                               Answer.chosen_index.is_not(None))):
        when = aware(a.answered_at)
        if a.question_id in ids and (a.question_id not in latest or when >= latest[a.question_id][0]):
            latest[a.question_id] = (when, a.is_correct)
    for qid, c in user_cards(db, user_id, course_id).items():  # daily-review answers live on the card
        state = c.fsrs_state or {}
        if qid in ids and "last_correct" in state and state.get("last_review"):
            when = aware(datetime.fromisoformat(state["last_review"]))
            if qid not in latest or when >= latest[qid][0]:
                latest[qid] = (when, state["last_correct"])
    return latest


GUESS = 0.25  # chance of getting an unseen four-option question right


def readiness(db: Session, user_id: int, course_id: int, at: datetime | None = None) -> float | None:
    """Expected share of the course's distinct questions the student would answer correctly.

    Per question (repeat-group twins count once), using the latest answer: wrong = 0,
    right = 1 (or the FSRS recall probability at `at` if it has a review card), never answered = a guess.
    None until the student has answered something.
    """
    at = at or datetime.now(timezone.utc)
    qs = db.scalars(approved(course_id)).all()
    latest = latest_answers(db, user_id, course_id, {q.id for q in qs})
    cards = user_cards(db, user_id, course_id)
    if not latest:
        return None

    items: dict[tuple[str, int], list[int]] = defaultdict(list)
    for q in qs:
        items[("group", q.repeat_group_id) if q.repeat_group_id else ("one", q.id)].append(q.id)
    total = 0.0
    for members in items.values():
        seen = [(latest[m][0], latest[m][1], m) for m in members if m in latest]
        if not seen:
            total += GUESS
            continue
        _, correct, qid = max(seen)
        if correct:
            total += srs.retrievability(cards[qid].fsrs_state, at) if qid in cards else 1.0
    return round(total / len(items), 3)
