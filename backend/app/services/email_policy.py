"""Почта и защита от массового создания аккаунтов.

Почта не делает регистрацию «личной», но поднимает цену десятка аккаунтов с одного ящика и
по одноразовым адресам. Что делаем:
1. Нормализуем адрес до «ключа ящика»: user+tag@x → user@x; у Gmail ещё убираем точки
   (u.ser@gmail.com — тот же ящик), googlemail.com → gmail.com. Второй аккаунт на тот же
   ключ не создать.
2. Не принимаем одноразовые почтовые сервисы (список ниже, расширяется в настройках).
Ключ хранится в users.email_key; сама почта никому не показывается.
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import User

# Самые известные одноразовые сервисы. Полный список огромен и постоянно меняется:
# при необходимости дополняйте через EXTRA_DISPOSABLE_DOMAINS в настройках (через запятую).
DISPOSABLE_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "guerrillamail.net", "guerrillamail.org", "sharklasers.com",
    "grr.la", "10minutemail.com", "10minutemail.net", "temp-mail.org", "tempmail.com", "tempmail.net",
    "tempmailo.com", "throwawaymail.com", "yopmail.com", "yopmail.net", "getnada.com", "nada.email",
    "maildrop.cc", "dispostable.com", "trashmail.com", "trashmail.net", "fakeinbox.com", "mintemail.com",
    "mailnesia.com", "emailondeck.com", "moakt.com", "mohmal.com", "burnermail.io", "spamgourmet.com",
    "mytemp.email", "tmail.ws", "discard.email", "tempr.email", "mail.tm", "1secmail.com", "1secmail.org",
    "1secmail.net", "cock.li", "inboxkitten.com", "emailfake.com", "fakemail.net", "temp-mail.io",
}
GMAIL = {"gmail.com", "googlemail.com"}


def _extra() -> set[str]:
    return {d.strip().lower() for d in settings.extra_disposable_domains.split(",") if d.strip()}


def domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower().strip()


def is_disposable(email: str) -> bool:
    domain = domain_of(email)
    return domain in DISPOSABLE_DOMAINS or domain in _extra()


def email_key(email: str) -> str:
    """Один ящик — один ключ (см. описание модуля)."""
    local, _, domain = email.lower().strip().rpartition("@")
    local = local.split("+", 1)[0]
    if domain in GMAIL:
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


async def email_taken(db: AsyncSession, email: str, *, exclude_user_id: int | None = None) -> bool:
    """Есть ли уже аккаунт на эту почту (в том числе на её «вариант» с +тегом или точками)."""
    email = email.lower().strip()
    stmt = select(User.id).where((User.email == email) | (User.email_key == email_key(email)))
    if exclude_user_id is not None:
        stmt = stmt.where(User.id != exclude_user_id)
    return (await db.scalar(stmt.limit(1))) is not None


def apply_email(user: User, email: str | None) -> None:
    """Записать почту вместе с ключом (всегда использовать вместо прямого user.email = …)."""
    user.email = email.lower().strip() if email else None
    user.email_key = email_key(email) if email else None
