"""Секретные чаты: сквозное шифрование, как в Telegram.

Как это работает:
1. Каждое устройство (браузер) само создаёт пару ключей ECDH P-256. Закрытый ключ
   не покидает устройство (хранится в браузере и даже из него не извлекается),
   на сервер уходит только открытый — POST /secret/devices.
2. Секретный чат связывает ДВА устройства: того, кто начал, и первое устройство
   собеседника, на котором он откроет чат (POST /secret/chats/{id}/accept).
3. Оба устройства вычисляют общий ключ AES-256 из своего закрытого и чужого открытого
   ключа (ECDH + HKDF). Сервер этого ключа не знает и вычислить не может.
4. Сообщения шифруются на устройстве (AES-GCM), сервер хранит и пересылает только
   шифротекст (поле secret). Прочитать его не может ни сервер, ни владелец сайта.

На других устройствах этот чат не открывается — так же, как в Telegram.
"""
import base64

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app.deps import DB, MessengerUser
from app.models import Conversation, ConversationMember, E2EDevice, SecretChat, User, utcnow
from app.schemas import ConversationOut
from app.services.messenger import build_conversations, member_ids, notify_changed
from app.services.privacy import message_permission
from app.services.ratelimit import per_user

router = APIRouter(prefix="/secret", tags=["Секретные чаты"])

MAX_DEVICES = 20


class DeviceIn(BaseModel):
    public_key: str = Field(max_length=200)
    label: str = Field(default="", max_length=64)


class DeviceOut(BaseModel):
    id: int


class SecretChatCreate(BaseModel):
    username: str = Field(max_length=64)
    device_id: int


class AcceptIn(BaseModel):
    device_id: int


class SecretInfo(BaseModel):
    conversation_id: int
    initiator_id: int
    initiator_device_id: int
    initiator_key: str
    peer_id: int
    peer_device_id: int | None
    peer_key: str | None
    active: bool  # собеседник открыл чат — можно переписываться


def _check_key(key: str) -> str:
    try:
        raw = base64.b64decode(key, validate=True)
    except ValueError:
        raw = b""
    if len(raw) != 65 or raw[0] != 4:  # несжатая точка кривой P-256
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неверный ключ устройства")
    return key


async def _my_device(db: DB, me, device_id: int) -> E2EDevice:
    device = await db.get(E2EDevice, device_id)
    if device is None or device.user_id != me.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ключ этого устройства не найден — обновите страницу")
    return device


async def _info(db: DB, chat: SecretChat) -> SecretInfo:
    a = await db.get(E2EDevice, chat.initiator_device_id)
    b = await db.get(E2EDevice, chat.peer_device_id) if chat.peer_device_id else None
    return SecretInfo(
        conversation_id=chat.conversation_id,
        initiator_id=chat.initiator_id,
        initiator_device_id=chat.initiator_device_id,
        initiator_key=a.public_key,
        peer_id=chat.peer_id,
        peer_device_id=chat.peer_device_id,
        peer_key=b.public_key if b else None,
        active=b is not None,
    )


async def _chat_for(db: DB, me, conversation_id: int) -> SecretChat:
    chat = await db.get(SecretChat, conversation_id)
    if chat is None or me.id not in (chat.initiator_id, chat.peer_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Секретный чат не найден")
    return chat


@router.post("/devices", response_model=DeviceOut, status_code=status.HTTP_201_CREATED,
             dependencies=[per_user("secret_device")])
async def register_device(data: DeviceIn, me: MessengerUser, db: DB):
    """Открытый ключ этого устройства. Закрытый остаётся в браузере."""
    key = _check_key(data.public_key)
    existing = await db.scalar(select(E2EDevice).where(E2EDevice.user_id == me.id, E2EDevice.public_key == key))
    if existing:
        return DeviceOut(id=existing.id)
    count = await db.scalar(select(func.count()).select_from(E2EDevice).where(E2EDevice.user_id == me.id))
    if count >= MAX_DEVICES:
        # Самое старое устройство, на котором нет ни одного секретного чата, — забываем
        busy = select(SecretChat.initiator_device_id).union(
            select(SecretChat.peer_device_id).where(SecretChat.peer_device_id.is_not(None))
        )
        oldest = await db.scalar(
            select(E2EDevice)
            .where(E2EDevice.user_id == me.id, E2EDevice.id.not_in(busy))
            .order_by(E2EDevice.created_at)
            .limit(1)
        )
        if oldest is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Слишком много устройств с секретными чатами")
        await db.delete(oldest)
    device = E2EDevice(user_id=me.id, public_key=key, label=data.label.strip())
    db.add(device)
    await db.commit()
    return DeviceOut(id=device.id)


@router.post("/chats", response_model=ConversationOut, status_code=status.HTTP_201_CREATED,
             dependencies=[per_user("secret_chat")])
async def create_secret_chat(data: SecretChatCreate, me: MessengerUser, db: DB):
    device = await _my_device(db, me, data.device_id)
    peer = await db.scalar(select(User).where(User.username == data.username.lower().lstrip("@")))
    if peer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if peer.id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя начать секретный чат с самим собой")
    reason = await message_permission(db, me, peer)
    if reason:
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    conversation = Conversation(kind="secret", last_message_at=utcnow())
    db.add(conversation)
    await db.flush()
    db.add_all(
        [
            ConversationMember(conversation_id=conversation.id, user_id=me.id),
            ConversationMember(conversation_id=conversation.id, user_id=peer.id),
            SecretChat(
                conversation_id=conversation.id, initiator_id=me.id, initiator_device_id=device.id, peer_id=peer.id
            ),
        ]
    )
    await db.commit()
    await notify_changed([me.id, peer.id], conversation.id)
    return (await build_conversations(db, me.id, [conversation.id]))[0]


@router.get("/chats/{conversation_id}", response_model=SecretInfo)
async def secret_chat_info(conversation_id: int, me: MessengerUser, db: DB):
    """Открытые ключи обоих устройств — чтобы вычислить общий ключ на своём устройстве."""
    return await _info(db, await _chat_for(db, me, conversation_id))


@router.post("/chats/{conversation_id}/accept", response_model=SecretInfo)
async def accept_secret_chat(conversation_id: int, data: AcceptIn, me: MessengerUser, db: DB):
    """Собеседник открыл чат: привязываем его к этому устройству (один раз)."""
    chat = await _chat_for(db, me, conversation_id)
    if chat.peer_id != me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Принять чат может только собеседник")
    device = await _my_device(db, me, data.device_id)
    if chat.peer_device_id is None:
        chat.peer_device_id = device.id
        await db.commit()
        await notify_changed([chat.initiator_id, chat.peer_id], conversation_id)
    elif chat.peer_device_id != device.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот секретный чат открыт на другом вашем устройстве")
    return await _info(db, chat)


@router.delete("/chats/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_secret_chat(conversation_id: int, me: MessengerUser, db: DB):
    """Удалить секретный чат у обоих — как в Telegram."""
    await _chat_for(db, me, conversation_id)
    everyone = await member_ids(db, conversation_id)
    await db.execute(delete(Conversation).where(Conversation.id == conversation_id))
    await db.commit()
    await notify_changed(everyone, conversation_id)
