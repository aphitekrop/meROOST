"""Общая логика мессенджера: участники, права, сборка ответа API."""
from collections import defaultdict

from fastapi import HTTPException, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Block, Conversation, ConversationMember, Follow, Message, SecretChat, User, utcnow
from app.realtime import manager
from app.services.privacy import not_blocked_with
from app.schemas import ConversationOut, MediaOut, MessageOut, MessageQuote, Peer, UserPublic

MESSAGE_LOAD = (
    selectinload(Message.media), selectinload(Message.sender),
    selectinload(Message.reply_to).selectinload(Message.sender),
    selectinload(Message.reply_to).selectinload(Message.media),
)
ADMIN_ROLES = ("owner", "admin")
SAVED_TITLE = "Избранное"


def saved_key(user_id: int) -> str:
    return f"saved:{user_id}"


async def ensure_saved(db: AsyncSession, user_id: int) -> int:
    """«Избранное» — чат с самим собой. Есть у каждого; создаётся при первом заходе в сообщения."""
    key = saved_key(user_id)
    cid = await db.scalar(select(Conversation.id).where(Conversation.direct_key == key))
    if cid is not None:
        return cid
    conversation = Conversation(kind="saved", direct_key=key, last_message_at=utcnow())
    db.add(conversation)
    try:
        await db.flush()
        db.add(ConversationMember(conversation_id=conversation.id, user_id=user_id, role="owner"))
        await db.commit()
        return conversation.id
    except IntegrityError:  # открыли сразу в двух вкладках
        await db.rollback()
        return await db.scalar(select(Conversation.id).where(Conversation.direct_key == key))


def direct_key(a: int, b: int) -> str:
    return f"{min(a, b)}:{max(a, b)}"


async def get_member_or_404(db: AsyncSession, conversation_id: int, user_id: int) -> ConversationMember:
    """Чужой диалог — 404, а не 403: незачем подтверждать, что такой диалог существует."""
    member = await db.get(ConversationMember, (conversation_id, user_id))
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Диалог не найден")
    return member


async def get_group_admin(
    db: AsyncSession, conversation_id: int, user_id: int
) -> tuple[Conversation, ConversationMember]:
    """Для действий, которые в групповом чате доступны только владельцу и админам."""
    member = await get_member_or_404(db, conversation_id, user_id)
    conversation = await db.get(Conversation, conversation_id)
    if conversation.kind != "group":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Это доступно только в групповых чатах")
    if member.role not in ADMIN_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Это могут только администраторы чата")
    return conversation, member


async def member_ids(db: AsyncSession, conversation_id: int) -> list[int]:
    rows = await db.scalars(
        select(ConversationMember.user_id).where(
            ConversationMember.conversation_id == conversation_id
        )
    )
    return list(rows.all())


async def contact_ids(db: AsyncSession, user_id: int) -> set[int]:
    """Все, с кем у пользователя есть общий диалог, — им показываем его статус «в сети»."""
    my_conversations = select(ConversationMember.conversation_id).where(
        ConversationMember.user_id == user_id
    )
    rows = await db.scalars(
        select(ConversationMember.user_id)
        .where(
            ConversationMember.conversation_id.in_(my_conversations),
            ConversationMember.user_id != user_id,
            not_blocked_with(user_id, ConversationMember.user_id),
        )
        .distinct()
    )
    return set(rows.all())


async def notify_changed(user_ids, conversation_id: int) -> None:
    """Сообщить клиентам, что диалог изменился (название, состав) — пусть перезагрузят."""
    await manager.send_to_users(
        user_ids, {"type": "conversation", "conversation_id": conversation_id}
    )


def message_out(m: Message) -> MessageOut:
    quoted = m.reply_to
    reply = None
    if quoted:
        preview = quoted.text[:140] or (
            "Секретное сообщение" if quoted.secret_payload else
            "Медиа" if quoted.media else "Стикер" if quoted.sticker_id else "GIF" if quoted.gif else "Сообщение"
        )
        reply = MessageQuote(id=quoted.id, sender=UserPublic.model_validate(quoted.sender), preview=preview)
    return MessageOut(
        reply_to=reply,
        id=m.id,
        conversation_id=m.conversation_id,
        sender_id=m.sender_id,
        sender=UserPublic.model_validate(m.sender) if m.sender else None,
        text=m.text,
        created_at=m.created_at,
        media=[MediaOut.model_validate(x) for x in m.media],
        gif=m.gif,
        sticker_id=m.sticker_id,
        sticker_pack_id=m.sticker_pack_id,
        secret=m.secret_payload,
        edited_at=m.edited_at,
        pinned_at=m.pinned_at,
    )


def peer_out(user: User) -> Peer:
    # «В сети» и «был(а)…» видны, только если человек не скрыл их в настройках
    visible = user.show_online
    return Peer(
        **UserPublic.model_validate(user).model_dump(),
        online=visible and manager.is_online(user.id),
        last_seen_at=user.last_seen_at if visible else None,
    )


def direct_can_send(me_id: int, peer: User, blocked: set[int], peer_follows_me: set[int]) -> bool:
    """Можно ли писать собеседнику — без лишних запросов (данные собраны заранее)."""
    if peer.id in blocked or peer.messages_from == "nobody":
        return False
    if peer.messages_from == "following":
        return peer.id in peer_follows_me
    return True


def _my_secret_device(chat, me_id: int) -> int | None:
    if chat is None:
        return None
    return chat.initiator_device_id if chat.initiator_id == me_id else chat.peer_device_id


