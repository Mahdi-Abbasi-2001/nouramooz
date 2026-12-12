"""Spaced repetition via FSRS. Card state is stored as JSON on ReviewCard."""
from datetime import datetime, timezone

from fsrs import Card, Rating, Scheduler

_RATINGS = {"again": Rating.Again, "hard": Rating.Hard, "good": Rating.Good, "easy": Rating.Easy}


def new_card_state() -> tuple[dict, datetime]:
    card = Card()
    return card.to_dict(), card.due


def review(state: dict, rating: str, desired_retention: float = 0.9,
           at: datetime | None = None) -> tuple[dict, datetime]:
    scheduler = Scheduler(desired_retention=desired_retention)
    card = Card.from_dict(state) if state else Card()
    card, _log = scheduler.review_card(card, _RATINGS[rating], review_datetime=at or datetime.now(timezone.utc))
    return card.to_dict(), card.due


def retrievability(state: dict, at: datetime | None = None) -> float:
    """Chance the student recalls this card at `at` (default now). New cards count as 0."""
    if not state or not state.get("last_review"):
        return 0.0
    card = Card.from_dict(state)
    return float(Scheduler().get_card_retrievability(card, current_datetime=at or datetime.now(timezone.utc)))
