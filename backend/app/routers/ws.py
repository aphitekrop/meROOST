"""WebSocket: постоянное соединение браузера с сервером для событий в реальном времени.

Протокол (JSON-сообщения):

Клиент → сервер
  {"type": "auth", "token": "..."}           — первым сообщением, иначе соединение закроется
  {"type": "typing", "conversation_id": 5}   — «я печатаю» (клиент шлёт не чаще раза в 3 с)
  {"type": "ping"}                           — проверка связи

Сервер → клиент
  {"type": "ready"}                                        — вход подтверждён
  {"type": "message", "message": {...}}                    — новое сообщение
  {"type": "read", "conversation_id", "user_id", "last_read_message_id"}
  {"type": "typing", "conversation_id", "user_id"}
  {"type": "presence", "user_id", "online", "last_seen_at"}
  {"type": "pong"}

Почему токен не в адресе (/ws?token=...): адреса попадают в логи сервера,
а с токеном из лога можно войти в чужой аккаунт.
"""
import asyncio
import json

from anyio import CancelScope
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select, update

from app.db import SessionLocal
from app.models import User, utcnow
from app.realtime import log, manager
from app.deps import user_from_token
from app.services.activity import client_kind
from app.services.messenger import contact_ids, member_ids

router = APIRouter()

AUTH_TIMEOUT_SECONDS = 10


async def _authenticate(ws: WebSocket) -> User | None:
    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=AUTH_TIMEOUT_SECONDS)
        data = json.loads(raw)
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("type") != "auth":
        return None
    ws.scope["roost_client"] = client_kind(data.get("client"))
    async with SessionLocal() as db:
        return await user_from_token(db, str(data.get("token", "")), allow_banned=True, client=ws.scope["roost_client"])


async def _broadcast_presence(user_id: int, online: bool, last_seen_at=None) -> None:
    async with SessionLocal() as db:
        # Настройку могли изменить уже после открытия соединения.
        if not await db.scalar(select(User.show_online).where(User.id == user_id)):
            return
        contacts = await contact_ids(db, user_id)
    await manager.send_to_users(
        contacts,
        {
            "type": "presence",
            "user_id": user_id,
            "online": online,
            "last_seen_at": last_seen_at.isoformat() if last_seen_at else None,
        },
    )


async def _handle_typing(user_id: int, data: dict) -> None:
    try:
        conversation_id = int(data.get("conversation_id"))
    except (TypeError, ValueError):
        return
    async with SessionLocal() as db:
        members = await member_ids(db, conversation_id)
    if user_id not in members:
        return  # нельзя «печатать» в чужой диалог
    await manager.send_to_users(
        [m for m in members if m != user_id],
        {"type": "typing", "conversation_id": conversation_id, "user_id": user_id},
    )


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    user = await _authenticate(ws)
    if user is None:
        await ws.send_json({"type": "error", "detail": "Нужно войти в аккаунт"})
        await ws.close(code=4401)
        return

    user_id = user.id
    hidden = not user.show_online  # скрыл «в сети» в настройках — никому не сообщаем
    if manager.connect(user_id, ws, ws.scope.get("roost_client", "unknown")) and not hidden:
        await _broadcast_presence(user_id, online=True)
    await ws.send_json({"type": "ready"})

    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(data, dict):
                continue
            kind = data.get("type")
            if kind == "ping":
                await ws.send_json({"type": "pong"})
            elif kind == "typing":
                await _handle_typing(user_id, data)
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("Ошибка в WebSocket-соединении пользователя %s", user_id)
    finally:
        with CancelScope(shield=True):
            if manager.disconnect(user_id, ws) or not manager.is_online(user_id):
                # Закрыта последняя вкладка — человек вышел из сети
                now = utcnow()
                async with SessionLocal() as db:
                    await db.execute(update(User).where(User.id == user_id).values(last_seen_at=now))
                    await db.commit()
                if not hidden:
                    await _broadcast_presence(user_id, online=False, last_seen_at=now)
