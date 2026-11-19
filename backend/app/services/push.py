"""Отправка push-уведомлений: ключи сервера, кому и что отправить.

Push уходит, только если у человека сейчас не открыт сайт: открытой вкладке
события и так приходят по WebSocket — двойные уведомления раздражают.
Отправка идёт в фоне и не задерживает ответ на запрос.
"""
import asyncio
import json
import logging
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete, select

from app.config import settings
from app.db import SessionLocal
from app.models import PushSubscription
from app.realtime import manager
from app.services import webpush, fcm

log = logging.getLogger("uvicorn.error")

_tasks: set[asyncio.Task] = set()  # держим ссылки, чтобы фоновые задачи не собрал сборщик мусора


@lru_cache
def vapid_keys() -> tuple[str, str]:
    """(закрытый, открытый). Из настроек или из файла; если нет — создаём один раз."""
    if settings.vapid_private_key and settings.vapid_public_key:
        return settings.vapid_private_key, settings.vapid_public_key
    path = Path(settings.media_dir).resolve().parent / "vapid.json"
    if path.exists():
        data = json.loads(path.read_text())
        return data["private"], data["public"]
    private, public = webpush.generate_vapid_keys()
    path.write_text(json.dumps({"private": private, "public": public}))
    path.chmod(0o600)
    log.info("Созданы ключи push-уведомлений: %s", path)
    return private, public


def _subject() -> str:
    # Push-сервисы (особенно Apple) требуют контакт владельца сервера
    if settings.site_url.startswith("https://"):
        return settings.site_url
    return f"mailto:{settings.smtp_from or 'admin@example.com'}"


async def _post(sub: PushSubscription, body: bytes, authorization: str) -> int:
    """Одна отправка. Возвращает HTTP-код push-сервиса (0 — сеть недоступна)."""
    import httpx

    headers = {
        "Authorization": authorization,
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(24 * 3600),  # если телефон выключен — доставить в течение суток
        "Urgency": "high",
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(sub.endpoint, content=body, headers=headers)
        return r.status_code
    except Exception as e:
        log.warning("Push не отправлен: %s", e)
        return 0


sender = _post  # в тестах подменяется


async def _send_now(user_ids: list[int], payload: dict) -> int:
    """Отправить всем устройствам пользователей. Возвращает число успешных отправок."""
    private_b64u, public_b64u = vapid_keys()
    private_key = webpush.load_private_key(private_b64u)
    data = json.dumps({key: value for key, value in payload.items() if key not in {"preview", "avatar", "event"}}, ensure_ascii=False).encode()
    async with SessionLocal() as db:
        subs = (
            await db.scalars(select(PushSubscription).where(PushSubscription.user_id.in_(user_ids)))
        ).all()
        sent, gone = 0, []
        for sub in subs:
            try:
                body = webpush.encrypt(data, sub.p256dh, sub.auth)
            except Exception:
                gone.append(sub.id)  # испорченная подписка
                continue
            status = await sender(
                sub, body, webpush.vapid_authorization(sub.endpoint, private_key, public_b64u, _subject())
            )
            if status in (404, 410):
                gone.append(sub.id)  # браузер отписался или переустановлен — забываем
            elif 200 <= status < 300:
                sent += 1
        if gone:
            await db.execute(delete(PushSubscription).where(PushSubscription.id.in_(gone)))
            await db.commit()
    return sent


def send(user_ids, payload: dict, *, only_offline: bool = True) -> None:
    """Запланировать отправку в фоне. payload: title, body, url, tag."""
    if not settings.push_enabled:
        return
    targets = [u for u in set(user_ids) if not (only_offline and manager.is_online(u))]
    native_targets = list(set(user_ids))
    if not targets and not fcm.enabled():
        return
    task = asyncio.create_task(_safe(targets, payload, native_targets))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _safe(user_ids: list[int], payload: dict, native_user_ids=None) -> None:
    try:
        if user_ids:
            await _send_now(user_ids, payload)
    except Exception:
        log.exception("Ошибка отправки push-уведомлений")

    try:
        await fcm.send_to(native_user_ids or [], payload)
    except Exception:
        log.warning("FCM: отправка не выполнена")


def snippet(text: str, limit: int = 140) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
