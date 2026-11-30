"""Сообщества: поиск, роли и права."""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Community, CommunityMember
from app.schemas import CommunityOut

ADMIN_ROLES = ("owner", "admin")


async def get_community_or_404(db: AsyncSession, slug: str) -> Community:
    community = await db.scalar(select(Community).where(Community.slug == slug.lower()))
    if community is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Сообщество не найдено")
    return community


async def get_role(db: AsyncSession, community_id: int, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    member = await db.get(CommunityMember, (community_id, user_id))
    return member.role if member else None


def is_admin(role: str | None) -> bool:
    return role in ADMIN_ROLES


def can_post(community: Community, role: str | None) -> bool:
    """В группе пишут все участники, в канале — только администраторы."""
    if community.kind == "channel":
        return is_admin(role)
    return role is not None


async def require_admin(db: AsyncSession, community: Community, user_id: int) -> str:
    role = await get_role(db, community.id, user_id)
    if not is_admin(role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Это могут только администраторы")
    return role


async def my_roles(db: AsyncSession, user_id: int | None, community_ids) -> dict[int, str]:
    """Роли пользователя сразу в нескольких сообществах — одним запросом."""
    ids = list(set(community_ids))
    if user_id is None or not ids:
        return {}
    rows = await db.execute(
        select(CommunityMember.community_id, CommunityMember.role).where(
            CommunityMember.user_id == user_id, CommunityMember.community_id.in_(ids)
        )
    )
    return dict(rows.all())


async def communities_out(
    db: AsyncSession, communities: list[Community], viewer_id: int | None
) -> list[CommunityOut]:
    roles: dict[int, str] = {}
    in_feed: dict[int, bool] = {}
    ids = [c.id for c in communities]
    if viewer_id is not None and ids:
        rows = await db.execute(
            select(
                CommunityMember.community_id, CommunityMember.role, CommunityMember.show_in_feed
            ).where(CommunityMember.user_id == viewer_id, CommunityMember.community_id.in_(ids))
        )
        for cid, role, show in rows.all():
            roles[cid] = role
            in_feed[cid] = show
    return [
        CommunityOut(
            id=c.id,
            slug=c.slug,
            name=c.name,
            kind=c.kind,
            avatar_url=c.avatar_url,
            description=c.description,
            cover_url=c.cover_url,
            theme=c.theme, rules=c.rules,
            members_count=c.members_count,
            my_role=roles.get(c.id),
            can_post=can_post(c, roles.get(c.id)),
            comments_policy=c.comments_policy,
            show_in_feed=in_feed.get(c.id, True),
        )
        for c in communities
    ]
