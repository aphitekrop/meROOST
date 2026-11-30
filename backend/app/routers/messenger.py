from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, UploadFile, status
from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.deps import DB, MessengerUser
from app.models import Conversation, ConversationMember, Media, Message, MessageReaction, SecretChat, User, message_media, utcnow
from app.realtime import manager
from app.routers.media import save_avatar
from app.models import Forum, Sticker
from app.schemas import (
    ChatMediaItem, ChatMediaPage, MediaOut, UserPublic,
    ConversationMemberOut,
    ConversationOut,
    ConversationSettings,
    DirectCreate,
    GroupCreate,
    GroupUpdate,
    MembersAdd,
    MessageCreate,
    MessageEdit,
    MessageOut,
    MessagePage,
    MessageReactionIn,
    ReadIn,
    RoleUpdate,
    UnreadOut,
)
from app.services import archive, storage
from app.services.media import claim_media
from app.services.privacy import message_permission
from app.services.roost import ROOST_USERNAME, ensure_roost_chat
from app.services import roost_assistant
from app.services.messenger import (
    ADMIN_ROLES,
    MESSAGE_LOAD,
    build_conversations,
    direct_key,
    ensure_saved,
    get_group_admin,
    get_member_or_404,
    member_ids,
    message_out,
    notify_changed,
    peer_out,
)
from app.services import gifs, mentions, notifications, push
from app.services import spam
from app.services.moderation import ensure_not_banned
from app.services.ratelimit import per_user

router = APIRouter(prefix="/conversations", tags=["Мессенджер"])


@router.get("", response_model=list[ConversationOut])
async def list_conversations(me: MessengerUser, db: DB):
    """Мои диалоги: первым — «Избранное», дальше по свежести. Пустые диалоги не показываем."""
    saved_id = await ensure_saved(db, me.id)
    roost_id = await ensure_roost_chat(db, me.id)
    rows = await db.scalars(
        select(Conversation.id)
        .join(ConversationMember, ConversationMember.conversation_id == Conversation.id)
        .where(ConversationMember.user_id == me.id, Conversation.last_message_at.is_not(None), Conversation.kind != "forum")
        .order_by(Conversation.last_message_at.desc())
        .limit(100)
    )
    ids = [roost_id, saved_id] + [i for i in rows.all() if i not in (saved_id, roost_id)]
    return await build_conversations(db, me.id, ids)


@router.get("/saved", response_model=ConversationOut)
async def saved_messages(me: MessengerUser, db: DB):
    """«Избранное» — чат с самим собой."""
    return (await build_conversations(db, me.id, [await ensure_saved(db, me.id)]))[0]


@router.get("/unread", response_model=UnreadOut)
async def unread_count(me: MessengerUser, db: DB):
    """Для значка в меню: сколько диалогов с непрочитанными сообщениями."""
    count = await db.scalar(
        select(func.count(func.distinct(Message.conversation_id)))
        .join(
            ConversationMember,
            (ConversationMember.conversation_id == Message.conversation_id)
            & (ConversationMember.user_id == me.id),
        )
        .where(
            Message.conversation_id.not_in(select(Conversation.id).where(Conversation.kind == "forum")),
            Message.sender_id != me.id,
            Message.id > ConversationMember.last_read_message_id,
            ConversationMember.muted.is_(False),  # тихие чаты в счётчик не входят
        )
    )
    return UnreadOut(conversations=count or 0)


