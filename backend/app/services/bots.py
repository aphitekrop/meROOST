"""Защита от ботов и вход через Google — всё, что проверяется у внешних сервисов."""
import logging

import jwt
from fastapi import HTTPException, status

from app.config import settings

log = logging.getLogger("uvicorn.error")

# ---------- Cloudflare Turnstile ----------

TURNSTILE_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_captcha(token: str | None, ip: str) -> None:
    """Проверить ответ капчи. Если капча не настроена — ничего не делает."""
    if not settings.turnstile_secret:
        return
    if not token:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Подтвердите, что вы не робот")
    import httpx

    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.post(
                TURNSTILE_URL,
                data={"secret": settings.turnstile_secret, "response": token, "remoteip": ip},
            )
        ok = r.json().get("success") is True
    except Exception as e:
        log.warning("Проверка капчи не удалась: %s", e)
        ok = False
    if not ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Проверка «не робот» не пройдена, попробуйте ещё раз")


def honeypot_triggered(value: str | None) -> bool:
    """Ловушка: невидимое поле формы. Человек его не видит и не заполняет,
    а простые боты заполняют все поля подряд."""
    return bool(value)


# ---------- Вход через Google ----------

GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
_jwks_client: jwt.PyJWKClient | None = None


def verify_google_token(credential: str) -> dict:
    """Проверяет ID-токен от кнопки «Войти через Google» и возвращает его данные:
    sub (постоянный id аккаунта Google), email, email_verified, name.

    Подпись проверяется открытыми ключами Google (скачиваются и кешируются).
    """
    global _jwks_client
    if not settings.google_client_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Вход через Google не настроен")
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", cache_keys=True)
    try:
        key = _jwks_client.get_signing_key_from_jwt(credential).key
        claims = jwt.decode(
            credential,
            key,
            algorithms=["RS256"],
            audience=settings.google_client_id,
            options={"require": ["exp", "iat", "iss", "sub", "aud"]},
        )
    except jwt.PyJWTError as e:
        log.info("Google-токен отклонён: %s", e)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google не подтвердил вход, попробуйте ещё раз")
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google не подтвердил вход")
    return claims
