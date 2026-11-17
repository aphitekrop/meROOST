"""Рекомендации v2: коллаборативная фильтрация, признаки, объяснения и качество.

Не нужна база данных — эти тесты быстрые:
    pytest tests/test_recommendations_v2.py -v
"""
from datetime import datetime, timedelta, timezone

from app.recommendations import cf
from app.recommendations.evaluate import VARIANTS, build_world, evaluate
from app.recommendations.features import PostInfo, Signals, compute_features
from app.recommendations.ranker import Features, explain, rank, score

NOW = datetime(2026, 11, 1, 12, tzinfo=timezone.utc)


# ---------- Коллаборативная фильтрация ----------

def test_similar_users_prefers_shared_taste():
    users = {
        1: {10: 1, 11: 1, 12: 1},  # я
        2: {10: 1, 11: 1, 12: 1, 13: 1},  # вкус как у меня
        3: {10: 1, 50: 1, 51: 1},  # одно совпадение
        4: {60: 1, 61: 1},  # ничего общего
    }
    sims = cf.similar_users(1, users, cf.invert(users))
    assert 4 not in sims
    assert sims[2] > sims[3] > 0


def test_user_based_recommends_what_similar_people_liked():
    users = {1: {10: 1, 11: 1}, 2: {10: 1, 11: 1, 20: 1}, 3: {30: 1}}
    likers = cf.invert(users)
    scores = cf.user_based_scores([20, 30], cf.similar_users(1, users, likers), likers)
    assert scores.get(20, 0) > 0 and scores.get(30, 0) == 0


def test_item_based_finds_neighbor_posts():
    # Посты 10 и 20 лайкают одни и те же люди; я лайкнул 10 → 20 «похож»
    users = {1: {10: 1}, 2: {10: 1, 20: 1}, 3: {10: 1, 20: 1}, 4: {30: 1}}
    scores = cf.item_based_scores([20, 30], 1, users, cf.invert(users))
    assert scores.get(20, 0) > scores.get(30, 0)


# ---------- Признаки ----------

def post(pid, author, hours=1.0, **kw):
    return PostInfo(pid, author, None, NOW - timedelta(hours=hours), **kw)


def test_features_skips_dislikes_and_frequent_posters():
    s = Signals(
        me_id=1,
        interactions={1: {100: 1}},
        post_meta={100: (7, None), 101: (8, None), 102: (8, None), 103: (9, None)},
        followees=set(),
        disliked_posts={103},
        seen_posts={101, 102, 100},
        source_recent_posts={8: 10},
    )
    feats = {f.author_id: f for f in compute_features([post(1, 7), post(2, 8), post(3, 9)], s, NOW)}
    assert feats[7].author_affinity == 1 and feats[7].author_skips == 0  # лайкнутое — не пропуск
    assert feats[8].author_skips == 2 and feats[8].source_recent_posts == 10
    assert feats[9].author_dislikes == 1


def test_frequent_poster_is_lowered():
    calm = Features(1, 1, None, 1.0, likes=10, source_recent_posts=2)
    spammy = Features(2, 2, None, 1.0, likes=10, source_recent_posts=20)
    assert score(spammy) < score(calm) / 2


def test_skips_lower_author():
    assert score(Features(1, 1, None, 1.0, likes=5, author_skips=4)) < score(
        Features(2, 2, None, 1.0, likes=5)
    )


def test_one_community_does_not_fill_the_page():
    same = [Features(i, 100 + i, 5, 1.0, likes=30) for i in range(1, 6)]  # разные авторы, одно сообщество
    other = [Features(10, 1, None, 1.0, likes=20)]
    assert 10 in rank(same + other)[:3]


# ---------- Объяснения ----------

def test_explain_reasons():
    assert explain(Features(1, 1, None, 1.0, followee_likes=3)) == "followee"
    assert explain(Features(1, 1, None, 1.0, cf_user=2.0)) == "similar_people"
    assert explain(Features(1, 1, None, 1.0, cf_item=2.0)) == "similar_posts"
    assert explain(Features(1, 1, None, 1.0, author_affinity=6)) == "author"
    assert explain(Features(1, 1, None, 1.0, likes=100)) == "popular"


# ---------- Качество на симуляции ----------

def test_quality_v2_beats_baselines():
    """Главный тест: персональная лента угадывает лайки заметно лучше популярной.
    Если он упал после правки весов — правка сделала рекомендации хуже."""
    world = build_world(seed=7)
    m = {name: evaluate(world, w, test_users=40)["precision@10"] for name, w in VARIANTS.items()}
    pop, v1, v2 = m["popularity"], m["v1 (подписки)"], m["v2 (полная)"]
    assert v2 > v1 > pop
    assert v2 >= 2.0 * pop, m
    assert v2 >= 1.15 * v1, m