@router.post("/direct", response_model=ConversationOut, dependencies=[per_user("new_chat")])
async def open_direct(data: DirectCreate, me: MessengerUser, db: DB):
    """Открыть личный диалог с пользователем (создаётся при первом обращении)."""
    peer = await db.scalar(select(User).where(User.username == data.username.lower()))
    if peer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if peer.username == ROOST_USERNAME:
        roost_cid = await ensure_roost_chat(db, me.id)
        return (await build_conversations(db, me.id, [roost_cid]))[0]
    if peer.id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя написать самому себе")

    key = direct_key(me.id, peer.id)
    conversation = await db.scalar(select(Conversation).where(Conversation.direct_key == key))
    if conversation is None:
        reason = await message_permission(db, me, peer)
        if reason:
            raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
        conversation = Conversation(kind="direct", direct_key=key)
        db.add(conversation)
        try:
            await db.flush()
            db.add_all(
                [
                    ConversationMember(conversation_id=conversation.id, user_id=me.id),
                    ConversationMember(conversation_id=conversation.id, user_id=peer.id),
                ]
            )
            await db.commit()
        except IntegrityError:
            # Собеседник открыл этот же диалог в ту же секунду — берём его
            await db.rollback()
            conversation = await db.scalar(
                select(Conversation).where(Conversation.direct_key == key)
            )
    return (await build_conversations(db, me.id, [conversation.id]))[0]


async def _users_by_usernames(db: DB, usernames: list[str]) -> list[User]:
    names = {u.strip().lower().lstrip("@") for u in usernames if u.strip()}
    if not names:
        return []
    users = list((await db.scalars(select(User).where(User.username.in_(names)))).all())
    missing = names - {u.username for u in users}
    if missing:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Не найдены пользователи: " + ", ".join(sorted(missing))
        )
    return users


@router.post(
    "/group", response_model=ConversationOut, status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("group")],
)
async def create_group(data: GroupCreate, me: MessengerUser, db: DB):
    """Создать групповой чат. Создатель — владелец."""
    ensure_not_banned(me)  # мягкий бан: группы — не личная переписка
    users = [u for u in await _users_by_usernames(db, data.usernames) if u.id != me.id]
    conversation = Conversation(kind="group", title=data.title.strip(), last_message_at=utcnow())
    db.add(conversation)
    await db.flush()
    db.add(ConversationMember(conversation_id=conversation.id, user_id=me.id, role="owner"))
    for user in users:
        db.add(ConversationMember(conversation_id=conversation.id, user_id=user.id, role="member"))
    await db.commit()
    await notify_changed([me.id, *(u.id for u in users)], conversation.id)
    return (await build_conversations(db, me.id, [conversation.id]))[0]


@router.get("/{conversation_id}", response_model=ConversationOut)
async def get_conversation(conversation_id: int, me: MessengerUser, db: DB):
    await get_member_or_404(db, conversation_id, me.id)
    return (await build_conversations(db, me.id, [conversation_id]))[0]


async def _message_reactions(db: DB, ids: list[int], viewer_id: int):
    counts = {id: {} for id in ids}
    selected = {}
    if ids:
        rows = await db.execute(
            select(MessageReaction.message_id, MessageReaction.reaction, func.count(),
                   func.count().filter(MessageReaction.user_id == viewer_id))
            .where(MessageReaction.message_id.in_(ids))
            .group_by(MessageReaction.message_id, MessageReaction.reaction)
        )
        for message_id, reaction, count, mine in rows:
            counts[message_id][reaction] = count
            if mine:
                selected[message_id] = reaction
    return counts, selected


@router.get("/{conversation_id}/media", response_model=ChatMediaPage)
async def chat_media(conversation_id: int, me: MessengerUser, db: DB,
                     before_id: Annotated[int | None, Query(ge=1)] = None,
                     before_message: Annotated[int | None, Query(ge=1)] = None):
    await get_member_or_404(db, conversation_id, me.id)
    stmt = (select(Media, Message.id, User)
            .join(message_media, message_media.c.media_id == Media.id)
            .join(Message, Message.id == message_media.c.message_id)
            .join(User, User.id == Message.sender_id)
            .where(Message.conversation_id == conversation_id, Media.kind.in_(["image", "video"]),
                   Media.status == "ready")
            .order_by(Message.id.desc(), Media.id.desc()).limit(41))
    if before_id is not None and before_message is not None:
        stmt = stmt.where(or_(Message.id < before_message, and_(Message.id == before_message, Media.id < before_id)))
    rows = (await db.execute(stmt)).all()
    return ChatMediaPage(
        items=[ChatMediaItem(**MediaOut.model_validate(media).model_dump(), message_id=message_id,
                            sender=UserPublic.model_validate(sender)) for media, message_id, sender in rows[:40]],
        next_before=(rows[39][1], rows[39][0].id) if len(rows) > 40 else None,
    )


