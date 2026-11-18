"""Рекомендации: отбор кандидатов в базе, загрузка сигналов, ранжирование.

Сама «математика» — в features.py, cf.py и ranker.py (без базы данных).
Здесь только достаём данные и собираем страницу.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Comment,
    Like,
    Post,
    PostView,
    RecFeedback,
    RecMute,
    Report,
    User,
    post_media,
)
from app.recommendations.features import COMMENT, LIKE, REPOST, PostInfo, Signals, compute_features
from app.recommendations.ranker import Features, explain, rank
from app.services.posts import POST_LOAD, communities_of, followees_of
from app.services.privacy import not_blocked_with

CANDIDATES_LIMIT = 500  # сколько свежих постов рассматриваем
WINDOW_DAYS = 30  # окно свежести
MIN_CANDIDATES = 50  # если свежих мало (сеть маленькая) — смотрим глубже в историю
AFFINITY_DAYS = 90  # за какой период учитываем лайки, комментарии и репосты
MAX_INTERACTIONS = 200_000
REPORTS_TO_HIDE = 3  # столько открытых жалоб — и пост выпадает из рекомендаций  # потолок загружаемых действий каждого вида (для скорости)


def _aware(dt: datetime) -> datetime:
    # SQLite возвращает время без часового пояса (хотя хранит UTC)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _parse_cursor(cursor: str | None) -> int:
    try:
        return max(0, int(cursor.removeprefix("o:"))) if cursor else 0
    except ValueError:
        return 0


async def _candidate_ids(db: AsyncSession, me: User, since: datetime | None) -> list[int]:
    if not me.rec_people and not me.rec_communities:
        return []  # оба источника выключены в настройках
    followees = followees_of(me.id)
    my_communities = communities_of(me.id)
    liked_by_me = select(Like.post_id).where(Like.user_id == me.id)
    not_interested = select(RecFeedback.post_id).where(RecFeedback.user_id == me.id)
    muted_authors = select(RecMute.author_id).where(
        RecMute.user_id == me.id, RecMute.author_id.is_not(None)
    )
    muted_communities = select(RecMute.community_id).where(
        RecMute.user_id == me.id, RecMute.community_id.is_not(None)
    )
    # Личные записи рекомендуем только у тех, кто открыл их всем
    public_authors = select(User.id).where(
        User.posts_visibility == "everyone", User.profile_visibility == "everyone"
    )
    # Записи, на которые много открытых жалоб, не продвигаем, пока их не проверит модератор
    reported = (
        select(Report.target_id)
        .where(Report.target_type == "post", Report.status == "open")
        .group_by(Report.target_id)
        .having(func.count() >= REPORTS_TO_HIDE)
    )

    stmt = select(Post.id).where(
        Post.author_id != me.id,
        Post.repost_of_id.is_(None),  # рекомендуем оригиналы, а не репосты
        Post.audience.is_(None),  # записи «только для своих» (в т. ч. личные видео по умолчанию) — не рекомендуем
        # Не то, что и так есть в ленте подписок
        not_(and_(Post.community_id.is_(None), Post.author_id.in_(followees))),
        or_(Post.community_id.is_(None), Post.community_id.not_in(my_communities)),
        or_(Post.community_id.is_not(None), Post.author_id.in_(public_authors)),
        Post.id.not_in(liked_by_me),
        Post.id.not_in(not_interested),
        Post.id.not_in(reported),
        Post.author_id.not_in(muted_authors),
        or_(Post.community_id.is_(None), Post.community_id.not_in(muted_communities)),
        not_blocked_with(me.id, Post.author_id),
    )
    if not me.rec_people:
        stmt = stmt.where(Post.community_id.is_not(None))
    if not me.rec_communities:
        stmt = stmt.where(Post.community_id.is_(None))
    if since is not None:
        stmt = stmt.where(Post.created_at >= since)
    rows = await db.scalars(stmt.order_by(Post.id.desc()).limit(CANDIDATES_LIMIT))
    return list(rows.all())


def _interaction_queries(since: datetime):
    """Положительные действия всех людей: (кто, какой пост, вес)."""
    return (
        (select(Like.user_id, Like.post_id).where(Like.created_at >= since), LIKE),
        (select(Comment.author_id, Comment.post_id).where(Comment.created_at >= since), COMMENT),
        (
            select(Post.author_id, Post.repost_of_id).where(
                Post.repost_of_id.is_not(None), Post.created_at >= since
            ),
            REPOST,
        ),
    )


async def load_signals(db: AsyncSession, me: User, now: datetime) -> Signals:
    """Загружает из базы всё, что нужно features.compute_features."""
    since = now - timedelta(days=AFFINITY_DAYS)

    interactions: dict[int, dict[int, float]] = defaultdict(dict)
    for stmt, weight in _interaction_queries(since):
        rows = await db.execute(stmt.limit(MAX_INTERACTIONS))
        for user_id, post_id in rows.all():
            vec = interactions[user_id]
            vec[post_id] = max(vec.get(post_id, 0.0), weight)  # лайк+комментарий = комментарий

    disliked = set(
        (await db.scalars(select(RecFeedback.post_id).where(RecFeedback.user_id == me.id))).all()
    )
    seen = set(
        (
            await db.scalars(
                select(PostView.post_id).where(
                    PostView.user_id == me.id, PostView.source == "recommended"
                )
            )
        ).all()
    )
    followees = set((await db.scalars(followees_of(me.id))).all())

    # Авторы и сообщества постов, с которыми я как-то взаимодействовал
    mine = set(interactions.get(me.id, {})) | disliked | seen
    post_meta: dict[int, tuple[int, int | None]] = {}
    if mine:
        rows = await db.execute(
            select(Post.id, Post.author_id, Post.community_id).where(Post.id.in_(mine))
        )
        post_meta = {pid: (author, community) for pid, author, community in rows.all()}

    # Сколько каждый источник опубликовал за сутки — для понижения «частых авторов»
    rows = await db.execute(
        select(Post.author_id, Post.community_id, func.count())
        .where(Post.created_at >= now - timedelta(hours=24), Post.repost_of_id.is_(None))
        .group_by(Post.author_id, Post.community_id)
    )
    recent: dict[int, int] = defaultdict(int)
    for author, community, n in rows.all():
        recent[-community if community else author] += n

    return Signals(
        me_id=me.id,
        interactions=dict(interactions),
        post_meta=post_meta,
        followees=followees,
        disliked_posts=disliked,
        seen_posts=seen,
        source_recent_posts=dict(recent),
    )


async def load_candidates(db: AsyncSession, post_ids: list[int]) -> list[PostInfo]:
    if not post_ids:
        return []
    rows = await db.execute(
        select(
            Post.id, Post.author_id, Post.community_id, Post.created_at,
            Post.likes_count, Post.comments_count, Post.reposts_count,
        ).where(Post.id.in_(post_ids))
    )
    with_media = set(
        (
            await db.scalars(
                select(post_media.c.post_id).where(post_media.c.post_id.in_(post_ids)).distinct()
            )
        ).all()
    )
    return [
        PostInfo(pid, author, community, _aware(created), likes, comments, reposts, pid in with_media)
        for pid, author, community, created, likes, comments, reposts in rows.all()
    ]


REASON_TEXT = {
    "similar_people": "Нравится людям с похожими интересами",
    "similar_posts": "Похоже на то, что вам понравилось",
    "author": "Вы часто отмечаете записи этого автора",
    "community": "Вам нравятся записи этого сообщества",
    "popular": "Популярно сейчас",
}


async def _reasons(
    db: AsyncSession, me: User, features: dict[int, Features], page_ids: list[int]
) -> dict[int, str]:
    """Текст «почему мне это показали» для каждого поста страницы."""
    codes = {pid: explain(features[pid]) for pid in page_ids}
    friends: dict[int, list[str]] = defaultdict(list)
    need = [pid for pid, code in codes.items() if code == "followee"]
    if need:
        rows = await db.execute(
            select(Like.post_id, User.display_name)
            .join(User, User.id == Like.user_id)
            .where(Like.post_id.in_(need), Like.user_id.in_(followees_of(me.id)))
            .order_by(Like.created_at.desc())
        )
        for pid, name in rows.all():
            friends[pid].append(name)
    result = {}
    for pid, code in codes.items():
        if code == "followee" and friends[pid]:
            names = friends[pid]
            more = f" и ещё {len(names) - 1}" if len(names) > 1 else ""
            # Имя не склоняем (не угадать падеж) — поэтому «Понравилось: Рита»
            result[pid] = f"Понравилось: {names[0]}{more}"
        else:
            result[pid] = REASON_TEXT.get(code, REASON_TEXT["popular"])
    return result


async def recommend(
    db: AsyncSession, me: User, cursor: str | None, count: int
) -> tuple[list[Post], str | None, dict[int, str]]:
    """Страница рекомендаций: (посты, курсор дальше, {post_id: почему показан})."""
    now = datetime.now(timezone.utc)
    ids = await _candidate_ids(db, me, now - timedelta(days=WINDOW_DAYS))
    if len(ids) < MIN_CANDIDATES:
        ids = await _candidate_ids(db, me, None)

    candidates = await load_candidates(db, ids)
    features = compute_features(candidates, await load_signals(db, me, now), now)
    order = rank(features)
    offset = _parse_cursor(cursor)
    page_ids = order[offset : offset + count]
    next_cursor = f"o:{offset + count}" if offset + count < len(order) else None

    if not page_ids:
        return [], None, {}
    reasons = await _reasons(db, me, {f.post_id: f for f in features}, page_ids)
    posts = {
        p.id: p
        for p in (await db.scalars(select(Post).where(Post.id.in_(page_ids)).options(*POST_LOAD))).all()
    }
    return [posts[i] for i in page_ids if i in posts], next_cursor, reasons
