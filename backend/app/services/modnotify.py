"""Уведомления модераторам: новая жалоба, срабатывание антиспама.

Два канала: событие «moderation» по WebSocket (у тех, кто на сайте, сразу обновляется
счётчик) и push тем, кто сайт закрыл. Сбой уведомления никогда не должен ломать
основное действие, поэтому всё обёрнуто в try.
"""
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.realtime import manager
from app.services import push
from app.services.roost import staff_ids

log = logging.getLogger(__name__)


async def notify_staff(db: AsyncSession, title: str, body: str, url: str, tag: str) -> None:
    try:
        ids = await staff_ids(db)
        if not ids:
            return
        await manager.send_to_users(ids, {"type": "moderation"})
        push.send(ids, {"title": title, "body": body, "url": url, "tag": tag, "event": "moderation", "preview": True})
    except Exception:  # уведомление — не повод падать
        log.exception("Не удалось уведомить модераторов")