@router.get("/{conversation_id}/messages", response_model=MessagePage)
async def list_messages(
    conversation_id: int,
    me: MessengerUser,
    db: DB,
    before_id: int | None = None,
    around_id: int | None = None,
    after_id: int | None = None,
    count: Annotated[int, Query(ge=1, le=100)] = 50,
):
    """По умолчанию последние сообщения, по курсору — страница истории."""
    await get_member_or_404(db, conversation_id, me.id)
    stmt = select(Message).where(Message.conversation_id == conversation_id).options(*MESSAGE_LOAD)
    older = stmt.order_by(Message.id.desc())
    newer = stmt.order_by(Message.id)
    next_before = next_after = None
    if around_id is not None:
        before_count = (count + 1) // 2
        before = list((await db.scalars(older.where(Message.id <= around_id).limit(before_count + 1))).all())
        if not before or before[0].id != around_id:
            raise HTTPException(404, "Сообщение не найдено")
        after_count = count - min(len(before), before_count)
        after = list((await db.scalars(newer.where(Message.id > around_id).limit(after_count + 1))).all())
        messages = before[:before_count][::-1] + after[:after_count]
        next_before = messages[0].id if len(before) > before_count else None
        next_after = messages[-1].id if len(after) > after_count else None
    elif after_id is not None:
        rows = list((await db.scalars(newer.where(Message.id > after_id).limit(count + 1))).all())
        messages = rows[:count]
        next_after = messages[-1].id if len(rows) > count else None
    else:
        if before_id is not None:
            older = older.where(Message.id < before_id)
        rows = list((await db.scalars(older.limit(count + 1))).all())
        messages = rows[:count][::-1]
        next_before = messages[0].id if len(rows) > count else None
    items = [message_out(m) for m in messages]
    counts, selected = await _message_reactions(db, [m.id for m in items], me.id)
    for item in items:
        item.reactions = counts[item.id]
        item.my_reaction = selected.get(item.id)
    return MessagePage(
        items=items,
        next_before=next_before,
        next_after=next_after,
    )


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("message_burst"), per_user("message")],
)
async def send_message(conversation_id: int, data: MessageCreate, me: MessengerUser, db: DB):
    member = await get_member_or_404(db, conversation_id, me.id)
    conversation = await db.get(Conversation, conversation_id)
    if conversation.kind in ("group", "forum"):
        ensure_not_banned(me)  # забаненный пишет только в личные и секретные чаты
    if conversation.kind == "roost":
        # Писать можно всегда: вне обращения помощник отвечает сам, в обращении отвечают люди
        if data.media_ids or data.gif is not None or data.sticker_id is not None or data.secret:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "В чат с Roost можно отправлять только текст")
    if conversation.kind in ("direct", "secret"):
        peer = await db.scalar(
            select(User)
            .join(ConversationMember, ConversationMember.user_id == User.id)
            .where(ConversationMember.conversation_id == conversation_id, User.id != me.id)
        )
        reason = await message_permission(db, me, peer) if peer else "Собеседник удалён"
        if reason:
            raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
        await spam.check_cold_messages(db, me, conversation_id)
    if conversation.kind != "saved":
        await spam.check_content(db, me, "message", data.text)
    if conversation.kind == "secret":
        # Только шифротекст: сервер не должен видеть ни текста, ни вложений
        if not data.secret or data.text.strip() or data.media_ids or data.gif is not None or data.sticker_id is not None:
            raise HTTPException(422, "В секретный чат отправляются только зашифрованные сообщения")
        chat = await db.get(SecretChat, conversation_id)
        if chat is None or chat.peer_device_id is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Собеседник ещё не открыл секретный чат")
    elif data.secret:
        raise HTTPException(422, "Зашифрованные сообщения — только в секретных чатах")
    media_ids = await claim_media(db, data.media_ids, me.id, allow_kinds=("video", "voice", "circle"))
    if conversation.kind == "direct" and media_ids:
        peer_member = await db.get(ConversationMember, (conversation_id, peer.id))
        if peer_member and (peer_member.block_voice or peer_member.block_circle):
            kinds = set(await db.scalars(select(Media.kind).where(Media.id.in_(media_ids))))
            if peer_member.block_voice and "voice" in kinds:
                raise HTTPException(403, "Собеседник отключил голосовые сообщения в этом чате")
            if peer_member.block_circle and "circle" in kinds:
                raise HTTPException(403, "Собеседник отключил видеокружочки в этом чате")
    text = data.text.strip()
    if not text and not media_ids and data.gif is None and data.sticker_id is None and not data.secret:
        raise HTTPException(422, "Сообщение не может быть пустым")

    if data.reply_to_id is not None and not await db.scalar(select(Message.id).where(
        Message.id == data.reply_to_id, Message.conversation_id == conversation_id
    )):
        raise HTTPException(404, "Сообщение для ответа не найдено")
    message = Message(conversation_id=conversation_id, sender_id=me.id, text=text,
                      secret_payload=data.secret, reply_to_id=data.reply_to_id)
    if data.sticker_id is not None:
        if text or media_ids or data.gif is not None:
            raise HTTPException(422, "Стикер отправляется отдельным сообщением")
        sticker = await db.get(Sticker, data.sticker_id)
        if sticker is None:
            raise HTTPException(404, "Стикер удалён")
        message.sticker_id = sticker.id
        message.sticker_pack_id = sticker.pack_id
    if data.gif is not None:
        message.gif_url, message.gif_width, message.gif_height = gifs.validate(
            data.gif.url, data.gif.width, data.gif.height
        )
    db.add(message)
    await db.flush()
    if media_ids:
        await db.execute(
            insert(message_media),
            [{"message_id": message.id, "media_id": m, "position": i} for i, m in enumerate(media_ids)],
        )
        # Видео и «кружочки» через 24 часа уйдут в архив (services/archive.py)
        await db.execute(
            update(Media)
            .where(Media.id.in_(media_ids), Media.kind.in_(("video", "circle")))
            .values(available_until=archive.now() + archive.LIFETIME)
        )
    await db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(last_message_at=message.created_at or utcnow())
    )
    member.last_read_message_id = message.id  # свои сообщения — прочитаны
    tagged = []
    if conversation.kind == "forum" and text:
        forum_id = await db.scalar(select(Forum.id).where(Forum.conversation_id == conversation_id))
        if forum_id is not None:
            tagged = await mentions.notify_mentions(db, me, text, forum_id=forum_id, message_id=message.id)
    await db.commit()
    await notifications.deliver(db, *tagged)

    message = await db.scalar(
        select(Message)
        .where(Message.id == message.id)
        .options(*MESSAGE_LOAD)
        .execution_options(populate_existing=True)
    )
    out = message_out(message)
    payload = out.model_dump(mode="json")
    # Всем участникам (включая другие вкладки отправителя). Флаг muted — чтобы
    # браузер не показывал всплывающее уведомление о тихом чате.
    rows = await db.execute(
        select(ConversationMember.user_id, ConversationMember.muted).where(
            ConversationMember.conversation_id == conversation_id
        )
    )
    members = rows.all()
    for user_id, muted in members:
        await manager.send_to_user(user_id, {"type": "message", "message": payload, "muted": muted or conversation.kind == "forum",
                                              "forum": conversation.kind == "forum"})
    if conversation.kind != "forum":
        await _push_message(db, conversation, me, message, [u for u, muted in members if u != me.id and not muted])
    if conversation.kind == "roost":
        if conversation.support_status == "open":
            from app.services.roost import notify_support
            await notify_support(db, me.id)
        await roost_assistant.after_user_message(db, conversation, me, text)
    return out


