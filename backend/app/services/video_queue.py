"""Очередь обработки видео: по одному, в фоне, не мешая сайту отвечать.

Загруженный файл лежит в video_tmp/<id>.src, пока ffmpeg его не пережмёт.
Когда видео готово (или не получилось), владелец узнаёт об этом сразу
по WebSocket (событие media), а сайт может и сам спросить GET /media/{id}.
"""
import asyncio
import logging

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Media
from app.realtime import manager
from app.services import storage, video

log = logging.getLogger("uvicorn.error")

_queue: asyncio.Queue[int] | None = None
_light = asyncio.Semaphore(2)  # голосовые — не больше двух одновременно


async def run_heavy(func, *args):
    """Короткая работа ffmpeg (голосовые) в отдельном потоке, с ограничением одновременных."""
    async with _light:
        return await asyncio.to_thread(func, *args)
_worker: asyncio.Task | None = None


def src_path(media_id: int):
    return storage.video_tmp_dir() / f"{media_id}.src"


def enqueue(media_id: int) -> None:
    if _queue is None:
        start()
    _queue.put_nowait(media_id)


async def _process(media_id: int) -> None:
    src = src_path(media_id)
    async with SessionLocal() as db:
        media = await db.get(Media, media_id)
        if media is None:
            src.unlink(missing_ok=True)
            return
        mp4_rel, mp4 = storage.new_path("mp4")
        jpg_rel, jpg = storage.new_path("jpg")
        try:
            if not src.exists():
                raise video.VideoError("Файл видео потерялся при перезапуске сервера — загрузите его ещё раз")
            info = await asyncio.to_thread(video.probe, src)
            width, height, duration = await asyncio.to_thread(video.transcode, src, mp4, jpg, info, media.kind == "circle")
            media.path, media.poster_path = mp4_rel, jpg_rel
            media.width, media.height, media.duration = width, height, duration
            media.status = "ready"
        except Exception as e:
            log.warning("Видео %s не обработано: %s", media_id, e)
            media.status = "failed"
            mp4.unlink(missing_ok=True)
            jpg.unlink(missing_ok=True)
        finally:
            src.unlink(missing_ok=True)
        # После ffmpeg владелец мог удалить аккаунт. Не оставляем результат на диске.
        await db.rollback()
        media = await db.get(Media, media_id)
        if media is None:
            mp4.unlink(missing_ok=True)
            jpg.unlink(missing_ok=True)
            return
        if mp4.is_file():
            media.path, media.poster_path = mp4_rel, jpg_rel
            media.width, media.height, media.duration = width, height, duration
            media.status = "ready"
        else:
            media.status = "failed"
        await db.commit()
        await db.refresh(media)
        from app.schemas import MediaOut

        await manager.send_to_user(
            media.owner_id, {"type": "media", "media": MediaOut.model_validate(media).model_dump(mode="json")}
        )


async def _run() -> None:
    while True:
        media_id = await _queue.get()
        try:
            await _process(media_id)
        except Exception:
            log.exception("Ошибка в очереди видео")
        finally:
            _queue.task_done()


def start() -> None:
    global _queue, _worker
    if _worker is None or _worker.done():
        _queue = asyncio.Queue()
        _worker = asyncio.create_task(_run())


async def resume_after_restart() -> None:
    """Видео, которые обрабатывались в момент перезапуска, — снова в очередь."""
    start()
    async with SessionLocal() as db:
        ids = (await db.scalars(select(Media.id).where(Media.status == "processing"))).all()
    for media_id in ids:
        enqueue(media_id)


async def wait_idle() -> None:
    """Дождаться, пока очередь опустеет (для тестов)."""
    if _queue is not None:
        await _queue.join()
