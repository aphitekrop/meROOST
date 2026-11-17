"""Удаление файлов после фиксации удаления аккаунта в БД.

При ошибке диска задание остаётся в очереди. Не читаем пользовательские базы
или резервные копии: у них отдельный регламент ротации.
"""
import asyncio
import logging
from sqlalchemy import or_, select
from app.db import SessionLocal
from app.models import Community, Conversation, FileDeletion, Media, User
from app.services import storage

log = logging.getLogger("uvicorn.error")


async def queue_user_files(db, user):
    media = (await db.scalars(select(Media).where(Media.owner_id == user.id))).all()
    paths = {p for item in media for p in (item.path, item.poster_path) if p}
    # Аватар и обложка хранятся отдельно от таблицы media.
    for url in (user.avatar_url, user.cover_url):
        if url and url.startswith(storage.PUBLIC_PREFIX):
            rel = url.removeprefix(storage.PUBLIC_PREFIX)
            # Профиль мог ссылаться на чужой файл: удаление аккаунта не даёт права удалить его.
            other_media = await db.scalar(select(Media.id).where(
                Media.owner_id != user.id, or_(Media.path == rel, Media.poster_path == rel)).limit(1))
            other_user = await db.scalar(select(User.id).where(User.id != user.id,
                or_(User.avatar_url == url, User.cover_url == url)).limit(1))
            shared = await db.scalar(select(Community.id).where(Community.avatar_url == url).limit(1))
            conversation = await db.scalar(select(Conversation.id).where(Conversation.avatar_url == url).limit(1))
            if not any((other_media, other_user, shared, conversation)):
                paths.add(rel)
    for path in paths:
        db.add(FileDeletion(path=path, area="media"))
    for item in media:
        db.add(FileDeletion(path=f"{item.id}.src", area="video_tmp"))


def _remove(job):
    if job.area == "media":
        storage.delete_rel(job.path)
    elif job.area == "video_tmp":
        target = storage._inside(storage.video_tmp_dir(), job.path)
        if target:
            target.unlink(missing_ok=True)
    else:
        raise ValueError("Неизвестное хранилище")


async def drain(db):
    jobs = (await db.scalars(select(FileDeletion).order_by(FileDeletion.id).limit(500))).all()
    for job in jobs:
        try:
            await asyncio.to_thread(_remove, job)
        except OSError:
            log.warning("Не удалось удалить файл: задание %s будет повторено", job.id)
            continue
        await db.delete(job)
    await db.commit()


async def cleanup_loop():
    while True:
        try:
            async with SessionLocal() as db:
                await drain(db)
        except Exception:
            log.exception("Ошибка очереди удаления файлов")
        await asyncio.sleep(60)
