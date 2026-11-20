"""Учёт дней, когда человек заходил, — для статистики владельца.

Пишем не чаще раза в сутки на человека для каждого типа клиента: в памяти помним, кого уже отметили сегодня.
Храним user_id, дату и два признака клиента — без страниц, точного времени или адресов.
"""
from datetime import date, datetime, timezone

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models import ActivityDay, User

_seen: dict[tuple[int, str], date] = {}


def today() -> date:
    return datetime.now(timezone.utc).date()


def client_kind(value) -> str:
    return value if value in ("android", "web") else "unknown"


async def touch(user_id: int, client: str = "unknown") -> None:
    day = today()
    client = client_kind(client)
    key = (user_id, client)
    if _seen.get(key) == day:
        return
    _seen[key] = day
    if len(_seen) > 200_000:  # на всякий случай не даём словарю расти бесконечно
        _seen.clear()
    try:
        async with SessionLocal() as db:
            row = await db.get(ActivityDay, (user_id, day))
            if row is None:
                row = ActivityDay(user_id=user_id, day=day)
                db.add(row)
            if client == "android": row.used_android = True
            if client == "web": row.used_web = True
            await db.execute(
                update(User).where(User.id == user_id).values(last_seen_at=datetime.now(timezone.utc))
            )
            await db.commit()
    except IntegrityError:
        # Parallel requests may insert the same day. Preserve the platform flag.
        try:
            if client != "unknown":
                async with SessionLocal() as db:
                    await db.execute(update(ActivityDay).where(ActivityDay.user_id == user_id, ActivityDay.day == day).values(**{"used_android" if client == "android" else "used_web": True}))
                    await db.commit()
        except Exception:
            _seen.pop(key, None)
    except Exception:
        _seen.pop(key, None)
