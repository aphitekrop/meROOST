from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, exists, or_, select
from sqlalchemy.orm import selectinload

from app.deps import DB, CurrentUser
from app.models import ConversationMember, Media, Message, Post, User, WallPin, message_media, post_media
from app.schemas import MediaOut, WallPage
from app.services.privacy import ensure_post_visible, is_blocked

router = APIRouter(prefix="/wall", tags=["Стена"])


def chat_media_access(user_id: int):
    return exists(
        select(message_media.c.media_id)
        .join(Message, Message.id == message_media.c.message_id)
        .join(ConversationMember, ConversationMember.conversation_id == Message.conversation_id)
        .where(message_media.c.media_id == Media.id, ConversationMember.user_id == user_id)
    )


@router.get("/{username}", response_model=WallPage)
async def list_wall(username: str, me: CurrentUser, db: DB, before: Annotated[int | None, Query(ge=1)] = None):
    owner = await db.scalar(select(User).where(User.username == username.lower()))
    if owner is None or (owner.id != me.id and await is_blocked(db, me.id, owner.id)):
        raise HTTPException(404, "Стена не найдена")
    if owner.id != me.id and not owner.wall_public:
        return WallPage(public=False)
    stmt = (
        select(Media, Post)
        .join(WallPin, WallPin.media_id == Media.id)
        .outerjoin(post_media, post_media.c.media_id == Media.id)
        .outerjoin(Post, Post.id == post_media.c.post_id)
        .options(selectinload(Post.author))
        .where(WallPin.user_id == owner.id)
        .order_by(Media.id.desc()).limit(51)
    )
    stmt = stmt.where(or_(Post.id.is_not(None), chat_media_access(me.id)) if owner.id == me.id else Post.id.is_not(None))
    if before:
        stmt = stmt.where(Media.id < before)
    rows = (await db.execute(stmt)).all()
    # Проверяем аудиторию оригинала и после того, как владелец стены сохранил медиа.
    items = []
    for media, post in rows[:50]:
        try:
            if post is not None:
                await ensure_post_visible(db, me, post)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            continue
        items.append(MediaOut.model_validate(media))
    return WallPage(public=owner.wall_public, items=items, next_before=rows[49][0].id if len(rows) > 50 else None)


@router.put("/media/{media_id}", status_code=204)
async def save_media(media_id: int, me: CurrentUser, db: DB):
    row = (await db.execute(
        select(Media, Post).outerjoin(post_media, post_media.c.media_id == Media.id)
        .outerjoin(Post, Post.id == post_media.c.post_id).options(selectinload(Post.author))
        .where(Media.id == media_id, Media.kind.in_(["image", "video", "circle"]), Media.status == "ready",
               or_(Post.id.is_not(None), chat_media_access(me.id)))
    )).one_or_none()
    if row is None:
        raise HTTPException(404, "Файл не найден")
    if row[1] is not None:
        await ensure_post_visible(db, me, row[1])
    if db.get_bind().dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    await db.execute(insert(WallPin).values(user_id=me.id, media_id=media_id).on_conflict_do_nothing())
    await db.commit()


@router.delete("/media/{media_id}", status_code=204)
async def remove_media(media_id: int, me: CurrentUser, db: DB):
    await db.execute(delete(WallPin).where(WallPin.user_id == me.id, WallPin.media_id == media_id))
    await db.commit()
