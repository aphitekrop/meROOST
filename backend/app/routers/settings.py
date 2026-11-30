"""Общие настройки аккаунта. Всё хранится в аккаунте, поэтому одинаково
на всех устройствах."""

import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from app.realtime import manager
from app.deps import DB, CurrentUser
from app.models import (
    Block,
    CloseFriend,
    Community,
    PostView,
    ProfileField,
    RecFeedback,
    RecMute,
    User,
)
from app.routers.auth import USERNAME_TAKEN, ensure_username_available
from app.config import settings
from app.services import email_policy, recovery, erasure
from app.services.export import build_export
from app.services.privacy import apply_preset, privacy_mode
from app.schemas import (
    CodeSent,
    CommunityBrief,
    EmailChange,
    EmailChangeStart,
    PasswordChange,
    PasswordConfirm,
    PrivacyModeIn,
    PrivacySummary,
    RecoveryCode,
    ProfileFieldDef,
    ProfileFieldOut,
    ProfileFieldsIn,
    RecHideIn,
    RecMuteOut,
    SettingsOut,
    SettingsUpdate,
    Token,
    UserPublic,
    UsernameChange,
)
from app.security import create_access_token, hash_password, verify_password
from app.services import email_codes
from app.services.passwords import ensure_strong
from app.services.profile_fields import BY_KEY, FIELDS, ORDER
from app.services.ratelimit import check

router = APIRouter(prefix="/settings", tags=["Настройки"])


def _check_password(user: User, password: str) -> None:
    if not user.has_password:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Сначала задайте пароль (вы входите через Google): «Задать пароль» в разделе «Аккаунт»",
        )
    if not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Неверный пароль")


async def _revoke_sessions(db: DB, user: User) -> Token:
    """Все старые токены перестают работать; текущему устройству — новый."""
    user.token_version = (user.token_version or 0) + 1
    await db.commit()
    await db.refresh(user)
    await manager.drop_user(user.id)
    return Token(access_token=create_access_token(user))


@router.get("", response_model=SettingsOut)
async def get_settings(me: CurrentUser):
    from app.services.test_mode import active

    if active(me):
        result = SettingsOut.model_validate(me)
        result.appearance = active(me).state.get("appearance", me.appearance)
        return result
    return me


@router.patch("", response_model=SettingsOut)
async def update_settings(data: SettingsUpdate, me: CurrentUser, db: DB):
    if data.appearance is not None:
        from app.services.palettes import validate_hue

        await validate_hue(db, me, data.appearance.model_dump())
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(me, field, value)
    await db.commit()
    await db.refresh(me)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "appearance" in changes or "theme" in changes:
        await manager.send_to_user(
            me.id,
            {
                "type": "appearance_updated",
                "theme": me.theme,
                "appearance": me.appearance,
            },
        )
    return me


# ---------- Аккаунт и безопасность ----------


@router.post("/username", response_model=SettingsOut)
async def change_username(data: UsernameChange, me: CurrentUser, db: DB):
    username = data.username.lower()
    await ensure_username_available(db, username, own_id=me.id)
    me.username = username
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, USERNAME_TAKEN) from exc
    await db.refresh(me)
    return me


@router.post("/email/start", response_model=CodeSent)
async def change_email_start(data: EmailChangeStart, me: CurrentUser, db: DB):
    """Смена почты, шаг 1: пароль верный → код на НОВУЮ почту."""
    _check_password(me, data.password)
    email = data.email.lower()
    if email == me.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Это и так ваша почта")
    if settings.block_disposable_email and email_policy.is_disposable(email):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Одноразовые почтовые адреса не принимаются",
        )
    if await email_policy.email_taken(db, email, exclude_user_id=me.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Эта почта уже используется")
    check("email_code", email)
    code = await email_codes.issue(db, email, "email", me.id)
    return CodeSent(
        resend_after=email_codes.RESEND_SECONDS, dev_code=email_codes.dev_code(code)
    )


@router.post("/email", response_model=SettingsOut)
async def change_email(data: EmailChange, me: CurrentUser, db: DB):
    """Смена почты, шаг 2: код из письма на новую почту."""
    email = data.email.lower()
    row = await email_codes.consume(db, email, "email", data.code)
    if row.user_id != me.id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Код устарел — запросите новый"
        )
    if await email_policy.email_taken(db, email, exclude_user_id=me.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Эта почта уже используется")
    email_policy.apply_email(me, email)
    me.email_verified = True
    await db.commit()
    await db.refresh(me)
    return me


@router.delete("/email", response_model=SettingsOut)
async def remove_email(data: PasswordConfirm, me: CurrentUser, db: DB):
    """Убрать почту из аккаунта: сервис забывает её. Нужен пароль и код восстановления на руках —
    без почты пароль можно вернуть только по коду."""
    _check_password(me, data.password)
    if me.email is None:
        return me
    if not me.has_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Сначала задайте пароль")
    if not me.recovery_hash:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Сначала выпустите код восстановления: без почты и кода доступ к аккаунту будет не вернуть",
        )
    email_policy.apply_email(me, None)
    me.email_verified = False
    await db.commit()
    await db.refresh(me)
    return me


