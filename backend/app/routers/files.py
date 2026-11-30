"""Выдача медиа с теми же правами, что у профиля, записи или переписки.

Cookie используется только для чтения файлов в img/video. Остальной API
по-прежнему требует Authorization: Bearer; cookie не авторизует изменения.
"""
from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import or_, select
from starlette.responses import FileResponse

from app.deps import DB, user_from_token
from app.models import (Community, Conversation, ConversationMember, Media, Message,
                        Post, Story, User, WallPin, message_media, post_media)
from app.services import storage
from app.services.privacy import can_view_profile, ensure_post_visible

router = APIRouter()


def missing():
    return HTTPException(404, "Файл не найден")


async def may_read(db, media, viewer):
    community_story = await db.scalar(select(Story).where(Story.media_id == media.id, Story.community_id.is_not(None)))
    if community_story is not None:
        from app.services.stories import may_view
        return await may_view(db, community_story, viewer, archived_ok=True)
    if viewer and media.owner_id == viewer.id:
        return True
    if viewer:
        member = await db.scalar(select(Message.id).join(message_media,
            message_media.c.message_id == Message.id).join(ConversationMember,
            ConversationMember.conversation_id == Message.conversation_id).where(
            message_media.c.media_id == media.id, ConversationMember.user_id == viewer.id).limit(1))
        if member:
            return True
    posts = (await db.scalars(select(Post).join(post_media,
        post_media.c.post_id == Post.id).where(post_media.c.media_id == media.id))).all()
    for post in posts:
        await db.refresh(post, ["author"])
        try:
            await ensure_post_visible(db, viewer, post)
            return True
        except HTTPException:
            pass
    stories = (await db.scalars(select(Story).where(Story.media_id == media.id))).all()
    for story in stories:
        from app.services.stories import may_view
        if await may_view(db, story, viewer, archived_ok=True):
            return True
    owner = await db.scalar(select(User).join(WallPin, WallPin.user_id == User.id).where(
        WallPin.media_id == media.id))
    return bool(owner and owner.wall_public and await can_view_profile(db, viewer, owner))


@router.delete("/auth/media-session", status_code=204)
async def clear_media_session():
    response = Response(status_code=204)
    response.delete_cookie("roost_media", path="/")
    return response


@router.get("/files/{path:path}", include_in_schema=False)
async def get_file(path: str, request: Request, db: DB):
    target = storage._inside(storage.media_root(), path)
    if not target or not target.is_file():
        raise missing()
    token = request.headers.get("authorization", "")
    token = token[7:] if token.lower().startswith("bearer ") else request.cookies.get("roost_media")
    viewer = await user_from_token(db, token, allow_banned=True, client=request.headers.get("x-roost-client"))
    media = await db.scalar(select(Media).where(or_(Media.path == path, Media.poster_path == path)).limit(1))
    if media:
        # Нельзя сделать чужое вложение открытым, просто вписав его URL в профиль.
        allowed = await may_read(db, media, viewer)
    else:
        url = storage.PUBLIC_PREFIX + path
        avatar = await db.scalar(select(User.id).where(User.avatar_url == url).limit(1))
        community = await db.scalar(select(Community.id).where(or_(Community.avatar_url == url, Community.cover_url == url)).limit(1))
        allowed = bool(avatar or community)
        if not allowed:
            cover = await db.scalar(select(User).where(User.cover_url == url).limit(1))
            allowed = bool(cover and await can_view_profile(db, viewer, cover))
        if not allowed and viewer:
            allowed = bool(await db.scalar(select(Conversation.id).join(ConversationMember,
                ConversationMember.conversation_id == Conversation.id).where(
                Conversation.avatar_url == url, ConversationMember.user_id == viewer.id).limit(1)))
    if not allowed:
        raise missing()
    return FileResponse(target, headers={"Cache-Control": "private, no-store", "Vary": "Cookie, Authorization"})
