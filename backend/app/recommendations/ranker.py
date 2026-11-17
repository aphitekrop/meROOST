"""Ранжирование кандидатов в рекомендации. Чистые функции — без базы данных.

Версия 2:  счёт = (априори + релевантность + популярность) × свежесть × множители

  релевантность — насколько пост подходит ИМЕННО ВАМ: похожие люди, похожие посты,
                  лайки ваших подписок;
  популярность  — насколько пост нравится всем (логарифм: 1000 лайков не в 1000 раз
                  лучше одного — иначе вирусные посты задавят всё личное);
  свежесть      — каждые half_life_hours часов вес поста уменьшается вдвое;
  множители     — интерес к автору/сообществу, уже видел, «не интересно»,
                  пролистывания, «частый автор».

Все коэффициенты — в WEIGHTS. Перед тем как их менять, запустите проверку
качества:  python -m app.recommendations.evaluate
"""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Features:
    """Всё, что известно о паре «пользователь — пост» в момент ранжирования."""

    post_id: int
    author_id: int
    community_id: int | None
    age_hours: float
    likes: int = 0
    comments: int = 0
    reposts: int = 0
    followee_likes: int = 0  # сколько людей из моих подписок лайкнули пост
    author_affinity: int = 0  # сколько раз я лайкал/комментировал этого автора
    community_affinity: int = 0  # ...и посты этого сообщества
    has_media: bool = False
    seen: bool = False  # пост уже показывали мне в рекомендациях
    author_dislikes: int = 0  # сколько постов автора я пометил «Не интересно»
    # --- v2 ---
    cf_user: float = 0.0  # «нравится людям с похожими интересами»
    cf_item: float = 0.0  # «похоже на то, что вам понравилось»
    author_skips: int = 0  # посты автора, которые я видел в рекомендациях и не отметил
    source_recent_posts: int = 0  # сколько автор/сообщество опубликовали за сутки

    @property
    def source(self) -> int:
        """Источник для разнообразия: сообщество (отрицательный id) или автор."""
        return -self.community_id if self.community_id else self.author_id


WEIGHTS = {
    # ---- Популярность ----
    "like": 1.0,
    "comment": 2.0,  # комментарий и репост — сильнее лайка: на них тратят больше усилий
    "repost": 3.0,
    "popularity": 0.6,  # вес log(1 + вовлечённость)
    "prior": 1.0,  # стартовый вес любого поста — чтобы у новых был шанс
    # ---- Релевантность (личное) ----
    "followee_like": 1.5,  # «друзьям понравилось» (вес log(1 + число))
    "cf_user": 4.0,  # похожие люди — самый сильный сигнал по офлайн-проверке
    "cf_item": 2.5,  # похожие посты
    # ---- Свежесть ----
    "half_life_hours": 36.0,
    # ---- Множители ----
    # Интерес к автору/сообществу: 1 + k·ln(1 + число взаимодействий).
    # Логарифм — чтобы 50 лайков одному автору не давали 50-кратный перевес.
    "author_affinity": 0.35,
    "community_affinity": 0.25,
    "media_bonus": 1.1,
    "seen_penalty": 0.2,  # уже показанное — сильно ниже, но не исключаем
    "dislike_penalty": 0.5,  # каждое «Не интересно» у автора — его посты вдвое ниже
    "skip_penalty": 0.85,  # каждое пролистывание поста автора (до 6 раз)
    # Частые авторы (как в ленте ВК 2016): кто публикует больше frequent_free
    # постов в сутки, тот понижается — так один источник не заваливает ленту.
    "frequent_free": 3,
    "frequent_penalty": 0.15,
    # Разнообразие: второй пост того же источника на странице × 0.6, третий × 0.36…
    "same_author_decay": 0.6,
}


def engagement(f: Features, w: dict = WEIGHTS) -> float:
    return f.likes * w["like"] + f.comments * w["comment"] + f.reposts * w["repost"]


def relevance_parts(f: Features, w: dict = WEIGHTS) -> dict[str, float]:
    """Из чего складывается личная релевантность — нужно и для счёта, и для объяснения."""
    return {
        "followee": w["followee_like"] * math.log1p(f.followee_likes),
        "similar_people": w["cf_user"] * math.log1p(f.cf_user),
        "similar_posts": w["cf_item"] * math.log1p(f.cf_item),
    }


def score(f: Features, w: dict = WEIGHTS) -> float:
    """Чем больше, тем выше пост в рекомендациях."""
    value = (
        w["prior"]
        + sum(relevance_parts(f, w).values())
        + w["popularity"] * math.log1p(engagement(f, w))
    )
    value *= 0.5 ** (max(f.age_hours, 0.0) / w["half_life_hours"])

    value *= 1.0 + w["author_affinity"] * math.log1p(f.author_affinity)
    value *= 1.0 + w["community_affinity"] * math.log1p(f.community_affinity)
    if f.has_media:
        value *= w["media_bonus"]
    if f.seen:
        value *= w["seen_penalty"]
    if f.author_dislikes:
        value *= w["dislike_penalty"] ** f.author_dislikes
    if f.author_skips:
        value *= w["skip_penalty"] ** min(f.author_skips, 6)
    extra = max(0, f.source_recent_posts - w["frequent_free"])
    value /= 1.0 + w["frequent_penalty"] * extra
    return value


def explain(f: Features, w: dict = WEIGHTS) -> str:
    """Главная причина, почему пост попал в рекомендации:
    followee | similar_people | similar_posts | author | community | popular."""
    parts = relevance_parts(f, w)
    parts["author"] = w["author_affinity"] * 2 * math.log1p(f.author_affinity)
    parts["community"] = w["community_affinity"] * 2 * math.log1p(f.community_affinity)
    best, value = max(parts.items(), key=lambda kv: kv[1])
    return best if value >= 0.5 else "popular"


def rank(candidates: list[Features], w: dict = WEIGHTS) -> list[int]:
    """Возвращает id постов в порядке показа.

    Жадный отбор с разнообразием: на каждом шаге берём пост с лучшим счётом,
    но счёт каждого следующего поста того же источника умножается на
    same_author_decay — так лента не превращается в «стену одного автора».
    """
    base = {f.post_id: score(f, w) for f in candidates}
    remaining = {f.post_id: f for f in candidates}
    shown: dict[int, int] = {}
    order: list[int] = []
    decay = w["same_author_decay"]

    while remaining:
        best_id = max(
            remaining,
            key=lambda pid: (base[pid] * decay ** shown.get(remaining[pid].source, 0), pid),
        )
        src = remaining.pop(best_id).source
        shown[src] = shown.get(src, 0) + 1
        order.append(best_id)
    return order
