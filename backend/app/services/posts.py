"""Общая логика постов: загрузка, превращение в ответ API, постраничная выдача."""
from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import CommunityMember, Follow, Like, Post, PostDislike, User
from app.schemas import CommunityBrief, MediaOut, PostOut, PostPage, UserPublic
from app.services.communities import ADMIN_ROLES
from app.services.mentions import allowed_mentions
from app.services.privacy import (
    not_blocked_with,
    post_allowed,
    post_audience_sql,
    relations,
    visible_authors,
)

# Сразу подгружаем автора, фото, сообщество и оригинал репоста — без лишних запросов.
POST_LOAD = (
    selectinload(Post.poll),
    selectinload(Post.repost_of).selectinload(Post.poll),
    selectinload(Post.author),
    selectinload(Post.media),
    selectinload(Post.community),
    selectinload(Post.repost_of).selectinload(Post.author),
    selectinload(Post.repost_of).selectinload(Post.media),
    selectinload(Post.repost_of).selectinload(Post.community),
)


async def get_post(db: AsyncSession, post_id: int) -> Post | None:
    stmt = (
        select(Post)
        .where(Post.id == post_id)
        .options(*POST_LOAD)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def serialize_posts(
    db: AsyncSession, posts: list[Post], viewer: User | None
) -> list[PostOut]:
    # Одним запросом узнаём, какие из показанных постов лайкнул зритель.
    ids = {p.id for p in posts} | {p.repost_of.id for p in posts if p.repost_of}
    liked: set[int] = set()
    disliked: set[int] = set()
    admin_of: set[int] = set()
    member_of: set[int] = set()
    if viewer is not None and ids:
        rows = await db.scalars(
            select(Like.post_id).where(Like.user_id == viewer.id, Like.post_id.in_(ids))
        )
        liked = set(rows.all())
        rows = await db.scalars(
            select(PostDislike.post_id).where(PostDislike.user_id == viewer.id, PostDislike.post_id.in_(ids))
        )
        disliked = set(rows.all())
        # И в каких из сообществ этих постов он администратор (может удалять чужие посты)
        community_ids = {p.community_id for p in [*posts, *(p.repost_of for p in posts if p.repost_of)] if p.community_id}
        if community_ids:
            rows = await db.scalars(
                select(CommunityMember.community_id).where(
                    CommunityMember.user_id == viewer.id,
                    CommunityMember.community_id.in_(community_ids),
                    CommunityMember.role.in_(ADMIN_ROLES),
                )
            )
            admin_of = set(rows.all())
            member_of = set((await db.scalars(select(CommunityMember.community_id).where(
                CommunityMember.user_id == viewer.id, CommunityMember.community_id.in_(community_ids)
            ))).all())

    # Репосты личных записей: оригинал показываем, только если смотрящему
    # можно видеть стену его автора (иначе репост был бы «дырой» в приватности)
    originals = [p.repost_of for p in posts if p.repost_of]
    rels = await relations(db, viewer, {o.author_id for o in originals})
    hidden = {o.id for o in originals if (rels[o.author_id].blocked if o.community_id else not post_allowed(rels[o.author_id], o))}

    mention_links = await allowed_mentions(db, (
        (p.id, p.author, f"{p.title}\n{p.text}")
        for p in [*posts, *(post.repost_of for post in posts if post.repost_of)]
    ))

    from app.services.polls import summaries
    poll_data=await summaries(db,[*posts,*originals],viewer)

    def build(p: Post, nested: bool) -> PostOut:
        reaction_post = p.repost_of if p.repost_of and p.community_id is None and not (p.text or p.title or p.media or p.poll) and p.repost_of.id not in hidden else p
        return PostOut(
            id=p.id,
            poll=poll_data.get(p.id),
            allowed_mentions=mention_links.get(p.id, []),
            author=UserPublic.model_validate(p.author),
            text=p.text,
            created_at=p.created_at,
            likes_count=reaction_post.likes_count,
            comments_count=p.comments_count,
            reposts_count=p.reposts_count,
            liked_by_me=reaction_post.id in liked,
            title=p.title,
            disliked_by_me=reaction_post.id in disliked,
            dislikes_count=reaction_post.dislikes_count if viewer is not None and viewer.is_moderator else None,
            media=[MediaOut.model_validate(m) for m in p.media],
            community=CommunityBrief.model_validate(p.community) if p.community else None,
            can_delete=viewer is not None
            and (p.author_id == viewer.id or p.community_id in admin_of or viewer.is_moderator),
            as_community=p.as_community,
            comments_members_only=p.comments_members_only,
            reposts_members_only=p.reposts_members_only,
            can_repost=p.audience is None and (not p.reposts_members_only or p.community_id in member_of),
            is_repost=p.is_repost or p.repost_of_id is not None,
            repost_of=build(p.repost_of, nested=False)
            if nested and p.repost_of and p.repost_of.id not in hidden
            else None,
            repost_unavailable=nested and (p.is_repost or p.repost_of_id is not None)
            and (p.repost_of is None or p.repost_of.id in hidden),
            audience=p.audience,
        )

    return [build(p, nested=True) for p in posts]


async def fetch_page(
    db: AsyncSession,
    stmt: Select,
    start_from: int | None,
    count: int,
    viewer: User | None,
) -> PostPage:
    """Курсорная пагинация: берём посты с id меньше курсора, от новых к старым.

    В отличие от OFFSET, курсор не «съезжает», если пока человек листает,
    сверху появились новые посты: дублей и пропусков не будет.
    """
    if start_from is not None:
        stmt = stmt.where(Post.id < start_from)
    stmt = stmt.options(*POST_LOAD).order_by(Post.id.desc()).limit(count + 1)
    posts = list((await db.scalars(stmt)).all())

    # Запросили на один больше: если он пришёл, значит есть следующая страница.
    next_from = posts[count - 1].id if len(posts) > count else None
    posts = posts[:count]
    return PostPage(items=await serialize_posts(db, posts, viewer), next_from=next_from)


def followees_of(user_id: int):
    return select(Follow.followee_id).where(Follow.follower_id == user_id)


def communities_of(user_id: int):
    return select(CommunityMember.community_id).where(CommunityMember.user_id == user_id)


def feed_communities_of(user_id: int):
    """Сообщества, чьи записи пользователь хочет видеть в ленте."""
    return select(CommunityMember.community_id).where(
        CommunityMember.user_id == user_id, CommunityMember.show_in_feed.is_(True)
    )


def subscriptions_feed_query(user_id: int) -> Select:
    """Лента подписок: мои посты, посты тех, на кого подписан, и посты моих сообществ
    (кроме скрытых из ленты). Записи из чёрного списка не показываем.
    Записи, которые автор открыл, например, только друзьям, — только друзьям."""
    personal = (Post.community_id.is_(None)) & (
        (Post.author_id == user_id)
        | (
            Post.author_id.in_(followees_of(user_id))
            & Post.author_id.in_(visible_authors(user_id))
        )
    )
    return select(Post).where(
        or_(personal, Post.community_id.in_(feed_communities_of(user_id))),
        not_blocked_with(user_id, Post.author_id),
        post_audience_sql(user_id),
    )
