"""Баны: общая логика для входа, модерации и команд администратора."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.services import modlog

FOREVER = datetime(9999, 1, 1, tzinfo=timezone.utc)


def ban_text(user: User) -> str:
    until = user.banned_until
    if until is not None and until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    when = "навсегда" if until is None or until.year >= 9999 else f"до {until:%d.%m.%Y %H:%M} UTC"
    reason = f" Причина: {user.ban_reason}" if user.ban_reason else ""
    return f"Доступ к ленте и публичным разделам ограничен модератором {when}. Личные сообщения доступны.{reason}"


def ensure_not_banned(user: User) -> None:
    if user.is_banned:
        raise HTTPException(status.HTTP_403_FORBIDDEN, ban_text(user))


async def ban(
    db: AsyncSession, user: User, days: int | None, reason: str, actor_id: int | None = None,
    auto: bool = False,
) -> None:
    """Мягкий бан: лента, посты, комментарии, подписки и т.п. закрыты до окончания срока.

    Вход и личные сообщения (личные и секретные чаты) остаются: человек не теряет
    переписку, а сервер не читает её — он только выдаёт собеседникам флаг is_banned."""
    now = datetime.now(timezone.utc)
    user.banned_until = FOREVER if days is None else now + timedelta(days=days)
    user.ban_reason = reason.strip()
    user.ban_auto = auto  # бан вручную (или подтверждение) снимает «автоматический» статус
    modlog.log(
        db, user.id, "ban",
        f"{'навсегда' if days is None else f'на {days} дн.'}: {user.ban_reason}", actor_id=actor_id,
    )
    await db.commit()


async def unban(db: AsyncSession, user: User, actor_id: int | None = None) -> None:
    user.banned_until = None
    user.ban_reason = ""
    user.ban_auto = False
    user.spam_strikes = 0
    modlog.log(db, user.id, "unban", "", actor_id=actor_id)
    await db.commit()
