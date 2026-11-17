"""Ограничение частоты запросов: защита от спама и подбора паролей.

Скользящее окно: на каждый ключ («вход:ivan:1.2.3.4») храним времена
последних попыток и считаем, сколько их было за окно.

Всё хранится в памяти одного процесса — для одного сервера этого хватает.
Когда серверов станет несколько, то же самое делают в Redis
(интерфейс hit/reset останется прежним).
"""
from fastapi import Depends, HTTPException, Request, status

from app.config import settings
from app.services.limits import LIMITS, Limit, RateLimiter

__all__ = ["LIMITS", "Limit", "RateLimiter", "limiter", "check", "record", "reset"]

limiter = RateLimiter()


def _wait_text(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} сек."
    minutes = (seconds + 59) // 60
    return f"{minutes} мин."


def too_many(seconds: int, message: str) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"{message} (ещё {_wait_text(seconds)})",
        headers={"Retry-After": str(seconds)},
    )


def check(name: str, key: object, *, count: bool = True) -> None:
    """Засчитать действие name для ключа key; 429, если лимит превышен.
    count=False — только проверить, не засчитывая (для «неудачных входов»)."""
    if not settings.rate_limit_enabled:
        return
    limit = LIMITS[name]
    full_key = f"{name}:{key}"
    wait = limiter.hit(full_key, limit) if count else limiter.retry_after(full_key, limit)
    if wait is not None:
        raise too_many(wait, limit.message)


def record(name: str, key: object) -> None:
    """Засчитать событие, не прерывая запрос (например, неудачный вход)."""
    if settings.rate_limit_enabled:
        limiter.hit(f"{name}:{key}", LIMITS[name])


def reset(name: str, key: object) -> None:
    limiter.reset(f"{name}:{key}")


def client_ip(request: Request) -> str:
    """Адрес клиента. За своим прокси — из X-Forwarded-For (см. trust_proxy_headers)."""
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def per_user(name: str):
    """Зависимость для роутера: лимит на пользователя.
        @router.post("", dependencies=[per_user("post")])"""
    from app.deps import get_user_allow_banned  # здесь, чтобы не было циклического импорта

    async def dependency(user=Depends(get_user_allow_banned)) -> None:
        check(name, user.id)

    return Depends(dependency)


def per_ip(name: str):
    async def dependency(request: Request) -> None:
        check(name, client_ip(request))

    return Depends(dependency)
