"""Очистка завершённых обращений по выбранному оператором сроку, не автоматическое обещание."""
from sqlalchemy import delete, func, select
from app.db import SessionLocal
from app.models import PrivacyRequest, utcnow
from datetime import timezone


async def purge_closed(before, *, apply=False):
    before = before.replace(tzinfo=timezone.utc) if before.tzinfo is None else before
    if before > utcnow():
        raise ValueError("Граница очистки не может быть в будущем")
    condition = (PrivacyRequest.closed_at < before, PrivacyRequest.status.in_(("completed", "rejected")))
    async with SessionLocal() as db:
        count = await db.scalar(select(func.count()).select_from(PrivacyRequest).where(*condition))
        if apply:
            await db.execute(delete(PrivacyRequest).where(*condition))
            await db.commit()
    return {"closed_requests": count, "applied": apply}
