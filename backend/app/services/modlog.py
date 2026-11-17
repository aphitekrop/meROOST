"""Журнал модерации: «дело» аккаунта (см. ModEvent в models.py)."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ModEvent


def log(
    db: AsyncSession,
    user_id: int,
    kind: str,
    text: str = "",
    *,
    actor_id: int | None = None,
    needs_review: bool = False,
) -> ModEvent:
    """Добавить запись (коммитит вызывающий)."""
    event = ModEvent(
        user_id=user_id, actor_id=actor_id, kind=kind, text=text[:1000], needs_review=needs_review
    )
    db.add(event)
    return event
