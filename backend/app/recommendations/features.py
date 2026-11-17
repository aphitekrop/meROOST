"""Превращает «сырые» данные о поведении людей в признаки для ранжировщика.

Чистая функция без базы данных: service.py загружает данные из базы,
evaluate.py — генерирует в симуляции, а считается всё одинаково здесь.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from app.recommendations import cf
from app.recommendations.ranker import Features

# Веса взаимодействий: насколько сильно действие говорит «мне интересно»
LIKE, COMMENT, REPOST = 1.0, 2.0, 3.0


@dataclass(frozen=True)
class PostInfo:
    id: int
    author_id: int
    community_id: int | None
    created_at: datetime
    likes: int = 0
    comments: int = 0
    reposts: int = 0
    has_media: bool = False


@dataclass
class Signals:
    """Всё, что известно о поведении людей, для одного зрителя."""

    me_id: int
    # Положительные взаимодействия ВСЕХ людей: {user_id: {post_id: вес}}
    interactions: dict[int, dict[int, float]]
    # Кто автор и сообщество у постов из interactions/disliked/seen: {post_id: (author, community)}
    post_meta: dict[int, tuple[int, int | None]]
    followees: set[int] = field(default_factory=set)
    disliked_posts: set[int] = field(default_factory=set)  # мои «Не интересно»
    seen_posts: set[int] = field(default_factory=set)  # что мне уже показывали в рекомендациях
    # Сколько постов опубликовал источник за сутки: {source: n} (source как в Features.source)
    source_recent_posts: dict[int, int] = field(default_factory=dict)


def _source(author_id: int, community_id: int | None) -> int:
    return -community_id if community_id else author_id


def compute_features(candidates: list[PostInfo], s: Signals, now: datetime) -> list[Features]:
    if not candidates:
        return []
    ids = [p.id for p in candidates]
    likers = cf.invert(s.interactions)
    me_vec = s.interactions.get(s.me_id, {})

    neighbors = cf.similar_users(s.me_id, s.interactions, likers)
    cf_user = cf.user_based_scores(ids, neighbors, likers)
    cf_item = cf.item_based_scores(ids, s.me_id, s.interactions, likers)

    # Мой интерес к авторам и сообществам — по тому, что я лайкал и комментировал
    author_aff: dict[int, int] = defaultdict(int)
    community_aff: dict[int, int] = defaultdict(int)
    for post_id in me_vec:
        author, community = s.post_meta.get(post_id, (None, None))
        if author is not None:
            author_aff[author] += 1
        if community:
            community_aff[community] += 1

    # Минусы автору: «Не интересно» и пролистанные без реакции посты
    dislikes: dict[int, int] = defaultdict(int)
    for post_id in s.disliked_posts:
        author, _ = s.post_meta.get(post_id, (None, None))
        if author is not None:
            dislikes[author] += 1
    skips: dict[int, int] = defaultdict(int)
    for post_id in s.seen_posts - set(me_vec) - s.disliked_posts:
        author, _ = s.post_meta.get(post_id, (None, None))
        if author is not None:
            skips[author] += 1

    result = []
    for p in candidates:
        fans = likers.get(p.id, {})
        result.append(
            Features(
                post_id=p.id,
                author_id=p.author_id,
                community_id=p.community_id,
                age_hours=(now - p.created_at).total_seconds() / 3600,
                likes=p.likes,
                comments=p.comments,
                reposts=p.reposts,
                followee_likes=sum(1 for u in fans if u in s.followees),
                author_affinity=author_aff.get(p.author_id, 0),
                community_affinity=community_aff.get(p.community_id, 0) if p.community_id else 0,
                has_media=p.has_media,
                seen=p.id in s.seen_posts,
                author_dislikes=dislikes.get(p.author_id, 0),
                cf_user=cf_user.get(p.id, 0.0),
                cf_item=cf_item.get(p.id, 0.0),
                author_skips=skips.get(p.author_id, 0),
                source_recent_posts=s.source_recent_posts.get(_source(p.author_id, p.community_id), 0),
            )
        )
    return result
