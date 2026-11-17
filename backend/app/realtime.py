"""Кто сейчас в сети и как доставить ему событие.

У пользователя может быть открыто несколько вкладок или устройств,
поэтому храним набор соединений на каждого. Пользователь «в сети»,
пока открыто хотя бы одно.

Важно: всё хранится в памяти одного процесса. Для одного сервера этого
достаточно. Когда серверов станет несколько, события между ними нужно
будет пересылать через Redis (pub/sub) — интерфейс этого класса не изменится.
"""
import logging
from collections import defaultdict
from collections.abc import Iterable

from fastapi import WebSocket

log = logging.getLogger("uvicorn.error")


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)

    def is_online(self, user_id: int) -> bool:
        return bool(self._connections.get(user_id))

    def connect(self, user_id: int, ws: WebSocket) -> bool:
        """Регистрирует соединение. True — если это первое (человек только что появился в сети)."""
        first = not self.is_online(user_id)
        self._connections[user_id].add(ws)
        return first

    def disconnect(self, user_id: int, ws: WebSocket) -> bool:
        """Убирает соединение. True — если оно было последним (человек ушёл из сети)."""
        conns = self._connections.get(user_id)
        if not conns:
            return False
        conns.discard(ws)
        if conns:
            return False
        del self._connections[user_id]
        return True

    async def send_to_user(self, user_id: int, event: dict) -> None:
        for ws in list(self._connections.get(user_id, ())):
            try:
                await ws.send_json(event)
            except Exception:  # вкладку закрыли прямо во время отправки
                self.disconnect(user_id, ws)

    async def drop_user(self, user_id: int) -> None:
        """Закрыть все соединения пользователя (вышел везде, заблокирован)."""
        for ws in list(self._connections.pop(user_id, ())):
            try:
                await ws.close(code=4001)
            except Exception:
                pass

    async def send_to_users(self, user_ids: Iterable[int], event: dict) -> None:
        for user_id in set(user_ids):
            await self.send_to_user(user_id, event)


manager = ConnectionManager()
