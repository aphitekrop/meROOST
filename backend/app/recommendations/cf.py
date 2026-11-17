"""Коллаборативная фильтрация — главный механизм «угадывания» интересов.

Идея не в том, ЧТО написано в посте, а в том, КТО его лайкает:
  • похожие люди  — те, кто лайкал то же, что и вы; их новые лайки — кандидаты для вас;
  • похожие посты — посты, которые лайкают одни и те же люди; лайкнули один —
    вероятно, понравится и «соседний».

Чистые функции на словарях — без базы данных. Их одинаково используют
и настоящая лента (service.py), и офлайн-проверка качества (evaluate.py).

Обозначения:
  Vector  = {post_id: вес}  — интересы одного человека (лайк 1, комментарий 2, репост 3)
  users   = {user_id: Vector}
  likers  = {post_id: {user_id: вес}}  — «перевёрнутый» users
"""
import math
from collections import defaultdict

Vector = dict[int, float]


def invert(users: dict[int, Vector]) -> dict[int, dict[int, float]]:
    likers: dict[int, dict[int, float]] = defaultdict(dict)
    for user_id, vec in users.items():
        for post_id, w in vec.items():
            likers[post_id][user_id] = w
    return likers


def _norm(vec: Vector) -> float:
    return math.sqrt(sum(w * w for w in vec.values())) or 1.0


def similar_users(
    me_id: int,
    users: dict[int, Vector],
    likers: dict[int, dict[int, float]],
    k: int = 50,
    shrink: float = 3.0,
) -> dict[int, float]:
    """Топ-k людей со вкусом, похожим на мой: {user_id: похожесть 0..1}.

    Похожесть — косинус между векторами интересов. Множитель
    overlap / (overlap + shrink) не даёт случайному единственному общему лайку
    сделать человека «очень похожим»: чем больше общих лайков, тем больше доверия.
    """
    me_vec = users.get(me_id, {})
    if not me_vec:
        return {}
    dot: dict[int, float] = defaultdict(float)
    overlap: dict[int, int] = defaultdict(int)
    for post_id, w in me_vec.items():
        for user_id, wu in likers.get(post_id, {}).items():
            if user_id != me_id:
                dot[user_id] += w * wu
                overlap[user_id] += 1
    me_norm = _norm(me_vec)
    sims = {
        u: d / (me_norm * _norm(users[u])) * overlap[u] / (overlap[u] + shrink)
        for u, d in dot.items()
    }
    return dict(sorted(sims.items(), key=lambda x: x[1], reverse=True)[:k])


def user_based_scores(
    candidates: list[int], neighbors: dict[int, float], likers: dict[int, dict[int, float]]
) -> dict[int, float]:
    """«Нравится людям с похожими интересами»: сумма похожестей соседей, лайкнувших пост."""
    scores = {}
    for post_id in candidates:
        fans = likers.get(post_id, {})
        s = sum(sim * min(fans[u], 3.0) for u, sim in neighbors.items() if u in fans)
        if s:
            scores[post_id] = s
    return scores


def item_based_scores(
    candidates: list[int],
    me_id: int,
    users: dict[int, Vector],
    likers: dict[int, dict[int, float]],
    max_fans: int = 200,
) -> dict[int, float]:
    """«Похоже на то, что вам понравилось»: близость поста к моим лайкнутым.

    Близость постов p и q = (сколько людей лайкнули оба) / √(лайков p · лайков q).
    max_fans — сколько лайкнувших кандидат смотреть максимум (для скорости).
    """
    me_vec = users.get(me_id, {})
    if not me_vec:
        return {}
    scores = {}
    for post_id in candidates:
        fans = [u for u in likers.get(post_id, {}) if u != me_id][:max_fans]
        if not fans:
            continue
        co: dict[int, int] = defaultdict(int)
        for u in fans:
            for q in users.get(u, {}):
                if q in me_vec:
                    co[q] += 1
        s = sum(
            me_vec[q] * c / math.sqrt(len(fans) * max(len(likers.get(q, ())), 1))
            for q, c in co.items()
        )
        if s:
            scores[post_id] = s
    return scores
