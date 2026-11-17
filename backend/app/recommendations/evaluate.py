"""Офлайн-проверка качества рекомендаций на симуляции.

Зачем: «кажется, лента стала лучше» — плохой критерий. Здесь мы строим
искусственную соцсеть, где ЗНАЕМ вкусы каждого человека, прячем часть его
будущих лайков и смотрим, какая версия ленты угадает их точнее.

Запуск:  python -m app.recommendations.evaluate
Меняете веса в ranker.WEIGHTS → запускаете снова → сравниваете цифры.

Как устроен искусственный мир:
  • 8 тем; у каждого человека 1–2 любимые темы;
  • 60 авторов пишут каждый в своей теме, посты распределены по неделе;
  • подписки в основном на людей со схожими интересами (как в жизни);
  • лайк: ~30% на пост любимой темы, ~1.5% на остальные, умноженное на «качество» поста.

Метрики (для каждого проверяемого человека — топ-10 рекомендаций):
  precision@10 — какая доля из 10 показанных ему действительно понравилась;
  recall@10    — какую долю его будущих лайков мы угадали в первой десятке;
  hit rate     — у скольких людей угадан хотя бы один пост.
"""
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.recommendations.features import COMMENT, LIKE, PostInfo, Signals, compute_features
from app.recommendations.ranker import WEIGHTS, rank

TOPICS = 8
USERS = 300
AUTHORS = 60
POSTS_PER_AUTHOR = 8
DAYS = 7
FUTURE_HOURS = 48  # лайки на посты последних двух суток — «будущее», его угадываем
TOP_K = 10


@dataclass
class World:
    now: datetime
    posts: dict[int, PostInfo]
    post_topic: dict[int, int]
    favorites: dict[int, set[int]]
    follows: dict[int, set[int]]
    interactions: dict[int, dict[int, float]]


def build_world(seed: int = 7) -> World:
    rnd = random.Random(seed)
    now = datetime(2026, 11, 1, 12, tzinfo=timezone.utc)
    favorites = {u: set(rnd.sample(range(TOPICS), rnd.choice((1, 2)))) for u in range(USERS)}
    author_topic = {a: next(iter(favorites[a])) for a in range(AUTHORS)}

    by_topic: dict[int, list[int]] = {t: [] for t in range(TOPICS)}
    for u, favs in favorites.items():
        for t in favs:
            by_topic[t].append(u)
    follows: dict[int, set[int]] = {}
    for u in range(USERS):
        same = [v for t in favorites[u] for v in by_topic[t] if v != u]
        chosen = set(rnd.sample(same, min(6, len(same))))
        chosen |= {rnd.randrange(USERS) for _ in range(2)} - {u}
        follows[u] = chosen

    posts: dict[int, PostInfo] = {}
    post_topic: dict[int, int] = {}
    quality: dict[int, float] = {}
    pid = 0
    for a in range(AUTHORS):
        for _ in range(POSTS_PER_AUTHOR):
            pid += 1
            created = now - timedelta(hours=rnd.uniform(0, DAYS * 24))
            posts[pid] = PostInfo(id=pid, author_id=a, community_id=None, created_at=created)
            post_topic[pid] = author_topic[a]
            quality[pid] = rnd.uniform(0.5, 1.5)

    interactions: dict[int, dict[int, float]] = {u: {} for u in range(USERS)}
    for u in range(USERS):
        for p, info in posts.items():
            if info.author_id == u:
                continue
            base = 0.30 if post_topic[p] in favorites[u] else 0.015
            if rnd.random() < base * quality[p]:
                interactions[u][p] = COMMENT if rnd.random() < 0.25 else LIKE
    return World(now, posts, post_topic, favorites, follows, interactions)


VARIANTS = {
    # Только популярность и свежесть — «как у всех»
    "popularity": {**WEIGHTS, "followee_like": 0, "cf_user": 0, "cf_item": 0,
                   "author_affinity": 0, "community_affinity": 0},
    # v1: популярность + лайки подписок + интерес к автору
    "v1 (подписки)": {**WEIGHTS, "cf_user": 0, "cf_item": 0},
    # v2: + похожие люди и похожие посты
    "v2 (полная)": dict(WEIGHTS),
}


def evaluate(world: World, weights: dict, test_users: int = 80) -> dict[str, float]:
    future_cut = world.now - timedelta(hours=FUTURE_HOURS)
    future = {p for p, info in world.posts.items() if info.created_at >= future_cut}
    testers = [u for u in range(AUTHORS, USERS)][:test_users]

    precision = recall = hits = 0.0
    counted = 0
    for u in testers:
        held_out = {p for p in world.interactions[u] if p in future}
        if len(held_out) < 2:
            continue
        # Обучение: всё, кроме будущих лайков проверяемого
        train = dict(world.interactions)
        train[u] = {p: w for p, w in world.interactions[u].items() if p not in future}

        # Счётчики лайков у постов — тоже без его будущих лайков
        def counts(p):
            likes = comments = 0
            for v, vec in train.items():
                w = vec.get(p)
                if w == LIKE:
                    likes += 1
                elif w == COMMENT:
                    likes += 1
                    comments += 1
            return likes, comments

        candidates = []
        for p in future:
            info = world.posts[p]
            if info.author_id == u or info.author_id in world.follows[u]:
                continue  # посты подписок — в ленте подписок, не в рекомендациях
            likes, comments = counts(p)
            candidates.append(PostInfo(p, info.author_id, None, info.created_at, likes, comments))

        meta = {p: (i.author_id, i.community_id) for p, i in world.posts.items()}
        signals = Signals(me_id=u, interactions=train, post_meta=meta, followees=world.follows[u])
        top = rank(compute_features(candidates, signals, world.now), weights)[:TOP_K]
        found = len(set(top) & held_out)
        precision += found / TOP_K
        recall += found / len(held_out)
        hits += 1 if found else 0
        counted += 1

    return {
        "precision@10": precision / counted,
        "recall@10": recall / counted,
        "hit_rate": hits / counted,
        "users": counted,
    }


def main() -> None:
    world = build_world()
    print("Проверка качества рекомендаций на симуляции\n")
    print(f"{'вариант':<16} {'precision@10':>13} {'recall@10':>10} {'hit rate':>9}")
    for name, weights in VARIANTS.items():
        m = evaluate(world, weights)
        print(f"{name:<16} {m['precision@10']:>13.3f} {m['recall@10']:>10.3f} {m['hit_rate']:>9.2f}")
    print(f"\nпроверено пользователей: {m['users']}")


if __name__ == "__main__":
    main()
