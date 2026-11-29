"""Приватность и чёрный список: кто что может видеть и делать.

Все проверки «можно ли» собраны здесь, чтобы правила не расходились
между лентой, профилем, мессенджером и комментариями.
"""
from collections.abc import Iterable

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Block, CloseFriend, Community, Follow, Post, User
from app.realtime import manager
from app.services.audience import LEVELS, Relation

__all__ = ["LEVELS", "Relation"]
from app.services.communities import get_role


# ---------- Блокировки ----------

async def is_blocked(db: AsyncSession, a_id: int, b_id: int) -> bool:
    """Заблокировал ли кто-то из двоих другого (в любую сторону)."""
    found = await db.scalar(
        select(Block.blocker_id).where(
            ((Block.blocker_id == a_id) & (Block.blocked_id == b_id))
            | ((Block.blocker_id == b_id) & (Block.blocked_id == a_id))
        )
    )
    return found is not None


async def block_status(db: AsyncSession, me_id: int, other_id: int) -> tuple[bool, bool]:
    """(я заблокировал его, он заблокировал меня)."""
    rows = await db.execute(
        select(Block.blocker_id).where(
            ((Block.blocker_id == me_id) & (Block.blocked_id == other_id))
            | ((Block.blocker_id == other_id) & (Block.blocked_id == me_id))
        )
    )
    blockers = set(rows.scalars().all())
    return me_id in blockers, other_id in blockers


def not_blocked_with(user_id: int, column):
    """SQL-условие: автор (column) не в чёрном списке у пользователя и не заблокировал его."""
    i_blocked = select(Block.blocked_id).where(Block.blocker_id == user_id)
    blocked_me = select(Block.blocker_id).where(Block.blocked_id == user_id)
    return and_(column.not_in(i_blocked), column.not_in(blocked_me))


async def is_following(db: AsyncSession, follower_id: int, followee_id: int) -> bool:
    return await db.get(Follow, (follower_id, followee_id)) is not None


# ---------- Уровни доступа (что они значат — см. audience.py) ----------

GUEST = Relation()


async def relations(
    db: AsyncSession, viewer: User | None, owner_ids: Iterable[int]
) -> dict[int, Relation]:
    """Отношения смотрящего сразу к нескольким людям — за 4 запроса."""
    ids = set(owner_ids)
    if viewer is None or not ids:
        return {i: GUEST for i in ids}
    v = viewer.id
    following = set((await db.scalars(
        select(Follow.followee_id).where(Follow.follower_id == v, Follow.followee_id.in_(ids))
    )).all())
    followers = set((await db.scalars(
        select(Follow.follower_id).where(Follow.followee_id == v, Follow.follower_id.in_(ids))
    )).all())
    close_of = set((await db.scalars(
        select(CloseFriend.owner_id).where(CloseFriend.friend_id == v, CloseFriend.owner_id.in_(ids))
    )).all())
    rows = await db.execute(
        select(Block.blocker_id, Block.blocked_id).where(
            ((Block.blocker_id == v) & Block.blocked_id.in_(ids))
            | ((Block.blocked_id == v) & Block.blocker_id.in_(ids))
        )
    )
    blocked = {a if b == v else b for a, b in rows.all()}
    return {
        i: Relation(
            is_self=i == v,
            follower=i in following,
            followed_back=i in followers,
            close=i in close_of,
            blocked=i in blocked,
        )
        for i in ids
    }


async def relation(db: AsyncSession, viewer: User | None, owner: User) -> Relation:
    return (await relations(db, viewer, [owner.id]))[owner.id]


def posts_allowed(rel: Relation, author: User) -> bool:
    """Закрытый профиль закрывает и стену."""
    return rel.allows(author.profile_visibility) and rel.allows(author.posts_visibility)


def audience_sql(level_column, viewer_id: int | None):
    """SQL-версия Relation.allows для колонки уровня у users (внутри select(User...))."""
    if viewer_id is None:
        return level_column == "everyone"
    follows = exists().where(Follow.follower_id == viewer_id, Follow.followee_id == User.id)
    back = exists().where(Follow.follower_id == User.id, Follow.followee_id == viewer_id)
    close = exists().where(CloseFriend.owner_id == User.id, CloseFriend.friend_id == viewer_id)
    return or_(
        User.id == viewer_id,
        level_column == "everyone",
        and_(level_column == "followers", or_(follows, close)),
        and_(level_column == "friends", or_(and_(follows, back), close)),
        and_(level_column == "close", close),
    )


def visible_authors(viewer_id: int | None):
    """Подзапрос: чьи личные записи viewer может видеть (без учёта блокировок)."""
    return select(User.id).where(
        audience_sql(User.profile_visibility, viewer_id),
        audience_sql(User.posts_visibility, viewer_id),
    )


# ---------- Записи ----------

