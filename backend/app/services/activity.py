"""Учёт дней, когда человек заходил, — для статистики владельца.

Пишем не чаще раза в сутки на человека: в памяти помним, кого уже отметили сегодня.
Храним только «user_id + дата» — ни страниц, ни времени, ни адресов.
"""
from datetime import date, datetime, timezone

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models import ActivityDay, User

_seen: dict[int, date] = {}


def today() -> date:
    return datetime.now(timezone.utc).date()


async def touch(user_id: int) -> None:
    day = today()
    if _seen.get(user_id) == day:
        return
    _seen[user_id] = day
    if len(_seen) > 200_000:  # на всякий случай не даём словарю расти бесконечно
        _seen.clear()
    try:
        async with SessionLocal() as db:
            db.add(ActivityDay(user_id=user_id, day=day))
            await db.execute(
                update(User).where(User.id == user_id).values(last_seen_at=datetime.now(timezone.utc))
            )
            await db.commit()
    except IntegrityError:
        pass  # уже отмечен сегодня (например, после перезапуска сервера)
    except Exception:
        _seen.pop(user_id, None)
