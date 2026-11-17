"""Истории: 24 часа видны выбранным людям (подписчикам, друзьям или «Близким»),
потом уходят в архив автора (services/archive.py). Из архива автор может
достать историю — посмотреть, скачать — или удалить совсем."""
from datetime import datetime, timezone

from app.services.archive import LIFETIME, now  # noqa: F401  (используется роутером)


def aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
