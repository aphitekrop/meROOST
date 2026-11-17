"""Одноразовые коды из письма (6 цифр).

- живут 15 минут;
- на один код — не больше 5 попыток ввода, потом нужен новый;
- новый код можно запросить не чаще раза в минуту;
- в базе хранится только HMAC кода, не сам код.
"""
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import EmailCode
from app.services.mailer import send_code
from app.services.ratelimit import too_many

log = logging.getLogger("uvicorn.error")

CODE_TTL_MINUTES = 15
MAX_ATTEMPTS = 5
RESEND_SECONDS = 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash(email: str, purpose: str, code: str) -> str:
    msg = f"{purpose}:{email}:{code}".encode()
    return hmac.new(settings.jwt_secret.encode(), msg, hashlib.sha256).hexdigest()


async def issue(db: AsyncSession, email: str, purpose: str, user_id: int | None = None) -> str:
    """Создать и отправить новый код. Возвращает сам код (для режима разработки)."""
    last = await db.scalar(
        select(EmailCode)
        .where(EmailCode.email == email, EmailCode.purpose == purpose)
        .order_by(EmailCode.id.desc())
        .limit(1)
    )
    if last is not None and not last.used:
        passed = (_now() - _aware(last.created_at)).total_seconds()
        if passed < RESEND_SECONDS:
            raise too_many(int(RESEND_SECONDS - passed) + 1, "Код уже отправлен. Новый можно запросить")

    # Старые коды больше не действуют
    await db.execute(
        update(EmailCode)
        .where(EmailCode.email == email, EmailCode.purpose == purpose, EmailCode.used.is_(False))
        .values(used=True)
    )
    code = f"{secrets.randbelow(10**6):06d}"
    row = EmailCode(
        email=email,
        purpose=purpose,
        user_id=user_id,
        code_hash=_hash(email, purpose, code),
        expires_at=_now() + timedelta(minutes=CODE_TTL_MINUTES),
    )
    db.add(row)
    await db.commit()
    try:
        await send_code(email, purpose, code, CODE_TTL_MINUTES)
    except Exception as e:
        # Письмо не ушло: код гасим (чтобы не мешала пауза «раз в минуту»),
        # а причину пишем в журнал сервера.
        row.used = True
        await db.commit()
        log.error(
            "Не удалось отправить письмо на %s: %s: %s. "
            "Проверьте почту командой на сервере: socnet test-email ВАША_ПОЧТА",
            email, type(e).__name__, e,
        )
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Не получилось отправить письмо с кодом. Попробуйте через пару минут — "
            "если не поможет, напишите администратору.",
        )
    return code


async def consume(db: AsyncSession, email: str, purpose: str, code: str) -> EmailCode:
    """Проверить код и погасить его. Ошибка 400 — если код неверный или устарел."""
    row = await db.scalar(
        select(EmailCode)
        .where(EmailCode.email == email, EmailCode.purpose == purpose, EmailCode.used.is_(False))
        .order_by(EmailCode.id.desc())
        .limit(1)
    )
    if row is None or _aware(row.expires_at) < _now():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Код устарел — запросите новый")
    if row.attempts >= MAX_ATTEMPTS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Слишком много попыток — запросите новый код")

    row.attempts += 1
    ok = hmac.compare_digest(row.code_hash, _hash(email, purpose, code.strip()))
    if ok:
        row.used = True
    await db.commit()
    if not ok:
        left = MAX_ATTEMPTS - row.attempts
        hint = f" Осталось попыток: {left}" if left else " Запросите новый код"
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неверный код." + hint)
    return row


def dev_code(code: str) -> str | None:
    """Код показываем прямо на сайте только в режиме разработки без почты."""
    return code if settings.dev_mode and not settings.email_configured else None