def media_label(message: Message) -> str:
    if not message.media:
        return ""
    kind = message.media[0].kind
    return {"voice": "🎤 Голосовое сообщение", "circle": "📹 Видеосообщение", "video": "🎬 Видео"}.get(kind, "📷 Фото")


async def _push_message(db: DB, conversation: Conversation, sender: User, message: Message, user_ids):
    """Push на телефон тем, у кого сайт сейчас закрыт (чаты «без звука» не беспокоят)."""
    if not user_ids:
        return
    rows = await db.execute(select(User.id, User.push_preview).where(User.id.in_(user_ids)))
    preview = {uid: on for uid, on in rows.all()}
    text = push.snippet(message.text) or media_label(message) or ("GIF" if message.gif_url else "Стикер" if message.sticker_id else "")
    if message.secret_payload:
        text = "🔒 Секретное сообщение"  # сервер не знает, что внутри
    group = conversation.kind == "group"
    common = {"url": f"/messages/{conversation.id}", "tag": f"conv-{conversation.id}", "event": "message"}
    push.send(
        [u for u, on in preview.items() if on],
        {**common, "preview": not bool(message.secret_payload), "avatar": getattr(sender, "avatar_url", None) if not message.secret_payload else None, "title": conversation.title if group else sender.display_name,
         "body": f"{sender.display_name}: {text}" if group else text},
    )
    # Кто скрыл текст в настройках — видит только «Новое сообщение»
    push.send(
        [u for u, on in preview.items() if not on],
        {**common, "title": "Новое сообщение", "body": "Откройте, чтобы прочитать"},
    )


