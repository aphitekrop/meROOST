"""GIF из каталога KLIPY (замена закрытого в 2026 году Tenor).

Поиск идёт прямо из браузера пользователя (так требуют правила KLIPY),
а к нам в сообщение или комментарий приходит только ссылка на выбранную GIF
и её размеры. Ссылки принимаем только с серверов каталога — чтобы через
«GIF» нельзя было вставить картинку-шпиона с чужого сайта.
"""
from urllib.parse import urlsplit

from fastapi import HTTPException, status

from app.config import settings

MAX_SIDE = 4000


def _allowed_host(host: str) -> bool:
    hosts = [h.strip().lower() for h in settings.gif_media_hosts.split(",") if h.strip()]
    return any(host == h or host.endswith("." + h) for h in hosts)


def validate(url: str, width: int, height: int) -> tuple[str, int, int]:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or not _allowed_host(parts.hostname.lower()):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "GIF можно выбрать только из каталога")
    if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неверный размер GIF")
    return url, width, height
