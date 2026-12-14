"""Study streaks, the weekly course leaderboard, question difficulty and the exam-night selection."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import services
from .coach import TEHRAN
from .models import Answer, Event, ExamAttempt, LeaderboardOptIn, ReviewCard, User

MIN_ANSWERS = 5  # students needed before a question's difficulty means anything
NIGHT_QUESTIONS = 40


def _day(dt: datetime) -> date:
    return services.aware(dt).astimezone(TEHRAN).date()


def study_days(db: Session, user_id: int) -> set[date]:
    """Tehran days on which the student answered at least one question."""
    exam = db.scalars(select(Answer.answered_at).join(ExamAttempt, ExamAttempt.id == Answer.attempt_id)
                      .where(ExamAttempt.user_id == user_id, Answer.chosen_index.is_not(None)))
    review = db.scalars(select(Event.created_at).where(Event.user_id == user_id,
                                                       Event.name == "review_answer"))
    return {_day(t) for t in [*exam, *review]}


def streak(db: Session, user_id: int, today: date | None = None) -> dict:
    days = study_days(db, user_id)
    today = today or datetime.now(TEHRAN).date()
    # a streak isn't lost until a whole day passes without studying
    current, d = 0, today if today in days else today - timedelta(days=1)
    while d in days:
        current, d = current + 1, d - timedelta(days=1)
    best = run = 0
    previous = None
    for d in sorted(days):
        run = run + 1 if previous and (d - previous).days == 1 else 1
        best, previous = max(best, run), d
    return {"current": current, "best": best, "today": today in days}


def leaderboard(db: Session, course_id: int, me: int) -> dict:
    """Different questions answered correctly in seven days. Repeating one question doesn't count twice."""
    since = datetime.now(timezone.utc) - timedelta(days=7)
    members = set(db.scalars(select(LeaderboardOptIn.user_id)))
    solved: dict[int, set[int]] = defaultdict(set)
    for user_id, question_id in db.execute(
            select(ExamAttempt.user_id, Answer.question_id)
            .join(Answer, Answer.attempt_id == ExamAttempt.id)
            .where(ExamAttempt.course_id == course_id, ExamAttempt.user_id.in_(members),
                   Answer.is_correct.is_(True), Answer.answered_at >= since)):
        solved[user_id].add(question_id)
    ranked = sorted(solved.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    rows = [{"rank": n, "name": db.get(User, uid).nickname, "solved": len(q), "me": uid == me}
            for n, (uid, q) in enumerate(ranked, 1)]
    return {"joined": me in members, "top": rows[:10],
            "mine": next((r for r in rows if r["me"]), None)}


def difficulty(db: Session, course_id: int) -> dict[int, float]:
    """question_id -> share of students whose first answer was wrong (only with enough students)."""
    first: dict[tuple[int, int], bool] = {}
    for user_id, question_id, ok in db.execute(
            select(ExamAttempt.user_id, Answer.question_id, Answer.is_correct)
            .join(Answer, Answer.attempt_id == ExamAttempt.id)
            .where(ExamAttempt.course_id == course_id, Answer.chosen_index.is_not(None))
            .order_by(Answer.answered_at, Answer.id)):
        first.setdefault((user_id, question_id), bool(ok))
    seen: dict[int, list[bool]] = defaultdict(list)
    for (_, question_id), ok in first.items():
        seen[question_id].append(ok)
    return {q: 1 - sum(v) / len(v) for q, v in seen.items() if len(v) >= MIN_ANSWERS}


def target_difficulty(db: Session, user_id: int, course_id: int) -> float | None:
    """Strong students get harder practice, struggling ones easier. None: not enough to tell."""
    ok = db.scalars(select(Answer.is_correct).join(ExamAttempt, ExamAttempt.id == Answer.attempt_id)
                    .where(ExamAttempt.user_id == user_id, ExamAttempt.course_id == course_id,
                           Answer.chosen_index.is_not(None))
                    .order_by(Answer.answered_at.desc()).limit(40)).all()
    if len(ok) < 10:
        return None
    accuracy = sum(ok) / len(ok)
    return 0.7 if accuracy > 0.75 else 0.25 if accuracy < 0.4 else None


def night_pick(db: Session, user_id: int, course_id: int, limit: int = NIGHT_QUESTIONS) -> list:
    """The night before: questions missed last time first, then the most repeated, then frequent topics."""
    qs = [q for q in db.scalars(services.approved(course_id)) if q.correct_index is not None]
    latest = services.latest_answers(db, user_id, course_id, {q.id for q in qs})
    repeats = services.repeat_counts(db, course_id)
    share = {r["topic_id"]: r["share_of_terms"] for r in services.topic_map(db, course_id)["topics"]}
    due = set(db.scalars(select(ReviewCard.question_id).where(ReviewCard.user_id == user_id)))

    def rank(q):
        missed = q.id in latest and not latest[q.id][1]
        known = q.id in latest and latest[q.id][1] and q.id not in due
        return (known, not missed, -repeats.get(q.repeat_group_id, 1), -share.get(q.topic_id, 0), q.id)

    seen: set[int] = set()
    out = []
    for q in sorted(qs, key=rank):
        if q.repeat_group_id is not None:
            if q.repeat_group_id in seen:
                continue
            seen.add(q.repeat_group_id)
        out.append(q)
    return out[:limit]