@router.post("/{conversation_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(conversation_id: int, data: ReadIn, me: MessengerUser, db: DB):
    """Отметить диалог прочитанным до сообщения message_id включительно."""
    member = await get_member_or_404(db, conversation_id, me.id)
    message = await db.get(Message, data.message_id)
    if message is None or message.conversation_id != conversation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Сообщение не найдено")
    if data.message_id <= member.last_read_message_id:
        return  # уже прочитано — ничего не меняем и никого не тревожим

    member.last_read_message_id = data.message_id
    await db.commit()
    # Собеседник увидит двойные галочки, а мои другие вкладки — сбросят счётчик.
    # Если я скрыл отчёты о прочтении — знают только мои вкладки.
    await manager.send_to_users(
        await member_ids(db, conversation_id) if me.read_receipts else [me.id],
        {
            "type": "read",
            "conversation_id": conversation_id,
            "user_id": me.id,
            "last_read_message_id": data.message_id,
        },
    )


# ---------- Групповые чаты: настройки и участники ----------


@router.patch("/{conversation_id}", response_model=ConversationOut)
async def rename_group(conversation_id: int, data: GroupUpdate, me: MessengerUser, db: DB):
    conversation, _ = await get_group_admin(db, conversation_id, me.id)
    conversation.title = data.title.strip()
    await db.commit()
    await notify_changed(await member_ids(db, conversation_id), conversation_id)
    return (await build_conversations(db, me.id, [conversation_id]))[0]


@router.post("/{conversation_id}/avatar", response_model=ConversationOut)
async def upload_group_avatar(conversation_id: int, file: UploadFile, me: MessengerUser, db: DB):
    conversation, _ = await get_group_admin(db, conversation_id, me.id)
    old_url = conversation.avatar_url
    conversation.avatar_url = await save_avatar(file)
    await db.commit()
    await run_in_threadpool(storage.delete_by_url, old_url)
    await notify_changed(await member_ids(db, conversation_id), conversation_id)
    return (await build_conversations(db, me.id, [conversation_id]))[0]


@router.get("/{conversation_id}/members", response_model=list[ConversationMemberOut])
async def list_members(conversation_id: int, me: MessengerUser, db: DB):
    await get_member_or_404(db, conversation_id, me.id)
    rows = await db.execute(
        select(ConversationMember.role, User)
        .join(User, User.id == ConversationMember.user_id)
        .where(ConversationMember.conversation_id == conversation_id)
        .order_by(ConversationMember.joined_at)
    )
    order = {"owner": 0, "admin": 1, "member": 2}
    members = [ConversationMemberOut(user=peer_out(user), role=role) for role, user in rows.all()]
    members.sort(key=lambda m: order.get(m.role, 9))
    return members


@router.post("/{conversation_id}/members", response_model=ConversationOut)
async def add_members(conversation_id: int, data: MembersAdd, me: MessengerUser, db: DB):
    ensure_not_banned(me)
    await get_group_admin(db, conversation_id, me.id)
    existing = set(await member_ids(db, conversation_id))
    for user in await _users_by_usernames(db, data.usernames):
        if user.id not in existing:
            db.add(ConversationMember(conversation_id=conversation_id, user_id=user.id))
            existing.add(user.id)
    await db.commit()
    await notify_changed(existing, conversation_id)
    return (await build_conversations(db, me.id, [conversation_id]))[0]


@router.delete("/{conversation_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(conversation_id: int, user_id: int, me: MessengerUser, db: DB):
    """Исключить участника (админы) или выйти из чата (свой user_id)."""
    me_member = await get_member_or_404(db, conversation_id, me.id)
    conversation = await db.get(Conversation, conversation_id)
    if conversation.kind != "group":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Из личного диалога выйти нельзя")
    target = await db.get(ConversationMember, (conversation_id, user_id))
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Участник не найден")
    if user_id != me.id:
        if me_member.role not in ADMIN_ROLES:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Исключать могут только администраторы")
        if target.role == "owner" or (target.role == "admin" and me_member.role != "owner"):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостаточно прав")

    everyone = await member_ids(db, conversation_id)
    was_owner = target.role == "owner"
    await db.delete(target)
    await db.flush()
    if was_owner:
        # Владелец ушёл: права переходят самому «старому» админу, а если админов нет —
        # самому давнему участнику. Никого не осталось — чат удаляется.
        successor = await db.scalar(
            select(ConversationMember)
            .where(ConversationMember.conversation_id == conversation_id)
            .order_by(ConversationMember.role, ConversationMember.joined_at)  # "admin" < "member"
            .limit(1)
        )
        if successor is not None:
            successor.role = "owner"
        else:
            await db.delete(conversation)
    await db.commit()
    await notify_changed(everyone, conversation_id)


@router.put("/{conversation_id}/members/{user_id}/role", status_code=status.HTTP_204_NO_CONTENT)
async def set_member_role(
    conversation_id: int, user_id: int, data: RoleUpdate, me: MessengerUser, db: DB
):
    """Назначить или снять администратора чата — только владелец."""
    _, me_member = await get_group_admin(db, conversation_id, me.id)
    if me_member.role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Это может только владелец чата")
    target = await db.get(ConversationMember, (conversation_id, user_id))
    if target is None or target.role == "owner":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя изменить роль этого участника")
    target.role = data.role
    await db.commit()
    await notify_changed(await member_ids(db, conversation_id), conversation_id)


@router.put("/{conversation_id}/settings", response_model=ConversationOut)
async def conversation_settings(
    conversation_id: int, data: ConversationSettings, me: MessengerUser, db: DB
):
    """Личные настройки участника. Запреты действуют на входящие записи в личке."""
    member = await get_member_or_404(db, conversation_id, me.id)
    changes = data.model_dump(exclude_none=True)
    media_changed = "block_voice" in changes or "block_circle" in changes
    if media_changed:
        chat = await db.get(Conversation, conversation_id)
        if chat.kind != "direct":
            raise HTTPException(422, "Эти настройки доступны только в личном чате")
    for key, value in changes.items():
        setattr(member, key, value)
    await db.commit()
    event = {"type": "conversation", "conversation_id": conversation_id}
    if media_changed:
        await manager.send_to_users(await member_ids(db, conversation_id), event)
    else:
        await manager.send_to_user(me.id, event)
    return (await build_conversations(db, me.id, [conversation_id]))[0]


# ---------- Редактирование и закрепление ----------

EDIT_WINDOW = timedelta(hours=48)


async def _message_in(db: DB, conversation_id: int, message_id: int) -> Message:
    message = await db.scalar(
        select(Message).where(Message.id == message_id, Message.conversation_id == conversation_id).options(*MESSAGE_LOAD)
    )
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Сообщение не найдено")
    return message


async def _broadcast_update(db: DB, message: Message) -> MessageOut:
    message = await db.scalar(
        select(Message).where(Message.id == message.id).options(*MESSAGE_LOAD).execution_options(populate_existing=True)
    )
    out = message_out(message)
    await manager.send_to_users(
        await member_ids(db, message.conversation_id),
        {"type": "message_updated", "message": out.model_dump(mode="json")},
    )
    return out


@router.patch(
    "/{conversation_id}/messages/{message_id}", response_model=MessageOut, dependencies=[per_user("message_edit")]
)
async def edit_message(conversation_id: int, message_id: int, data: MessageEdit, me: MessengerUser, db: DB):
    """Исправить своё сообщение (в течение 48 часов). У всех появится пометка «изменено»."""
    await get_member_or_404(db, conversation_id, me.id)
    conversation = await db.get(Conversation, conversation_id)
    message = await _message_in(db, conversation_id, message_id)
    if message.sender_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Можно исправлять только свои сообщения")
    created = message.created_at if message.created_at.tzinfo else message.created_at.replace(tzinfo=timezone.utc)
    if conversation.kind != "saved" and datetime.now(timezone.utc) - created > EDIT_WINDOW:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Сообщения старше 48 часов исправить нельзя")
    previous_text = message.text
    if conversation.kind == "secret":
        if not data.secret or data.text.strip():
            raise HTTPException(422, "В секретном чате исправленный текст тоже должен быть зашифрован")
        message.secret_payload = data.secret
    else:
        if data.secret:
            raise HTTPException(422, "Зашифрованные сообщения — только в секретных чатах")
        text = data.text.strip()
        if not text and not message.media and not message.gif_url and not message.sticker_id:
            raise HTTPException(422, "Сообщение не может быть пустым")
        if text == message.text:
            return message_out(message)
        message.text = text
    message.edited_at = utcnow()
    tagged = []
    if conversation.kind == "forum":
        forum_id = await db.scalar(select(Forum.id).where(Forum.conversation_id == conversation_id))
        if forum_id is not None:
            tagged = await mentions.notify_mentions(
                db, me, message.text, forum_id=forum_id, message_id=message.id, previous=previous_text
            )
    await db.commit()
    await notifications.deliver(db, *tagged)
    return await _broadcast_update(db, message)


@router.put("/{conversation_id}/messages/{message_id}/reaction")
async def react_to_message(conversation_id: int, message_id: int, data: MessageReactionIn, me: MessengerUser, db: DB):
    await get_member_or_404(db, conversation_id, me.id)
    message = await _message_in(db, conversation_id, message_id)
    if message.secret_payload:
        raise HTTPException(403, "Для секретных сообщений реакции недоступны")
    if data.reaction is None:
        await db.execute(delete(MessageReaction).where(
            MessageReaction.message_id == message_id, MessageReaction.user_id == me.id
        ))
    else:
        if db.get_bind().dialect.name == "sqlite":
            from sqlalchemy.dialects.sqlite import insert
        else:
            from sqlalchemy.dialects.postgresql import insert
        stmt = insert(MessageReaction).values(message_id=message_id, user_id=me.id, reaction=data.reaction)
        await db.execute(stmt.on_conflict_do_update(index_elements=["message_id", "user_id"],
                                                   set_={"reaction": data.reaction}))
    await db.commit()
    counts, selected = await _message_reactions(db, [message_id], me.id)
    result = {"conversation_id": conversation_id, "message_id": message_id, "reactions": counts[message_id],
              "actor_id": me.id, "reaction": selected.get(message_id)}
    await manager.send_to_users(await member_ids(db, conversation_id), {"type": "message_reaction", **result})
    return result


@router.delete("/{conversation_id}/messages/{message_id}", status_code=204)
async def remove_message(conversation_id: int, message_id: int, me: MessengerUser, db: DB):
    await get_member_or_404(db, conversation_id, me.id)
    message = await _message_in(db, conversation_id, message_id)
    if message.sender_id != me.id:
        raise HTTPException(403, "Можно удалять только свои сообщения")
    # The send path updates the same row. Lock it before recomputing the preview.
    await db.execute(update(Conversation).where(Conversation.id == conversation_id)
                     .values(id=Conversation.id))
    conversation = await db.get(Conversation, conversation_id)
    paths = [(media.path, media.poster_path) for media in message.media]
    for media in message.media:
        await db.delete(media)
    await db.delete(message)
    await db.flush()
    conversation.last_message_at = await db.scalar(
        select(Message.created_at).where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc()).limit(1)
    ) or conversation.created_at
    await db.commit()
    await manager.send_to_users(await member_ids(db, conversation_id), {
        "type": "message_deleted", "conversation_id": conversation_id,
        "message_id": message_id, "forum": conversation.kind == "forum",
    })
    for path, poster_path in paths:
        await run_in_threadpool(storage.delete_rel, path)
        await run_in_threadpool(storage.delete_rel, poster_path)


async def _pin(db: DB, conversation_id: int, message_id: int, me, pinned: bool) -> MessageOut:
    member = await get_member_or_404(db, conversation_id, me.id)
    conversation = await db.get(Conversation, conversation_id)
    if conversation.kind in ("group", "forum") and member.role not in ADMIN_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "В группе закреплять могут только администраторы")
    message = await _message_in(db, conversation_id, message_id)
    message.pinned_at = utcnow() if pinned else None
    await db.commit()
    out = await _broadcast_update(db, message)
    await notify_changed(await member_ids(db, conversation_id), conversation_id)
    return out


@router.put("/{conversation_id}/messages/{message_id}/pin", response_model=MessageOut)
async def pin_message(conversation_id: int, message_id: int, me: MessengerUser, db: DB):
    """Закрепить сообщение — его увидят наверху чата все участники."""
    return await _pin(db, conversation_id, message_id, me, True)


@router.delete("/{conversation_id}/messages/{message_id}/pin", response_model=MessageOut)
async def unpin_message(conversation_id: int, message_id: int, me: MessengerUser, db: DB):
    return await _pin(db, conversation_id, message_id, me, False)


@router.get("/{conversation_id}/pins", response_model=list[MessageOut])
async def pinned_messages(conversation_id: int, me: MessengerUser, db: DB):
    """Все закреплённые сообщения, от последнего закреплённого к первому."""
    await get_member_or_404(db, conversation_id, me.id)
    rows = await db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.pinned_at.is_not(None))
        .options(*MESSAGE_LOAD)
        .order_by(Message.pinned_at.desc())
        .limit(100)
    )
    return [message_out(m) for m in rows.all()]
