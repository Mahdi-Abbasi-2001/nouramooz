from sqlalchemy.orm import Session

from .models import Event


def log_event(db: Session, user_id: int | None, name: str, **data) -> None:
    db.add(Event(user_id=user_id, name=name, data=data))
