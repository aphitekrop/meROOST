"""«Возможно знакомы»: друзья друзей, которые сами разрешили так их показывать.

Друг — взаимная подписка. Человек G попадает в подсказки, если он дружит с кем-то из
моих друзей, при этом: разрешил показ в настройках (discoverable), не скрыт из поиска,
не заблокирован, не в чёрном списке у меня и у меня с ним, и я пока не друг и не подписан.
Чем больше общих друзей, тем выше в списке; при равенстве порядок случайный.
"""
from datetime import datetime, timezone

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import Block, Follow, User


async def friends_of_friends(db: AsyncSession, me_id: int, limit: int = 12) -> list[tuple[User, int]]:
    """[(человек, число общих друзей)], лучшие сверху."""
    i_follow = select(Follow.followee_id).where(Follow.follower_id == me_id)
    follow_me = select(Follow.follower_id).where(Follow.followee_id == me_id)
    my_friends = i_follow.where(Follow.followee_id.in_(follow_me))

    f_to_g = aliased(Follow)  # мой друг подписан на G
    g_to_f = aliased(Follow)  # и G подписан на моего друга
    candidates = (
        select(f_to_g.followee_id.label("uid"), func.count().label("mutual"))
        .select_from(f_to_g)
        .join(g_to_f, and_(g_to_f.follower_id == f_to_g.followee_id, g_to_f.followee_id == f_to_g.follower_id))
        .where(f_to_g.follower_id.in_(my_friends))
        .group_by(f_to_g.followee_id)
        .subquery()
    )

    i_blocked = select(Block.blocked_id).where(Block.blocker_id == me_id)
    blocked_me = select(Block.blocker_id).where(Block.blocked_id == me_id)
    now = datetime.now(timezone.utc)
    stmt = (
        select(User, candidates.c.mutual)
        .join(candidates, candidates.c.uid == User.id)
        .where(
            User.id != me_id,
            User.id.not_in(my_friends),
            User.id.not_in(i_follow),
            User.id.not_in(i_blocked),
            User.id.not_in(blocked_me),
            User.discoverable.is_(True),
            User.searchable.is_(True),
            User.banned_until.is_(None) | (User.banned_until <= now),
        )
        .order_by(candidates.c.mutual.desc(), func.random())
        .limit(limit)
    )
    return [(user, int(mutual)) for user, mutual in (await db.execute(stmt)).all()]