@router.post("/recovery-code", response_model=RecoveryCode)
async def new_recovery_code(data: PasswordConfirm, me: CurrentUser, db: DB):
    """Выпустить новый код восстановления (старый перестанет работать). Показывается один раз."""
    _check_password(me, data.password)
    code = recovery.generate()
    me.recovery_hash = recovery.hash_code(code)
    await db.commit()
    return RecoveryCode(recovery_code=code)


# ---------- Приватность: режим и «что о вас известно» ----------


@router.get("/privacy/summary", response_model=PrivacySummary)
async def privacy_summary(me: CurrentUser, db: DB):
    """Что вы указали и что из этого видно всем."""
    fields = (
        await db.scalars(select(ProfileField).where(ProfileField.user_id == me.id))
    ).all()
    fields = [f for f in fields if f.key in BY_KEY and f.value]
    provided: list[str] = []
    public: list[str] = []
    if me.email:
        provided.append(
            "Почта (её никто не видит, она нужна только для входа и восстановления)"
        )
    if me.display_name != me.username:
        provided.append("Имя")
    if me.bio:
        provided.append("О себе")
    if me.avatar_url:
        provided.append("Фото профиля")
    if fields:
        provided.append("Анкета: " + ", ".join(BY_KEY[f.key].label for f in fields))

    if me.profile_visibility == "everyone":
        public.append("Профиль целиком (имя, фото, о себе, подписчики)")
    else:
        public.append("Имя и фото видны всем, остальной профиль скрыт")
    if me.posts_visibility == "everyone":
        public.append("Записи на стене")
    shown = [BY_KEY[f.key].label for f in fields if f.visibility == "everyone"]
    if shown and me.profile_visibility == "everyone":
        public.append("Пункты анкеты для всех: " + ", ".join(shown))
    if me.searchable:
        public.append("Вас можно найти в поиске")
    if me.show_online:
        public.append("Статус «в сети» и время последнего визита")
    return PrivacySummary(
        mode=privacy_mode(me),
        anonymous=not provided,
        provided=provided,
        public=public,
        only_email=len(provided) == 1 and provided[0].startswith("Почта"),
    )


@router.post("/privacy/mode", response_model=SettingsOut)
async def set_privacy_mode(data: PrivacyModeIn, me: CurrentUser, db: DB):
    """Выбрать «приватный» или «публичный» аккаунт (набор настроек одним нажатием).
    Заодно сохраняет имя и «о себе», если их указали. Отмечает стартовую анкету пройденной."""
    if not me.privacy_chosen and not data.accepted_policy:
        raise HTTPException(
            422, "Подтвердите ознакомление с политикой конфиденциальности"
        )
    apply_preset(me, data.mode)
    if data.display_name is not None:
        me.display_name = data.display_name.strip() or me.username
    if data.bio is not None:
        me.bio = data.bio.strip()
    if data.mode == "private":  # пункты анкеты тоже прячем
        await db.execute(
            update(ProfileField)
            .where(ProfileField.user_id == me.id)
            .values(visibility="nobody")
        )
    me.privacy_chosen = True
    await db.commit()
    await db.refresh(me)
    return me


