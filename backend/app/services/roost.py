"""Чат с Roost: служебный пользователь, личный чат с ним и обращения в поддержку.

Roost — обычная запись в таблице users (войти нельзя: пароля нет), поэтому
чат с ним — обычный диалог kind="roost" с двумя участниками.

Приватность: по умолчанию переписку в чате с Roost не видит никто, кроме самого
человека. Когда он зовёт поддержку, открывается «обращение»: модераторы видят
только сообщения, написанные после этого (id больше support_from_message_id),
и только пока обращение открыто.
"""
import logging
import shutil
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import engine
from app.models import Conversation, ConversationMember, Message, User, utcnow
from app.realtime import manager
from app.services import push, storage
from app.services.messenger import MESSAGE_LOAD, message_out, notify_changed

log = logging.getLogger("uvicorn.error")

ROOST_USERNAME = "roost"
# На такой адрес нельзя получить код, поэтому зарегистрироваться «под Roost» невозможно
ROOST_EMAIL = "roost@roost.invalid"
ROOST_AVATAR = "/files/roost-logo.png"
_LOGO_SOURCES = [
    Path(__file__).resolve().parents[3] / "frontend" / "public" / "icons" / "icon-192.png",
    Path(__file__).resolve().parents[3] / "frontend" / "dist" / "icons" / "icon-192.png",
]


def install_logo() -> None:
    """Кладём логотип в папку загрузок: оттуда он открывается как обычная аватарка (/files/...)."""
    try:
        source = next((p for p in _LOGO_SOURCES if p.exists()), None)
        if source is None:
            log.warning("Логотип Roost не найден: %s", _LOGO_SOURCES[0])
            return
        target = storage.media_root() / "roost-logo.png"
        if not target.exists() or target.stat().st_size != source.stat().st_size:
            shutil.copyfile(source, target)
    except Exception:
        log.exception("Не удалось положить логотип Roost")
WELCOME = (
    "Привет! Я Roost, служебный помощник сети. Здесь вы будете узнавать "
    "о новых обновлениях и ставить напоминания: напишите «/напомни через 30 минут …» или нажмите ⏰."
)
SUPPORT_OPENED = (
    "Вы на связи с поддержкой. Опишите вопрос: модераторы увидят сообщения, "
    "написанные с этого момента, и ответят прямо здесь."
)
SUPPORT_CLOSED_BY_USER = "Обращение завершено. Если понадобится помощь, позовите поддержку снова."
SUPPORT_CLOSED_BY_STAFF = "Обращение закрыто. Если останутся вопросы, позовите поддержку снова."


def roost_key(user_id: int) -> str:
    return f"roost:{user_id}"


async def roost_user(db: AsyncSession) -> User:
    """Служебный пользователь Roost (создаётся при первом обращении)."""
    user = await db.scalar(select(User).where(User.email == ROOST_EMAIL))
    if user is not None:
        return user
    if await db.scalar(select(User.id).where(User.username == ROOST_USERNAME)):
        raise RuntimeError("Имя «roost» уже занято обычным пользователем")
    user = User(
        username=ROOST_USERNAME,
        email=ROOST_EMAIL,
        password_hash="",
        display_name="Roost",
        bio="Официальный помощник сети.",
        avatar_url=ROOST_AVATAR,
        email_verified=True,
        searchable=False,
        show_online=False,
        read_receipts=False,
        messages_from="nobody",
        comments_from="nobody",
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:  # два запроса создали Roost одновременно
        await db.rollback()
        return await db.scalar(select(User).where(User.email == ROOST_EMAIL))
    await db.refresh(user)
    return user


async def ensure_roost_chat(db: AsyncSession, user_id: int) -> int:
    """Личный чат пользователя с Roost: создаётся один раз, с приветствием. Возвращает id диалога."""
    key = roost_key(user_id)
    cid = await db.scalar(select(Conversation.id).where(Conversation.direct_key == key))
    if cid is not None:
        return cid
    roost = await roost_user(db)
    roost_id = roost.id
    conversation = Conversation(kind="roost", direct_key=key, last_message_at=utcnow())
    db.add(conversation)
    try:
        await db.flush()
        cid = conversation.id
        db.add_all(
            [
                ConversationMember(conversation_id=cid, user_id=user_id, role="member"),
                ConversationMember(conversation_id=cid, user_id=roost_id, role="owner"),
            ]
        )
        db.add(Message(conversation_id=cid, sender_id=roost_id, text=WELCOME))
        await db.commit()
        return cid
    except IntegrityError:  # чат создали в ту же секунду
        await db.rollback()
        return await db.scalar(select(Conversation.id).where(Conversation.direct_key == key))


async def ensure_roost_for_all() -> None:
    """При запуске сервера: чат с Roost для всех существующих аккаунтов (повтор ничего не дублирует)."""
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db:
            roost = await roost_user(db)
            roost_id = roost.id
            install_logo()
            if roost.avatar_url != ROOST_AVATAR:
                roost.avatar_url = ROOST_AVATAR
                await db.commit()
            ids = (await db.scalars(select(User.id).where(User.id != roost_id))).all()
            for uid in ids:
                await ensure_roost_chat(db, uid)
    except Exception:
        log.exception("Не удалось создать чаты с Roost")


# ---------------------------------------------------------------- сообщения
async def _chat_user_id(db: AsyncSession, conversation_id: int, roost_id: int) -> int | None:
    return await db.scalar(
        select(ConversationMember.user_id).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id != roost_id,
        )
    )


