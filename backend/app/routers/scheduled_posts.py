from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, func, insert, select, update
from app.deps import DB, CurrentUser
from app.models import Community, ScheduledPost, User, scheduled_media
from app.schemas import PostCreate
from app.services.communities import can_post, get_role, require_admin
from app.services.media import claim_media

router = APIRouter(prefix="/scheduled-posts", tags=["Отложенные записи"])

class ScheduleIn(BaseModel):
    publish_at: datetime
    post: PostCreate

async def check_target(db, me, data):
    if data.repost_of_id is not None:
        raise HTTPException(422, "Для отложенной записи создайте собственную публикацию")
    if not (data.text.strip() or data.media_ids or data.poll):
        raise HTTPException(422, "Запись не может быть пустой")
    if data.community_id:
        community = await db.get(Community, data.community_id)
        if not community:
            raise HTTPException(404, "Сообщество не найдено")
        await require_admin(db, community, me.id)
        if not can_post(community, await get_role(db, community.id, me.id)):
            raise HTTPException(403, "Нет права публикации")
        if data.audience:
            raise HTTPException(422, "У записи сообщества нет личной аудитории")
    elif data.as_community or data.comments_members_only or data.reposts_members_only:
        raise HTTPException(422, "Настройки доступны только для записи сообщества")

async def accessible(db, me, item):
    if item.community_id:
        community = await db.get(Community, item.community_id)
        if not community:
            raise HTTPException(404, "Сообщество не найдено")
        await require_admin(db, community, me.id)
    elif item.author_id != me.id:
        raise HTTPException(404, "Запись не найдена")

def output(item):
    return dict(id=item.id, publish_at=item.publish_at.replace(tzinfo=timezone.utc) if item.publish_at.tzinfo is None else item.publish_at, post=item.payload, error=item.error,
                author_id=item.author_id, community_id=item.community_id)

def valid_time(when):
    if not when.tzinfo:
        raise HTTPException(422, "Укажите часовой пояс даты публикации")
    when = when.astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    if not now + timedelta(minutes=1) <= when <= now + timedelta(days=365):
        raise HTTPException(422, "Выберите время от минуты до года вперёд")
    return when

@router.get("")
async def listing(me: CurrentUser, db: DB, community_id: int | None = None):
    if community_id:
        community = await db.get(Community, community_id)
        if not community:
            raise HTTPException(404, "Сообщество не найдено")
        await require_admin(db, community, me.id)
        clause = ScheduledPost.community_id == community_id
    else:
        clause = (ScheduledPost.author_id == me.id) & ScheduledPost.community_id.is_(None)
    return [output(x) for x in await db.scalars(select(ScheduledPost).where(clause).order_by(ScheduledPost.publish_at, ScheduledPost.id).limit(100))]

@router.post("", status_code=201)
async def create(data: ScheduleIn, me: CurrentUser, db: DB):
    when = valid_time(data.publish_at)
    await check_target(db, me, data.post)
    await db.execute(update(User).where(User.id == me.id).values(id=User.id))
    if data.post.community_id:
        await db.execute(update(Community).where(Community.id == data.post.community_id).values(id=Community.id))
        queued = await db.scalar(select(func.count()).select_from(ScheduledPost).where(ScheduledPost.community_id == data.post.community_id))
        if queued >= 100:
            raise HTTPException(409, "В очереди сообщества уже 100 записей")
    count = await db.scalar(select(func.count()).select_from(ScheduledPost).where(ScheduledPost.author_id == me.id))
    if count >= 100:
        raise HTTPException(409, "В очереди уже 100 записей")
    ids = await claim_media(db, data.post.media_ids, me.id, allow_video=True)
    item = ScheduledPost(author_id=me.id, community_id=data.post.community_id,
        publish_at=when, payload=data.post.model_dump(mode="json"))
    db.add(item)
    await db.flush()
    if ids:
        await db.execute(insert(scheduled_media), [dict(schedule_id=item.id, media_id=i) for i in ids])
    await db.commit()
    return output(item)

@router.patch("/{item_id}")
async def reschedule(item_id: int, data: ScheduleIn, me: CurrentUser, db: DB):
    item = await db.scalar(select(ScheduledPost).where(ScheduledPost.id == item_id).with_for_update())
    if not item:
        raise HTTPException(404, "Запись не найдена")
    await accessible(db, me, item)
    # The creator owns attachments and attribution; other community admins may cancel.
    if item.author_id != me.id:
        raise HTTPException(403, "Изменять запись может её автор; администратор может отменить её")
    if data.post.community_id != item.community_id:
        raise HTTPException(422, "Нельзя переносить запись в другое пространство")
    when = valid_time(data.publish_at)
    await check_target(db, me, data.post)
    await db.execute(delete(scheduled_media).where(scheduled_media.c.schedule_id == item.id))
    ids = await claim_media(db, data.post.media_ids, me.id, allow_video=True)
    if ids:
        await db.execute(insert(scheduled_media), [dict(schedule_id=item.id, media_id=i) for i in ids])
    item.payload = data.post.model_dump(mode="json")
    item.publish_at, item.error = when, None
    await db.commit()
    return output(item)

@router.delete("/{item_id}", status_code=204)
async def cancel(item_id: int, me: CurrentUser, db: DB):
    item = await db.scalar(select(ScheduledPost).where(ScheduledPost.id == item_id).with_for_update())
    if not item:
        raise HTTPException(404, "Запись не найдена")
    await accessible(db, me, item)
    await db.delete(item)
    await db.commit()
