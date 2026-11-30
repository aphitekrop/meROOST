"""Архив: видео в чатах и истории через 24 часа уходят в закрытую папку.

Зачем: старые видео не висят по прямым ссылкам и не грузятся сами при
прокрутке переписки. Файл при этом не удаляется — по нажатию его можно
достать обратно (POST /media/{id}/restore), посмотреть и скачать.
Через 24 часа после этого он снова уходит в архив.

Какие файлы архивируются: те, у которых задано available_until
(видео и «кружочки» в чатах, фото и видео историй). Видео в записях на стене
и голосовые сообщения остаются на месте.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.models import Media, scheduled_media
from app.services import images, storage

log = logging.getLogger("uvicorn.error")

LIFETIME = timedelta(hours=24)
CHECK_EVERY_SECONDS = 10 * 60


class ArchiveError(Exception):
    pass


def now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_poster(media: Media) -> None:
    """У фото-истории нет обложки — делаем маленькую, чтобы архив был не из пустых квадратов."""
    if media.kind != "image" or media.poster_path or not media.path:
        return
    src = storage.media_root() / media.path
    if not src.is_file():
        return
    try:
        media.poster_path = storage.save_file(images.make_thumbnail(src.read_bytes()), "jpg")
    except Exception:
        log.warning("Не удалось сделать обложку для %s", media.id)


def archive(media: Media) -> None:
    if media.archived or not media.path:
        return
    _ensure_poster(media)
    if not storage.to_archive(media.path):
        return
    media.archived = True
    media.available_until = None


def restore(media: Media) -> None:
    """Достать из архива на 24 часа (или продлить, если уже достали)."""
    if media.archived and not storage.from_archive(media.path):
        raise ArchiveError("Файл больше недоступен")
    media.archived = False
    media.available_until = now() + LIFETIME


async def archive_due(db: AsyncSession) -> int:
    due = (
        await db.scalars(
            select(Media).where(
                Media.available_until.is_not(None),
                Media.available_until <= now(),
                Media.archived.is_(False),
                Media.status == "ready",
                ~Media.id.in_(select(scheduled_media.c.media_id)),
            ).limit(500)
        )
    ).all()
    for media in due:
        await asyncio.to_thread(archive, media)
    if due:
        await db.commit()
    return len(due)


async def archive_loop() -> None:
    while True:
        try:
            async with SessionLocal() as db:
                n = await archive_due(db)
            if n:
                log.info("Отправлено в архив файлов: %s", n)
        except Exception:
            log.exception("Ошибка архивации")
        await asyncio.sleep(CHECK_EVERY_SECONDS)