@router.post("/password", response_model=Token)
async def change_password(data: PasswordChange, me: CurrentUser, db: DB):
    """Смена пароля выходит из аккаунта на всех других устройствах."""
    _check_password(me, data.current_password)
    await ensure_strong(
        data.new_password,
        username=me.username,
        email=me.email or "",
        display_name=me.display_name,
    )
    if verify_password(data.new_password, me.password_hash):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Новый пароль совпадает со старым"
        )
    me.password_hash = hash_password(data.new_password)
    return await _revoke_sessions(db, me)


@router.post("/logout-all", response_model=Token)
async def logout_everywhere(me: CurrentUser, db: DB):
    """Выйти на всех устройствах, кроме текущего."""
    return await _revoke_sessions(db, me)


@router.get("/export")
async def export_my_data(
    me: CurrentUser,
    db: DB,
    scope: Literal["all", "public"] = Query("all"),
):
    """Скачать свои данные файлом JSON. scope=all — всё, что о вас хранится; scope=public —
    только открытая часть (то, что видно всем)."""
    check("export", me.id)
    data = await build_export(db, me, scope)
    body = json.dumps(data, ensure_ascii=False, indent=2)
    filename = f"roost-{me.username}-{scope}.json"
    return Response(
        body,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/delete-account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(data: PasswordConfirm, me: CurrentUser, db: DB):
    """Удалить аккаунт со всеми записями, сообщениями и подписками. Необратимо."""
    _check_password(me, data.password)
    user_id = me.id
    receipt = await erasure.erase_user(db, me)
    await manager.drop_user(user_id)
    await erasure.drain(db)
    return Response(
        status_code=204,
        headers={"X-Erasure-Receipt": receipt.id, "Cache-Control": "no-store"},
    )


# ---------- Чёрный список ----------


@router.get("/blocks", response_model=list[UserPublic])
async def list_blocks(me: CurrentUser, db: DB):
    rows = await db.scalars(
        select(User)
        .join(Block, Block.blocked_id == User.id)
        .where(Block.blocker_id == me.id)
        .order_by(Block.created_at.desc())
    )
    return rows.all()


# ---------- Рекомендации ----------


@router.get("/recommendations/hidden", response_model=list[RecMuteOut])
async def list_hidden(me: CurrentUser, db: DB):
    """Кого я скрыл из рекомендаций."""
    rows = await db.execute(
        select(RecMute, User, Community)
        .outerjoin(User, User.id == RecMute.author_id)
        .outerjoin(Community, Community.id == RecMute.community_id)
        .where(RecMute.user_id == me.id)
        .order_by(RecMute.id.desc())
    )
    return [
        RecMuteOut(
            id=mute.id,
            author=UserPublic.model_validate(user) if user else None,
            community=CommunityBrief.model_validate(community) if community else None,
        )
        for mute, user, community in rows.all()
    ]


@router.post("/recommendations/hidden", status_code=status.HTTP_204_NO_CONTENT)
async def hide_from_recommendations(data: RecHideIn, me: CurrentUser, db: DB):
    """«Не показывать записи этого автора / сообщества» в рекомендациях."""
    author_id = community_id = None
    if data.username:
        author_id = await db.scalar(
            select(User.id).where(User.username == data.username.lower())
        )
        if author_id is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    elif data.slug:
        community_id = await db.scalar(
            select(Community.id).where(Community.slug == data.slug.lower())
        )
        if community_id is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Сообщество не найдено")
    else:
        raise HTTPException(422, "Укажите username или slug")

    exists = await db.scalar(
        select(func.count())
        .select_from(RecMute)
        .where(
            RecMute.user_id == me.id,
            RecMute.author_id.is_(author_id)
            if author_id is None
            else RecMute.author_id == author_id,
            RecMute.community_id.is_(community_id)
            if community_id is None
            else RecMute.community_id == community_id,
        )
    )
    if not exists:
        db.add(RecMute(user_id=me.id, author_id=author_id, community_id=community_id))
        await db.commit()


@router.delete(
    "/recommendations/hidden/{mute_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def unhide(mute_id: int, me: CurrentUser, db: DB):
    await db.execute(
        delete(RecMute).where(RecMute.id == mute_id, RecMute.user_id == me.id)
    )
    await db.commit()


@router.post("/recommendations/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_recommendations(me: CurrentUser, db: DB):
    """Начать рекомендации «с чистого листа»: забыть просмотры, «не интересно» и скрытых."""
    for model in (PostView, RecFeedback, RecMute):
        await db.execute(delete(model).where(model.user_id == me.id))
    await db.commit()


# ---------- «Близкие» ----------


@router.get("/close-friends", response_model=list[UserPublic])
async def list_close_friends(me: CurrentUser, db: DB):
    """Мой список «Близкие»: им видно то, что открыто «только близким»."""
    rows = await db.scalars(
        select(User)
        .join(CloseFriend, CloseFriend.friend_id == User.id)
        .where(CloseFriend.owner_id == me.id)
        .order_by(CloseFriend.created_at.desc())
    )
    return rows.all()


@router.put("/close-friends/{username}", status_code=status.HTTP_204_NO_CONTENT)
async def add_close_friend(username: str, me: CurrentUser, db: DB):
    friend = await db.scalar(select(User).where(User.username == username.lower()))
    if friend is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if friend.id == me.id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Себя добавлять не нужно — вам видно всё"
        )
    if await db.get(CloseFriend, (me.id, friend.id)) is None:
        db.add(CloseFriend(owner_id=me.id, friend_id=friend.id))
        await db.commit()


@router.delete("/close-friends/{username}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_close_friend(username: str, me: CurrentUser, db: DB):
    friend_id = await db.scalar(
        select(User.id).where(User.username == username.lower())
    )
    if friend_id is not None:
        await db.execute(
            delete(CloseFriend).where(
                CloseFriend.owner_id == me.id, CloseFriend.friend_id == friend_id
            )
        )
        await db.commit()


# ---------- Анкета ----------


@router.get("/profile-fields/schema", response_model=list[ProfileFieldDef])
async def profile_fields_schema():
    """Какие пункты есть в анкете (подписи, подсказки, длина)."""
    return [ProfileFieldDef(**f.__dict__) for f in FIELDS]


@router.get("/profile-fields", response_model=list[ProfileFieldOut])
async def get_profile_fields(me: CurrentUser, db: DB):
    """Моя анкета целиком, с уровнями доступа."""
    rows = (
        await db.scalars(select(ProfileField).where(ProfileField.user_id == me.id))
    ).all()
    rows = sorted((r for r in rows if r.key in BY_KEY), key=lambda r: ORDER[r.key])
    return [
        ProfileFieldOut(
            key=r.key, label=BY_KEY[r.key].label, value=r.value, visibility=r.visibility
        )
        for r in rows
    ]


@router.put("/profile-fields", response_model=list[ProfileFieldOut])
async def save_profile_fields(data: ProfileFieldsIn, me: CurrentUser, db: DB):
    """Сохранить анкету целиком. Пустое значение — пункт удаляется."""
    clean: dict[str, tuple[str, str]] = {}
    for item in data.fields:
        definition = BY_KEY.get(item.key)
        if definition is None:
            raise HTTPException(422, f"Неизвестный пункт анкеты: {item.key}")
        value = item.value.strip()
        if len(value) > definition.max_length:
            raise HTTPException(
                422,
                f"«{definition.label}»: не длиннее {definition.max_length} символов",
            )
        if value:
            clean[item.key] = (value, item.visibility)

    await db.execute(delete(ProfileField).where(ProfileField.user_id == me.id))
    for key, (value, visibility) in clean.items():
        db.add(ProfileField(user_id=me.id, key=key, value=value, visibility=visibility))
    await db.commit()
    return await get_profile_fields(me, db)


from pydantic import BaseModel, Field


class ProfileTimezoneIn(BaseModel):
    timezone: str | None = Field(default=None, max_length=64)


@router.put("/timezone", response_model=SettingsOut)
async def profile_timezone(data: ProfileTimezoneIn, db: DB, me: CurrentUser):
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    if data.timezone:
        try:
            ZoneInfo(data.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(422, "Неизвестный часовой пояс. Выберите его из списка")
    me.profile_timezone = data.timezone or None
    await db.commit()
    return me
