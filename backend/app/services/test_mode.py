"""Private, expiring admin sandbox. Never use it in public serializers."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from fastapi import HTTPException
from sqlalchemy import delete, update
from app.models import AdminTestSession, GameLoadout

HEADER = "X-Roost-Test-Session"


def active(user):
    session = getattr(user, "_test_session", None)
    return session if user.role == "admin" and session else None


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


async def attach(db, user, token, method="GET", path=""):
    if not token:
        return
    row = (
        await db.get(AdminTestSession, hash_token(token))
        if user.role == "admin" and len(token) < 200
        else None
    )
    now = datetime.now(timezone.utc)
    expires = (
        row.expires_at.replace(tzinfo=timezone.utc)
        if row and row.expires_at.tzinfo is None
        else row.expires_at
        if row
        else None
    )
    if (
        row is None
        or row.user_id != user.id
        or row.token_version != user.token_version
        or expires <= now
    ):
        raise HTTPException(
            403,
            "Тестовый режим завершён. Включите его заново.",
            headers={"X-Roost-Test-Expired": "1"},
        )
    allowed = {
        ("POST", "/admin/test-mode"),
        ("DELETE", "/admin/test-mode"),
        ("PUT", "/rewards/selection"),
        ("PUT", "/games/rewards"),
        ("POST", "/games/results"),
        ("PUT", "/achievements/showcase"),
        ("POST", "/achievements/seen"),
    }
    if (
        method not in ("GET", "HEAD", "OPTIONS")
        and (method, path.rstrip("/")) not in allowed
    ):
        raise HTTPException(
            409,
            "В тестовом режиме доступны только достижения, награды и игры. Для этого действия выключите тестовый режим.",
        )
    user._test_session = row


async def create(db, user):
    old = active(user)
    if old:
        await db.delete(old)
    await db.execute(
        delete(AdminTestSession).where(
            AdminTestSession.expires_at < datetime.now(timezone.utc)
        )
    )
    token = secrets.token_urlsafe(32)
    game = await db.get(GameLoadout, user.id)
    row = AdminTestSession(
        token_hash=hash_token(token),
        user_id=user.id,
        token_version=user.token_version,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=8),
        state={
            "social": dict(user.public_cosmetics or {}),
            "appearance": dict(user.appearance or {}),
            "game": dict(game.choices if game else {}),
            "showcase": list(user.achievement_showcase or []),
        },
    )
    db.add(row)
    await db.commit()
    return dict(
        token=token, user_id=user.id, expires_at=row.expires_at.isoformat(), active=True
    )


async def set_value(db, user, key, value):
    session = active(user)
    if not session:
        raise HTTPException(403, "Тестовый режим выключен")
    await db.execute(
        update(AdminTestSession)
        .where(AdminTestSession.token_hash == session.token_hash)
        .values(user_id=user.id)
    )
    await db.refresh(session)
    session.state = {**session.state, key: value}
    await db.commit()
    return value


def grants(catalog, user, real=None):
    row = active(user)
    return (
        {
            i["code"]: SimpleNamespace(
                code=i["code"], earned_at=row.created_at, seen=True, test_only=True
            )
            for i in catalog
        }
        if row
        else (real or {})
    )
