"""Антиспам: простые правила и лесенка наказаний.

Правила (нарушение = запрос отклонён):
1. Повторы одного и того же текста за 10 минут: посты — после 3, комментарии
   (абсолютно одинаковые) — после 4, личные сообщения — после 20.
   Запас в 3 повтора нужен, потому что из-за лага сервера пост мог задвоиться сам.
2. Ссылки: у нового аккаунта (младше 24 часов) не больше 1 в тексте, у остальных — 3.
3. Новые аккаунты: посты не чаще 5 в час, комментарии 15, сообщения 60.
4. «Холодные» сообщения: пока собеседник не ответил, можно написать не более 50.

Лесенка (счётчик spam_strikes, сбрасывается после 24 часов без нарушений):
  1-е нарушение — красное предупреждение с причиной (заголовок X-Antispam: warning);
  2-е (предупреждение проигнорировано) — таймаут 10 минут + запись для модерации;
  3-е — таймаут 1 час + запись для модерации;
  4-е — мягкий бан (лента закрыта, личка и поддержка остаются — можно оправдаться).
Повторы в течение 10 секунд после прошлого нарушения (двойной клик, ретрай) не
считаются как «проигнорировано».

Текст сервер не хранит: для повторов держится только хэш в памяти процесса.
В секретных чатах текста нет — работают только счётчики.
"""
import hashlib
import re
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Message, User
from app.services import modlog
from app.services.limits import Limit, RateLimiter
from app.services.moderation import ban
from app.services.modnotify import notify_staff

NEW_ACCOUNT_HOURS = 24
DUP_WINDOW = 600
DUP_LIMIT = {"post": 3, "comment": 4, "message": 20}
LINKS_NEW = 1
LINKS_OLD = 3
COLD_LIMIT = 50
GRACE_SECONDS = 10
STRIKES_RESET_HOURS = 24
TIMEOUTS_MINUTES = (10, 60)  # 2-е и 3-е нарушение

NEW_LIMITS = {
    "post": Limit(5, 3600, "в первые 24 часа после регистрации нельзя публиковать более 5 записей в час"),
    "comment": Limit(15, 3600, "в первые 24 часа после регистрации нельзя оставлять более 15 комментариев в час"),
    "message": Limit(60, 3600, "в первые 24 часа после регистрации нельзя отправлять более 60 сообщений в час"),
}

_LINK = re.compile(
    r"(?:https?://|www\.|t\.me/)\S+|\b[\w-]+\.(?:ru|com|net|org|io|xyz|top|su)\b", re.I
)
_recent: dict[tuple[int, str], deque[float]] = {}
_new_limiter = RateLimiter()


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def is_new_account(user: User) -> bool:
    return datetime.now(timezone.utc) - _aware(user.created_at) < timedelta(hours=NEW_ACCOUNT_HOURS)


def is_muted(user: User) -> bool:
    return user.muted_until is not None and _aware(user.muted_until) > datetime.now(timezone.utc)


def _headers(level: str) -> dict[str, str]:
    return {"X-Antispam": level}


def _raise_muted(user: User) -> None:
    until = _aware(user.muted_until)
    raise HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Сработал антиспам: вам временно нельзя публиковать и писать — до {until:%H:%M} UTC.",
        headers=_headers("timeout"),
    )