async def can_view_profile(db: AsyncSession, viewer: User | None, user: User) -> bool:
    return (await relation(db, viewer, user)).allows(user.profile_visibility)


async def can_view_posts(db: AsyncSession, viewer: User | None, author: User) -> bool:
    """Видит ли viewer личную стену author (записи в сообществах открыты всем)."""
    return posts_allowed(await relation(db, viewer, author), author)


def post_allowed(rel: Relation, post: Post) -> bool:
    """Можно ли видеть конкретную личную запись (стена + ограничение самой записи)."""
    if not posts_allowed(rel, post.author):
        return False
    return post.audience is None or rel.allows(post.audience)


async def ensure_post_visible(db: AsyncSession, viewer: User | None, post: Post) -> None:
    """404 для записи, которую viewer видеть не должен (как будто её нет)."""
    if post.community_id is not None:
        if viewer is not None and await is_blocked(db, viewer.id, post.author_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Пост не найден")
        return
    if not post_allowed(await relation(db, viewer, post.author), post):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пост не найден")


def post_audience_sql(viewer_id: int | None):
    """SQL: ограничение самой записи (Post.audience) пропускает viewer."""
    if viewer_id is None:
        return Post.audience.is_(None)
    follows = exists().where(Follow.follower_id == viewer_id, Follow.followee_id == Post.author_id)
    back = exists().where(Follow.follower_id == Post.author_id, Follow.followee_id == viewer_id)
    close = exists().where(CloseFriend.owner_id == Post.author_id, CloseFriend.friend_id == viewer_id)
    return or_(
        Post.audience.is_(None),
        Post.author_id == viewer_id,
        and_(Post.audience == "followers", or_(follows, close)),
        and_(Post.audience == "friends", or_(and_(follows, back), close)),
        and_(Post.audience == "close", close),
    )


async def comment_permission(db: AsyncSession, user: User, post: Post) -> str | None:
    """None — можно комментировать; иначе текст причины."""
    if await is_blocked(db, user.id, post.author_id):
        return "Вы не можете комментировать записи этого пользователя"
    if post.community_id is not None:
        community = await db.get(Community, post.community_id)
        if post.comments_members_only and await get_role(db, community.id, user.id) is None:
            return "Комментировать эту запись могут только участники группы"
        policy = community.comments_policy
        if policy == "nobody":
            return "Комментарии в этом сообществе отключены"
        if policy == "members" and await get_role(db, community.id, user.id) is None:
            return "Комментировать могут только участники сообщества"
        return None
    if user.id == post.author_id:
        return None
    author = post.author
    if author.comments_from == "nobody":
        return "Автор отключил комментарии"
    if author.comments_from == "followers" and not await is_following(db, user.id, author.id):
        return "Комментировать могут только подписчики автора"
    return None


# ---------- Сообщения ----------

async def message_permission(db: AsyncSession, sender: User, recipient: User) -> str | None:
    """None — sender может написать recipient в личные сообщения; иначе причина."""
    if await is_blocked(db, sender.id, recipient.id):
        return "Вы не можете писать этому пользователю"
    if recipient.messages_from == "nobody":
        return "Пользователь закрыл личные сообщения"
    if recipient.messages_from == "following" and not await is_following(
        db, recipient.id, sender.id
    ):
        return "Пользователь принимает сообщения только от тех, на кого подписан"
    return None


# ---------- «В сети» ----------

def presence_of(user: User) -> tuple[bool, object]:
    """(в сети, когда был) с учётом настройки show_online."""
    if not user.show_online:
        return False, None
    return manager.is_online(user.id), user.last_seen_at


# ---------- Режимы приватности ----------

# «Приватный» аккаунт — по умолчанию у новых: наружу не видно ничего, кроме имени и фото
PRIVATE_PRESET = {
    "profile_visibility": "nobody",
    "posts_visibility": "nobody",
    "achievements_visibility": "nobody",
    "messages_from": "following",
    "comments_from": "nobody",
    "show_online": False,
    "read_receipts": False,
    "searchable": False,
    "discoverable": False,
}
PUBLIC_PRESET = {
    "profile_visibility": "everyone",
    "posts_visibility": "everyone",
    "achievements_visibility": "everyone",
    "messages_from": "everyone",
    "comments_from": "everyone",
    "show_online": True,
    "read_receipts": True,
    "searchable": True,
    "discoverable": False,  # «Возможно знакомы» — только по явному согласию
}


def apply_preset(user: User, mode: str) -> None:
    for key, value in (PRIVATE_PRESET if mode == "private" else PUBLIC_PRESET).items():
        setattr(user, key, value)


def privacy_mode(user: User) -> str:
    """private | public | custom — по текущим настройкам."""
    if all(getattr(user, k) == v for k, v in PRIVATE_PRESET.items()):
        return "private"
    if all(getattr(user, k) == v for k, v in PUBLIC_PRESET.items()):
        return "public"
    return "custom"
