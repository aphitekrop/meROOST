"""Shared story permissions for feed, archived discussions and original media."""
from datetime import timezone
from fastapi import HTTPException
from sqlalchemy import select
from app.models import Story
from app.services.archive import LIFETIME, now  # noqa: F401
from app.services.communities import get_role, is_admin
from app.services.privacy import relations


def aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def can_manage(db, story, viewer):
    if viewer is None:
        return False
    if story.community_id:
        return is_admin(await get_role(db, story.community_id, viewer.id))
    return story.author_id == viewer.id


async def may_view(db, story, viewer, *, archived_ok=False):
    if viewer is None:
        return False
    manager = await can_manage(db, story, viewer)
    if aware(story.expires_at) <= now():
        return archived_ok and manager
    if manager:
        return True
    relation = (await relations(db, viewer, [story.author_id]))[story.author_id]
    if story.community_id:
        return not relation.blocked and await get_role(db, story.community_id, viewer.id) is not None
    return relation.allows(story.audience)


async def get_visible(db, viewer, story_id, *, archived_ok=False):
    story = await db.scalar(select(Story).where(Story.id == story_id))
    if story is None or not await may_view(db, story, viewer, archived_ok=archived_ok):
        raise HTTPException(404, "История не найдена или уже исчезла")
    return story
