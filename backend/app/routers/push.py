"""Push-уведомления: подписка устройства и проверочное уведомление."""
from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import delete, select

from app.config import settings
from app.deps import DB, CurrentUser
from app.models import PushSubscription
from app.schemas import PushKey, PushSubscribeIn, PushUnsubscribeIn
from app.services import push, webpush
from app.services.ratelimit import per_user

router = APIRouter(prefix="/push", tags=["Push-уведомления"])

MAX_DEVICES = 20  # на одного пользователя


@router.get("/key", response_model=PushKey)
async def public_key():
    """Открытый ключ сервера — браузер передаёт его push-сервису при подписке."""
    return PushKey(enabled=settings.push_enabled, public_key=push.vapid_keys()[1])


@router.post("/subscribe", status_code=status.HTTP_204_NO_CONTENT)
async def subscribe(data: PushSubscribeIn, request: Request, me: CurrentUser, db: DB):
    """Сохранить подписку этого браузера. Повторная подписка того же браузера
    (или вход под другим аккаунтом на том же устройстве) перезаписывает старую."""
    if not webpush.endpoint_allowed(data.endpoint):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неизвестный push-сервис")
    try:
        if len(webpush.b64u_decode(data.keys.p256dh)) != 65 or len(webpush.b64u_decode(data.keys.auth)) != 16:
            raise ValueError
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неверные ключи подписки")

    sub = await db.scalar(select(PushSubscription).where(PushSubscription.endpoint == data.endpoint))
    if sub is None:
        count = len((await db.scalars(
            select(PushSubscription.id).where(PushSubscription.user_id == me.id)
        )).all())
        if count >= MAX_DEVICES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Слишком много устройств с уведомлениями")
        sub = PushSubscription(endpoint=data.endpoint)
        db.add(sub)
    sub.user_id = me.id
    sub.p256dh = data.keys.p256dh
    sub.auth = data.keys.auth
    sub.user_agent = request.headers.get("user-agent", "")[:300]
    await db.commit()


@router.post("/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
async def unsubscribe(data: PushUnsubscribeIn, me: CurrentUser, db: DB):
    await db.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint == data.endpoint, PushSubscription.user_id == me.id
        )
    )
    await db.commit()


@router.post("/test", status_code=status.HTTP_204_NO_CONTENT, dependencies=[per_user("push_test")])
async def test_push(me: CurrentUser):
    """Проверочное уведомление на все мои устройства (даже если сайт открыт)."""
    push.send(
        [me.id],
        {"title": "Уведомления работают", "body": "Так будут выглядеть новые сообщения", "url": "/settings/notifications", "tag": "test"},
        only_offline=False,
    )


# Android registrations are separate from Web Push keys/endpoints.
from pydantic import BaseModel, Field
from app.models import AndroidPushSubscription, utcnow
from app.services import fcm


class AndroidDevice(BaseModel):
    token: str = Field(min_length=20, max_length=2048, pattern=r"^[A-Za-z0-9_:\-]+$")
    binding: str = Field(pattern=r"^[a-f0-9]{32}$")


@router.get("/android/config")
async def android_config():
    return {"enabled": fcm.enabled()}


@router.post("/android/subscribe", status_code=204)
async def android_subscribe(data: AndroidDevice, me: CurrentUser, db: DB):
    if not fcm.enabled():
        raise HTTPException(503, "Android push ещё не настроены на сервере")
    hashed = fcm.token_hash(data.token)
    row = await db.scalar(select(AndroidPushSubscription).where(AndroidPushSubscription.token_hash == hashed))
    if row is None:
        row = await db.scalar(select(AndroidPushSubscription).where(AndroidPushSubscription.user_id == me.id,
            AndroidPushSubscription.binding == data.binding))
    if row is None or row.user_id != me.id:
        count = len((await db.scalars(select(AndroidPushSubscription.id).where(AndroidPushSubscription.user_id == me.id))).all())
        if count >= MAX_DEVICES:
            raise HTTPException(400, "Слишком много Android-устройств")
    if row is None:
        row = AndroidPushSubscription(token_hash=hashed)
        db.add(row)
    row.token_hash = hashed
    row.user_id, row.token, row.binding = me.id, data.token, data.binding
    row.token_version, row.updated_at = me.token_version, utcnow()
    await db.commit()


@router.post("/android/unsubscribe", status_code=204)
async def android_unsubscribe(data: AndroidDevice, me: CurrentUser, db: DB):
    await db.execute(delete(AndroidPushSubscription).where(AndroidPushSubscription.token_hash == fcm.token_hash(data.token),
        AndroidPushSubscription.user_id == me.id, AndroidPushSubscription.binding == data.binding))
    await db.commit()
