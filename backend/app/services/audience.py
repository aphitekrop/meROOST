"""Кто кем приходится и что из этого следует — без базы данных (легко тестировать).

Уровни доступа:
  everyone  — все, даже гости без аккаунта
  followers — подписчики (и «Близкие»)
  friends   — друзья: подписаны друг на друга (и «Близкие»)
  close     — только мой список «Близкие»
  nobody    — только я
Заблокированные не видят ничего, кроме имени.
"""
from dataclasses import dataclass

LEVELS = ("everyone", "followers", "friends", "close", "nobody")


@dataclass(frozen=True)
class Relation:
    """Кем смотрящий приходится владельцу данных."""

    is_self: bool = False
    follower: bool = False  # смотрящий подписан на владельца
    followed_back: bool = False  # владелец подписан на смотрящего
    close: bool = False  # смотрящий в «Близких» у владельца
    blocked: bool = False  # блокировка в любую сторону

    @property
    def friend(self) -> bool:
        return self.follower and self.followed_back

    def allows(self, level: str) -> bool:
        if self.is_self:
            return True
        if self.blocked:
            return False
        if level == "everyone":
            return True
        if level == "followers":
            return self.follower or self.close
        if level == "friends":
            return self.friend or self.close
        if level == "close":
            return self.close
        return False  # nobody и неизвестные значения — закрыто
