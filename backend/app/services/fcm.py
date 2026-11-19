"""FCM HTTP v1. Message previews require the recipient setting and an explicit payload flag."""
import asyncio
import hashlib
import json
import logging
import re
import time
from pathlib import Path

import httpx
import jwt
from sqlalchemy import delete, func, select
from app.config import settings
from app.db import SessionLocal
from app.models import AndroidPushSubscription, User

log = logging.getLogger("uvicorn.error")
_access = ("", 0.0)
_lock = asyncio.Lock()


def enabled():
    return settings.push_enabled and settings.fcm_enabled and bool(settings.fcm_credentials_file)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def safe_path(path):
    if isinstance(path, str) and re.fullmatch(r"/(?:messages/[0-9]+|post/[0-9]+|forums/[0-9]+|u/[A-Za-z0-9_]{3,32}|notifications|settings/notifications|moderation(?:/support)?)?", path):
        return path
    return "/notifications"


async def access_token():
    global _access
    async with _lock:
        if _access[1] > time.time() + 60:
            return _access[0]
        key = json.loads(Path(settings.fcm_credentials_file).read_text())
        if key.get("type") != "service_account" or key.get("project_id") != settings.fcm_project_id:
            raise ValueError("FCM credential project mismatch")
        now = int(time.time())
        assertion = jwt.encode({"iss": key["client_email"], "scope": "https://www.googleapis.com/auth/firebase.messaging",
            "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3600}, key["private_key"], algorithm="RS256")
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            response = await client.post("https://oauth2.googleapis.com/token", data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
        response.raise_for_status()
        data = response.json()
        _access = (data["access_token"], time.time() + min(int(data.get("expires_in", 3600)), 3600))
        return _access[0]


EVENTS = {"message", "mention", "like", "comment", "reply", "follow", "repost", "moderation", "support"}


def safe_avatar(value):
    if isinstance(value, str) and re.fullmatch(r"/files/[a-f0-9]{2}/[a-f0-9]{32}\.webp", value):
        return "/api" + value
    return ""


def preview_text(value, limit):
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split()).replace("\x00", "")
    return text if len(text) <= limit else text[:limit - 1] + "…"


async def _post(sub, payload):
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,62}", settings.fcm_project_id):
        raise ValueError("Invalid FCM project")
    token = await access_token()
    preview = payload.get("preview") is True
    title = preview_text(payload.get("title"), 80) if preview else ""
    body = preview_text(payload.get("body"), 240) if preview else ""
    message = {"token": sub.token, "data": {"binding": sub.binding, "url": safe_path(payload.get("url")),
        "event": payload.get("event") if payload.get("event") in EVENTS else "event",
        "avatar": safe_avatar(payload.get("avatar")) if preview else "",
        "title": title or "Roost.beta", "body": body or "Новое уведомление в Roost", "preview": "1" if preview else "0",
        "kind": "update" if payload.get("kind") == "update" else ("test" if payload.get("tag") == "test" else "event")},
        "android": {"priority": "high", "ttl": "3600s"}}
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
        response = await client.post(f"https://fcm.googleapis.com/v1/projects/{settings.fcm_project_id}/messages:send",
            headers={"Authorization": "Bearer " + token}, json={"message": message})
    codes = [d.get("errorCode") for d in response.json().get("error", {}).get("details", []) if isinstance(d, dict)] if response.content else []
    if "UNREGISTERED" in codes:
        return 410
    return response.status_code


sender = _post


async def send_to(user_ids, payload):
    if not enabled() or not user_ids:
        return 0
    sent = 0
    async with SessionLocal() as db:
        rows = (await db.execute(select(AndroidPushSubscription, User.token_version, User.push_preview).join(User,
            User.id == AndroidPushSubscription.user_id).where(AndroidPushSubscription.user_id.in_(user_ids)))).all()
        for sub, current_version, show_preview in rows:
            if sub.token_version != current_version:
                await db.execute(delete(AndroidPushSubscription).where(AndroidPushSubscription.id == sub.id,
                    AndroidPushSubscription.binding == sub.binding, AndroidPushSubscription.token_version == sub.token_version))
                continue
            try:
                # Recheck at dispatch: disabling previews must also redact an already queued payload.
                outgoing = dict(payload)
                if not show_preview or outgoing.get("preview") is not True:
                    outgoing.pop("title", None)
                    outgoing.pop("body", None)
                    outgoing.pop("avatar", None)
                    outgoing["preview"] = False
                status = await sender(sub, outgoing)
                if status == 410:
                    # Do not remove a registration refreshed while this request was in flight.
                    await db.execute(delete(AndroidPushSubscription).where(AndroidPushSubscription.id == sub.id,
                        AndroidPushSubscription.binding == sub.binding))
                elif 200 <= status < 300:
                    sent += 1
                else:
                    log.warning("FCM: push не принят провайдером (HTTP %s); проверьте проект и полномочия", status)
            except FileNotFoundError:
                log.warning("FCM: файл серверного ключа не найден")
            except PermissionError:
                log.warning("FCM: нет доступа к файлу серверного ключа")
            except Exception:
                log.warning("FCM: отправка не выполнена; токены и содержимое ответа не записываются")
        await db.commit()
    return sent


async def notify_update():
    if not enabled() or not settings.fcm_notify_updates:
        return 0
    async with SessionLocal() as db:
        ids = list((await db.scalars(select(AndroidPushSubscription.user_id).distinct())).all())
    return await send_to(ids, {"kind": "update", "url": "/"})


async def diagnose():
    """No tokens or private key contents in output; OAuth is checked without sending push."""
    print("Android push включён:", enabled())
    print("Проект в настройках:", settings.fcm_project_id)
    try:
        key = json.loads(Path(settings.fcm_credentials_file).read_text())
        print("Проект в ключе:", key.get("project_id"))
        if key.get("type") != "service_account" or key.get("project_id") != settings.fcm_project_id:
            print("ОШИБКА: тип ключа или проект не совпадает с настройками")
            return
        print("Файл ключа читается: да")
    except Exception:
        print("ОШИБКА: файл ключа не читается или имеет неверный формат")
        return
    async with SessionLocal() as db:
        total = await db.scalar(select(func.count()).select_from(AndroidPushSubscription))
        valid = await db.scalar(select(func.count()).select_from(AndroidPushSubscription).join(User,
            User.id == AndroidPushSubscription.user_id).where(AndroidPushSubscription.token_version == User.token_version))
        print("Подписки Android:", total, "с действующей сессией:", valid)
    if not enabled():
        return
    try:
        await access_token()
        print("Авторизация Google OAuth: успешно (это ещё не проверка доставки на телефон)")
    except httpx.HTTPStatusError as error:
        print("ОШИБКА авторизации Google, HTTP", error.response.status_code)
    except Exception:
        print("ОШИБКА авторизации Google: проверьте ключ, сеть и время сервера")
