from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DB
from app.models import Conversation, ConversationMember, Forum, User, forum_media
from app.schemas import ForumCreate, ForumOut
from app.services import mentions, notifications, spam
from app.services.media import claim_media
from app.services.ratelimit import per_user

router = APIRouter(prefix="/forums", tags=["Форумы"])


async def get_forum(db: DB, forum_id: int) -> Forum:
    forum = await db.scalar(
        select(Forum).where(Forum.id == forum_id).options(selectinload(Forum.author), selectinload(Forum.media))
    )
    if not forum:
        raise HTTPException(404, "Форум не найден")
    return forum


def can_delete_forum(forum: Forum, viewer: User) -> bool:
    return forum.author_id == viewer.id or viewer.is_moderator


async def remove_forum(db: DB, forum: Forum) -> None:
    await db.execute(delete(Conversation).where(Conversation.id == forum.conversation_id))


def forum_out(forum: Forum, viewer: User) -> ForumOut:
    return ForumOut(
        id=forum.id, title=forum.title, description=forum.description, created_at=forum.created_at,
        anonymous=forum.anonymous, author=None if forum.anonymous else forum.author,
        media=forum.media, can_delete=can_delete_forum(forum, viewer),
    )


@router.get("", response_model=list[ForumOut])
async def list_forums(me: CurrentUser, db: DB, before: int | None = Query(None, ge=1)):
    stmt = select(Forum).options(selectinload(Forum.author), selectinload(Forum.media))
    if before is not None:
        stmt = stmt.where(Forum.id < before)
    forums = await db.scalars(stmt.order_by(Forum.id.desc()).limit(30))
    return [forum_out(forum, me) for forum in forums]


@router.post("", response_model=ForumOut, status_code=201, dependencies=[per_user("community")])
async def create_forum(data: ForumCreate, me: CurrentUser, db: DB):
    title, description = data.title.strip(), data.description.strip()
    if not title or not description:
        raise HTTPException(422, "Укажите название и описание форума")
    await spam.check_content(db, me, "post", f"{title}\n{description}")
    media_ids = await claim_media(db, data.media_ids, me.id, allow_video=True)
    chat = Conversation(kind="forum", title=title)
    db.add(chat)
    await db.flush()
    forum = Forum(conversation_id=chat.id, author_id=me.id, title=title, description=description, anonymous=data.anonymous)
    db.add(forum)
    await db.flush()
    if media_ids:
        await db.execute(forum_media.insert(), [
            {"forum_id": forum.id, "media_id": media_id, "position": position}
            for position, media_id in enumerate(media_ids)
        ])
    tagged = await mentions.notify_mentions(
        db, me, f"{title}\n{description}", forum_id=forum.id
    )
    await db.commit()
    await notifications.deliver(db, *tagged)
    return forum_out(await get_forum(db, forum.id), me)


@router.get("/{forum_id}", response_model=ForumOut)
async def forum_detail(forum_id: int, me: CurrentUser, db: DB):
    return forum_out(await get_forum(db, forum_id), me)


@router.delete("/{forum_id}", status_code=204)
async def delete_forum(forum_id: int, me: CurrentUser, db: DB):
    forum = await get_forum(db, forum_id)
    if not can_delete_forum(forum, me):
        raise HTTPException(403, "Удалить форум может только автор или модератор")
    await remove_forum(db, forum)
    await db.commit()


@router.put("/{forum_id}/chat")
async def join_chat(forum_id: int, me: CurrentUser, db: DB):
    chat_id = await db.scalar(select(Forum.conversation_id).where(Forum.id == forum_id))
    if chat_id is None:
        raise HTTPException(404, "Форум не найден")
    if db.get_bind().dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    stmt = insert(ConversationMember).values(conversation_id=chat_id, user_id=me.id, role="member", muted=True)
    await db.execute(stmt.on_conflict_do_nothing())
    await db.commit()
    return {"conversation_id": chat_id}
