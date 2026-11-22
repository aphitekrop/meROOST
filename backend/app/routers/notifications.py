from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import select, update

from app.deps import DB, CurrentUser
from app.models import Notification
from app.realtime import manager
from app.schemas import CountOut, NotificationPage
from app.services.notifications import NOTIFICATION_LOAD, mention_visible, serialize, unread_count

router = APIRouter(prefix="/notifications", tags=["Уведомления"])


@router.get("", response_model=NotificationPage)
async def list_notifications(
    me: CurrentUser,
    db: DB,
    before_id: int | None = None,
    kind: str | None = None,
    count: Annotated[int, Query(ge=1, le=50)] = 30,
):
    """Уведомления от новых к старым. Дальше: before_id = next_before."""
    from app.services.achievements import evaluate
    await evaluate(db, me, force=True)
    stmt = select(Notification).where(Notification.user_id == me.id)
    if kind is not None:
        stmt = stmt.where(Notification.type == kind)
    if before_id is not None:
        stmt = stmt.where(Notification.id < before_id)
    stmt = stmt.options(*NOTIFICATION_LOAD).order_by(Notification.id.desc()).limit(count + 1)
    items = list((await db.scalars(stmt)).all())
    has_more = len(items) > count
    items = items[:count]
    return NotificationPage(
        items=[serialize(n) for n in items if await mention_visible(db, n, me)],
        next_before=items[-1].id if has_more else None,
    )


@router.get("/unread", response_model=CountOut)
async def get_unread_count(me: CurrentUser, db: DB):
    """Для счётчика на колокольчике."""
    return CountOut(count=await unread_count(db, me.id))


@router.post("/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_read(me: CurrentUser, db: DB):
    """Отметить все уведомления прочитанными (когда человек открыл список)."""
    result = await db.execute(
        update(Notification)
        .where(Notification.user_id == me.id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    await db.commit()
    if result.rowcount:
        # Сбросить счётчик и в других открытых вкладках
        await manager.send_to_user(me.id, {"type": "notifications_read"})
