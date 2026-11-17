"""Плашка «Новое обновление!»: публикация админом и показ пользователям."""
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from app.deps import DB, CurrentUser
from app.models import Announcement, AnnouncementRead, User
from app.realtime import manager
from app.schemas import AnnouncementIn, AnnouncementOut

router = APIRouter(tags=["Анонсы"])


@router.get("/announcements/active", response_model=AnnouncementOut | None)
async def active_announcement(me: CurrentUser, db: DB):
    """Самый свежий анонс, который я ещё не закрыл (или null)."""
    return await db.scalar(
        select(Announcement)
        .outerjoin(
            AnnouncementRead,
            (AnnouncementRead.announcement_id == Announcement.id)
            & (AnnouncementRead.user_id == me.id),
        )
        .where(AnnouncementRead.user_id.is_(None))
        .order_by(Announcement.id.desc())
        .limit(1)
    )


@router.post("/announcements/{announcement_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def dismiss_announcement(announcement_id: int, me: CurrentUser, db: DB):
    """Закрыть плашку (повторно не покажем)."""
    if await db.get(AnnouncementRead, (me.id, announcement_id)) is None:
        db.add(AnnouncementRead(user_id=me.id, announcement_id=announcement_id))
        await db.commit()


@router.post(
    "/announcements", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED
)
async def publish_announcement(data: AnnouncementIn, me: CurrentUser, db: DB):
    """Публикация анонса — только администратор. Всем онлайн приходит WS-событие."""
    if me.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Анонсы публикует только администратор")
    announcement = Announcement(
        text=data.text.strip(),
        button_label=data.button_label.strip(),
        button_url=data.button_url.strip(),
        created_by_id=me.id,
    )
    db.add(announcement)
    await db.commit()
    await db.refresh(announcement)
    ids = list((await db.scalars(select(User.id))).all())
    if ids:
        await manager.send_to_users(ids, {"type": "announcement", "id": announcement.id})
    return announcement