async def _violation(db: AsyncSession, user: User, reason: str) -> None:
    """Зафиксировать нарушение и ответить по лесенке. Всегда бросает исключение."""
    now = datetime.now(timezone.utc)
    last = _aware(user.spam_last_at) if user.spam_last_at else None
    if last and (now - last).total_seconds() < GRACE_SECONDS:
        # Тот же самый «залп» — ступень не повышаем
        level = "timeout" if is_muted(user) else "warning"
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, f"Антиспам: {reason}.", headers=_headers(level)
        )
    if last and now - last > timedelta(hours=STRIKES_RESET_HOURS):
        user.spam_strikes = 0
    user.spam_strikes += 1
    user.spam_last_at = now
    strikes = user.spam_strikes

    if strikes == 1:
        modlog.log(db, user.id, "spam_warning", reason)
        await db.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Предупреждение: {reason}. Работает антиспам, просим отнестись с пониманием. "
            "Если нарушение повторится, вам временно ограничат публикации.",
            headers=_headers("warning"),
        )
    if strikes - 2 < len(TIMEOUTS_MINUTES):
        minutes = TIMEOUTS_MINUTES[strikes - 2]
        user.muted_until = now + timedelta(minutes=minutes)
        modlog.log(db, user.id, "spam_timeout", f"{reason}. Таймаут {minutes} мин.", needs_review=True)
        await db.commit()
        await notify_staff(
            db, "Антиспам: таймаут", f"@{user.username}: {reason}", "/moderation/events", "mod-events"
        )
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Предупреждение проигнорировано: {reason}. Публикации и сообщения отключены на {minutes} мин. "
            "Модераторы уведомлены. При повторе ограничение будет дольше, затем — блокировка.",
            headers=_headers("timeout"),
        )
    modlog.log(db, user.id, "spam_ban", reason, needs_review=True)
    await ban(db, user, None, f"Антиспам: {reason}", auto=True)
    await notify_staff(
        db, "Антиспам: ограничен аккаунт", f"@{user.username}: {reason}", "/moderation/events", "mod-events"
    )
    from app.services import roost  # здесь, чтобы не было циклического импорта

    cid = await roost.open_ticket(db, user.id)  # обращение открыто: модераторы видят ответ
    await roost.send_roost_message(
        db, cid,
        "Аккаунт ограничен антиспамом за повторные нарушения: лента закрыта, личные сообщения работают. "
        "Напишите сюда, что произошло, — модератор рассмотрит обращение и при ошибке снимет ограничение.",
    )
    raise HTTPException(
        status.HTTP_403_FORBIDDEN,
        "Аккаунт ограничен за повторные нарушения антиспама. Лента закрыта, но личные сообщения "
        "работают: напишите в поддержку Roost и объясните ситуацию — модератор рассмотрит обращение.",
        headers=_headers("ban"),
    )


async def check_content(db: AsyncSession, user: User, kind: str, text: str | None) -> None:
    """kind: post | comment | message. Бросает 429/403, если действие нельзя."""
    if not settings.rate_limit_enabled:
        return
    if is_muted(user):
        _raise_muted(user)
    new = is_new_account(user)
    if new:
        limit = NEW_LIMITS[kind]
        if _new_limiter.hit(f"{kind}:{user.id}", Limit(limit.count, limit.seconds, "")) is not None:
            await _violation(db, user, limit.message)
    text = (text or "").strip()
    if not text:
        return
    if len(_LINK.findall(text)) > (LINKS_NEW if new else LINKS_OLD):
        await _violation(
            db, user,
            "в новом аккаунте можно указывать не более 1 ссылки" if new else "в тексте не более 3 ссылок",
        )
    norm = text if kind == "comment" else re.sub(r"\W+", "", text.lower())
    if len(norm) < 4:
        return
    key = (user.id, hashlib.sha1(f"{kind}:{norm}".encode()).hexdigest())
    now = time.monotonic()
    q = _recent.setdefault(key, deque())
    while q and q[0] <= now - DUP_WINDOW:
        q.popleft()
    if len(q) >= DUP_LIMIT[kind]:
        await _violation(db, user, "один и тот же текст нельзя отправлять много раз подряд")
    q.append(now)
    if len(_recent) > 20000:  # не даём словарю расти бесконечно
        for k in [k for k, v in _recent.items() if not v or v[-1] <= now - DUP_WINDOW]:
            del _recent[k]


async def check_cold_messages(db: AsyncSession, user: User, conversation_id: int) -> None:
    """Личный чат: пока собеседник ни разу не ответил, пишем не более COLD_LIMIT сообщений."""
    if not settings.rate_limit_enabled:
        return
    rows = (
        await db.execute(
            select(Message.sender_id, func.count())
            .where(Message.conversation_id == conversation_id)
            .group_by(Message.sender_id)
        )
    ).all()
    mine = sum(c for s, c in rows if s == user.id)
    theirs = sum(c for s, c in rows if s != user.id)
    if theirs == 0 and mine >= COLD_LIMIT:
        await _violation(db, user, "собеседник не отвечает — подождите ответа, прежде чем писать дальше")
