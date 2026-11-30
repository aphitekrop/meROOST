"""Durable queue: queue deletion and post insertion commit in one transaction."""
import asyncio
import logging
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select, update
from app.db import SessionLocal
from app.models import ScheduledPost, User
from app.schemas import PostCreate
from app.routers.scheduled_posts import check_target

log = logging.getLogger(__name__)

async def publish_one():
    from app.routers.posts import publish_post
    async with SessionLocal() as db:
        item = await db.scalar(select(ScheduledPost).where(
            ScheduledPost.publish_at <= datetime.now(timezone.utc), ScheduledPost.error.is_(None)
        ).order_by(ScheduledPost.publish_at, ScheduledPost.id).with_for_update(skip_locked=True).limit(1))
        if item is None:
            return False
        item_id = item.id
        try:
            # SQLite also serializes competing workers before any side effects.
            await db.execute(update(ScheduledPost).where(ScheduledPost.id == item_id).values(id=item_id))
            await db.refresh(item)
            me = await db.get(User, item.author_id)
            if not me or me.is_banned:
                raise HTTPException(403, "Автор заблокирован или удалён")
            data = PostCreate.model_validate(item.payload)
            await check_target(db, me, data)
            await publish_post(data, me, db, scheduled_id=item_id)
        except Exception as error:
            await db.rollback()
            # If delivery failed after commit, the queue row is already gone. Never republish.
            await db.execute(update(ScheduledPost).where(ScheduledPost.id == item_id).values(
                error=str(error.detail if isinstance(error, HTTPException) else "Не удалось опубликовать. Проверьте запись и повторите.")[:500]))
            await db.commit()
            log.warning("Scheduled publication %s failed: %s", item_id, type(error).__name__)
        return True

async def publication_loop():
    while True:
        try:
            for _ in range(20):
                if not await publish_one():
                    break
        except Exception:
            log.exception("Scheduled publication worker failed")
        await asyncio.sleep(15)