async def build_conversations(
    db: AsyncSession, me_id: int, conversation_ids: list[int]
) -> list[ConversationOut]:
    """Собирает карточки диалогов несколькими запросами на все диалоги сразу
    (а не по несколько запросов на каждый диалог)."""
    if not conversation_ids:
        return []

    conversations = {
        c.id: c
        for c in (
            await db.scalars(select(Conversation).where(Conversation.id.in_(conversation_ids)))
        ).all()
    }

    # 1. Все участники этих диалогов
    rows = await db.execute(
        select(ConversationMember, User)
        .join(User, User.id == ConversationMember.user_id)
        .where(ConversationMember.conversation_id.in_(conversation_ids))
    )
    members: dict[int, list[tuple[ConversationMember, User]]] = defaultdict(list)
    for member, user in rows.all():
        members[member.conversation_id].append((member, user))

    # 2. Последнее сообщение каждого диалога
    last_ids = (
        select(func.max(Message.id))
        .where(Message.conversation_id.in_(conversation_ids))
        .group_by(Message.conversation_id)
    )
    last_messages = await db.scalars(
        select(Message).where(Message.id.in_(last_ids)).options(*MESSAGE_LOAD)
    )
    last_by_conversation = {m.conversation_id: m for m in last_messages.all()}

    # Закреплённые: самое свежее закреплённое и сколько всего
    pinned_rows = (
        await db.scalars(
            select(Message)
            .where(Message.conversation_id.in_(conversation_ids), Message.pinned_at.is_not(None))
            .options(*MESSAGE_LOAD)
            .order_by(Message.pinned_at.desc())
        )
    ).all()
    pinned_top: dict[int, Message] = {}
    pinned_count: dict[int, int] = defaultdict(int)
    for m in pinned_rows:
        pinned_top.setdefault(m.conversation_id, m)
        pinned_count[m.conversation_id] += 1

    # Секретные чаты: какое из моих устройств в них участвует
    secret = {
        c.conversation_id: c
        for c in (
            await db.scalars(select(SecretChat).where(SecretChat.conversation_id.in_(conversation_ids)))
        ).all()
    }

    # 3. Сколько непрочитанных: чужие сообщения новее моей отметки «прочитано»
    unread_rows = await db.execute(
        select(Message.conversation_id, func.count())
        .join(
            ConversationMember,
            and_(
                ConversationMember.conversation_id == Message.conversation_id,
                ConversationMember.user_id == me_id,
            ),
        )
        .where(
            Message.conversation_id.in_(conversation_ids),
            Message.sender_id != me_id,
            Message.id > ConversationMember.last_read_message_id,
        )
        .group_by(Message.conversation_id)
    )
    unread = dict(unread_rows.all())

    # Для «можно ли писать» в личных диалогах: блокировки и кто из собеседников на меня подписан
    me_user = await db.get(User, me_id)
    peer_ids = {u.id for rows_ in members.values() for _, u in rows_ if u.id != me_id}
    blocked: set[int] = set()
    peer_follows_me: set[int] = set()
    if peer_ids:
        rows = await db.execute(
            select(Block.blocker_id, Block.blocked_id).where(
                ((Block.blocker_id == me_id) & Block.blocked_id.in_(peer_ids))
                | ((Block.blocked_id == me_id) & Block.blocker_id.in_(peer_ids))
            )
        )
        for blocker, blocked_id in rows.all():
            blocked.add(blocked_id if blocker == me_id else blocker)
        rows = await db.scalars(
            select(Follow.follower_id).where(
                Follow.followee_id == me_id, Follow.follower_id.in_(peer_ids)
            )
        )
        peer_follows_me = set(rows.all())

    result = []
    for cid in conversation_ids:
        conversation = conversations.get(cid)
        everyone = members.get(cid, [])
        mine = next((m for m, u in everyone if m.user_id == me_id), None)
        if conversation is None or mine is None:
            continue
        others = [(m, u) for m, u in everyone if m.user_id != me_id]
        is_group = conversation.kind in ("group", "forum")
        is_saved = conversation.kind == "saved"
        is_roost = conversation.kind == "roost"
        if not is_group and not is_saved and not others:
            continue
        last = last_by_conversation.get(cid)
        result.append(
            ConversationOut(
                id=cid,
                kind=conversation.kind,
                peer=None if is_group or is_saved else peer_out(others[0][1]),
                title=SAVED_TITLE if is_saved else conversation.title,
                avatar_url=conversation.avatar_url,
                members_count=len(everyone),
                my_role=mine.role,
                last_message=message_out(last) if last else None,
                unread_count=unread.get(cid, 0),
                # Для галочек «прочитано»: дальше всех прочитавший из остальных — среди тех,
                # кто не скрыл отчёты о прочтении. Кто скрыл свои — не видит и чужие.
                peer_last_read_message_id=0
                if not me_user.read_receipts
                else max((m.last_read_message_id for m, u in others if u.read_receipts), default=0),
                muted=mine.muted,
                block_voice=mine.block_voice,
                block_circle=mine.block_circle,
                can_send_voice=conversation.kind != "direct" or not others[0][0].block_voice,
                can_send_circle=conversation.kind != "direct" or not others[0][0].block_circle,
                can_send=True
                    if is_roost
                    else (is_group or is_saved or direct_can_send(me_id, others[0][1], blocked, peer_follows_me)),
                pinned=message_out(pinned_top[cid]) if cid in pinned_top else None,
                pinned_count=pinned_count.get(cid, 0),
                support_status=conversation.support_status if is_roost else "closed",
                can_pin=not is_group or mine.role in ADMIN_ROLES,
                secret_device_id=_my_secret_device(secret.get(cid), me_id),
                secret_active=bool(secret.get(cid) and secret[cid].peer_device_id),
            )
        )
    return result
