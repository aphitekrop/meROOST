"""Общие зависимости для роутеров: текущий пользователь."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import User
from app.security import decode_access_token
from app.services import activity
from app.services.moderation import ensure_not_banned

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
oauth2_optional = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

DB = Annotated[AsyncSession, Depends(get_db)]


async def user_from_token(
    db: AsyncSession,
    token: str | None,
    allow_banned: bool = False,
    client: str = "unknown",
    test_token: str | None = None,
    method: str = "GET",
    path: str = "",
) -> User | None:
    """Пользователь по токену — или None, если токен битый, просрочен или отозван.

    Забаненный (мягкий бан) по умолчанию не пускается; allow_banned=True нужен
    только там, где ему оставлена личная переписка."""
    decoded = decode_access_token(token) if token else None
    if decoded is None:
        return None
    user_id, version = decoded
    user = await db.get(User, user_id)
    if (
        user is None
        or user.token_version != version
        or (user.is_banned and not allow_banned)
    ):
        return None
    from app.services.test_mode import attach, active

    await attach(db, user, test_token, method, path)
    if not active(user):
        await activity.touch(user.id, client)
    return user


async def get_user_allow_banned(
    request: Request, db: DB, token: Annotated[str, Depends(oauth2_scheme)]
) -> User:
    """Как get_current_user, но пускает и забаненных: им оставлены личные сообщения."""
    user = await user_from_token(
        db,
        token,
        allow_banned=True,
        client=request.headers.get("x-roost-client"),
        test_token=request.headers.get("x-roost-test-session"),
        method=request.method,
        path=request.url.path,
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Нужно войти в аккаунт",
            headers={"WWW-Authenticate": "Bearer"},
        )
    from app.services.test_mode import active

    request.state.achievement_user_id = None if active(user) else user.id
    return user


async def get_current_user(
    user: Annotated[User, Depends(get_user_allow_banned)],
) -> User:
    """Обычный вход: публичная часть сети закрыта для забаненных (403 с причиной)."""
    ensure_not_banned(user)
    return user


async def get_optional_user(
    request: Request, db: DB, token: Annotated[str | None, Depends(oauth2_optional)]
) -> User | None:
    """Для страниц, которые видны и гостям (профиль, пост)."""
    return await user_from_token(
        db,
        token,
        client=request.headers.get("x-roost-client"),
        test_token=request.headers.get("x-roost-test-session"),
        method=request.method,
        path=request.url.path,
    )


async def get_moderator(user: Annotated[User, Depends(get_current_user)]) -> User:
    if not user.is_moderator:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Только для модераторов")
    return user


async def get_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Только для владельца сайта")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
# Для личных сообщений: пускает и забаненных (мягкий бан)
MessengerUser = Annotated[User, Depends(get_user_allow_banned)]
Admin = Annotated[User, Depends(get_admin)]
Moderator = Annotated[User, Depends(get_moderator)]
OptionalUser = Annotated[User | None, Depends(get_optional_user)]
