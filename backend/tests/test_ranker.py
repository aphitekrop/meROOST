"""Ранжировщик рекомендаций: проверяем, что формула ведёт себя разумно.

Эти тесты не нужна база — их удобно запускать при каждой настройке весов:
    pytest tests/test_ranker.py -v
"""
from app.recommendations.ranker import Features, rank, score


def f(pid, author=1, age=1.0, **kw) -> Features:
    return Features(post_id=pid, author_id=author, community_id=None, age_hours=age, **kw)


def test_popular_beats_unpopular():
    assert score(f(1, likes=10)) > score(f(2, likes=0))


def test_fresh_beats_old_with_same_engagement():
    assert score(f(1, age=1, likes=5)) > score(f(2, age=48, likes=5))


def test_very_popular_old_post_can_beat_fresh_empty_one():
    assert score(f(1, age=24, likes=300)) > score(f(2, age=1, likes=0))


def test_comments_and_reposts_weigh_more_than_likes():
    assert score(f(1, comments=5)) > score(f(2, likes=5))
    assert score(f(1, reposts=5)) > score(f(2, comments=5))


def test_friends_likes_matter():
    """Пост, который лайкнули мои подписки, выше такого же без этого."""
    assert score(f(1, likes=3, followee_likes=2)) > score(f(2, likes=3))


def test_author_i_like_ranks_higher():
    assert score(f(1, author_affinity=5)) > score(f(2, author_affinity=0))


def test_affinity_grows_slowly():
    """50 лайков автору не дают 50-кратного преимущества."""
    ratio = score(f(1, author_affinity=50)) / score(f(2, author_affinity=0))
    assert 1 < ratio < 3


def test_seen_posts_go_down():
    assert score(f(1, likes=10, seen=True)) < score(f(2, likes=10))


def test_rank_orders_by_score():
    posts = [f(1, likes=0), f(2, likes=50, author=2), f(3, likes=10, author=3)]
    assert rank(posts) == [2, 3, 1]


def test_rank_spreads_one_author():
    """Пять популярных постов одного автора не занимают весь верх страницы."""
    one_author = [f(i, author=1, likes=20) for i in range(1, 6)]
    others = [f(10, author=2, likes=14), f(11, author=3, likes=13)]
    top3 = rank(one_author + others)[:3]
    assert {10, 11} & set(top3), "в первой тройке должен быть кто-то кроме автора 1"


def test_rank_keeps_every_candidate():
    posts = [f(i, author=i % 3, likes=i) for i in range(1, 30)]
    assert sorted(rank(posts)) == list(range(1, 30))


def test_not_interested_lowers_author():
    """«Не интересно» у автора — его следующие посты заметно ниже."""
    assert score(f(1, likes=10, author_dislikes=1)) < score(f(2, likes=10)) / 1.5
    assert score(f(1, likes=10, author_dislikes=3)) < score(f(2, likes=10, author_dislikes=1))