async def send_roost_message(
    db: AsyncSession, conversation_id: int, text: str, *, notify_user_push: bool = True
) -> Message | None:
    """Сообщение от имени Roost: сохраняем, доставляем по WebSocket и, если сайт закрыт, push-ом."""
    roost_id = (await roost_user(db)).id
    user_id = await _chat_user_id(db, conversation_id, roost_id)
    if user_id is None:
        return None
    message = Message(conversation_id=conversation_id, sender_id=roost_id, text=text)
    db.add(message)
    await db.flush()
    message_id = message.id
    await db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(last_message_at=message.created_at or utcnow())
    )
    await db.commit()
    message = await db.scalar(
        select(Message)
        .where(Message.id == message_id)
        .options(*MESSAGE_LOAD)
        .execution_options(populate_existing=True)
    )
    muted = bool(
        await db.scalar(
            select(ConversationMember.muted).where(
                ConversationMember.conversation_id == conversation_id,
                ConversationMember.user_id == user_id,
            )
        )
    )
    await manager.send_to_user(
        user_id,
        {"type": "message", "message": message_out(message).model_dump(mode="json"), "muted": muted},
    )
    if notify_user_push and not muted:
        show_text = await db.scalar(select(User.push_preview).where(User.id == user_id))
        payload = {"url": f"/messages/{conversation_id}", "tag": f"conv-{conversation_id}", "event": "message"}
        if show_text:
            payload.update(title="Roost", body=push.snippet(text), preview=True)
        else:
            payload.update(title="Новое сообщение", body="Откройте, чтобы прочитать")
        push.send([user_id], payload)
    return message


# ---------------------------------------------------------------- поддержка
async def staff_ids(db: AsyncSession) -> list[int]:
    rows = await db.scalars(select(User.id).where(User.role.in_(("moderator", "admin"))))
    return list(rows.all())


async def open_ticket(db: AsyncSession, user_id: int) -> int:
    """Человек зовёт поддержку. Всё, что было в чате раньше, модераторам не видно."""
    cid = await ensure_roost_chat(db, user_id)
    conv = await db.get(Conversation, cid)
    if conv.support_status == "open":
        return cid
    last_id = await db.scalar(select(func.max(Message.id)).where(Message.conversation_id == cid)) or 0
    conv.support_status = "open"
    conv.support_opened_at = utcnow()
    conv.support_from_message_id = last_id
    await db.commit()
    await send_roost_message(db, cid, SUPPORT_OPENED, notify_user_push=False)
    await notify_changed([user_id], cid)
    await notify_support(db, user_id)
    return cid


async def close_ticket(db: AsyncSession, conversation_id: int, *, by_staff: bool) -> bool:
    """Закрыть обращение. После этого модераторы переписку не видят."""
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.kind != "roost" or conv.support_status != "open":
        return False
    conv.support_status = "closed"
    await db.commit()
    text = SUPPORT_CLOSED_BY_STAFF if by_staff else SUPPORT_CLOSED_BY_USER
    await send_roost_message(db, conversation_id, text, notify_user_push=by_staff)
    roost_id = (await roost_user(db)).id
    user_id = await _chat_user_id(db, conversation_id, roost_id)
    if user_id is not None:
        await notify_changed([user_id], conversation_id)
    await manager.send_to_users(await staff_ids(db), {"type":"moderation"})
    return True


async def broadcast(db: AsyncSession, text: str) -> int:
    """Сообщение от Roost всем пользователям. Возвращает, скольким отправлено."""
    roost_id = (await roost_user(db)).id
    ids = (await db.scalars(select(User.id).where(User.id != roost_id))).all()
    for uid in list(ids):
        cid = await ensure_roost_chat(db, uid)
        await send_roost_message(db, cid, text)
    return len(ids)


async def notify_support(db, actor_id):
    """Persistent staff alert plus realtime/push; no ticket text in notifications."""
    try:
        from app.services import notifications
        items = []
        for user_id in await staff_ids(db):
            await notifications.withdraw(db, user_id=user_id, actor_id=actor_id, type="support")
            items.append(await notifications.notify(db, user_id=user_id, actor_id=actor_id, type="support"))
        await db.commit()
        await notifications.deliver(db, *items)
        await manager.send_to_users(await staff_ids(db), {"type": "moderation"})
    except Exception:
        await db.rollback()
        log.exception("Не удалось доставить уведомление поддержки")
