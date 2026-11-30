import logging
import shutil
from errno import EDQUOT, ENOSPC
from uuid import uuid4

from typing import Literal

from fastapi import APIRouter, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.deps import DB, CurrentUser, MessengerUser
from app.models import ConversationMember, Media, Message, Story, message_media
from app.schemas import GifConfig, MediaOut, UserMe
from app.services import archive, images, storage, video, video_queue
from app.services.ratelimit import per_user

router = APIRouter(tags=["Фото"])
log = logging.getLogger(__name__)


async def read_upload(file: UploadFile) -> bytes:
    # Быстрый отсев явно не-картинок. Настоящая проверка — при открытии в Pillow.
    if file.content_type and not file.content_type.startswith("image/"):
        raise HTTPException(415, "Можно загружать только изображения (JPEG, PNG, WebP, GIF)")
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Файл больше {settings.max_upload_mb} МБ")
    if not data:
        raise HTTPException(400, "Пустой файл")
    return data


async def process_image(func, data: bytes):
    # Обработка картинки нагружает процессор. Выполняем её в отдельном потоке,
    # чтобы сервер в это время продолжал отвечать другим пользователям.
    try:
        return await run_in_threadpool(func, data)
    except images.ImageError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))


@router.post(
    "/media", response_model=MediaOut, status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("upload")],
)
async def upload_photo(file: UploadFile, me: CurrentUser, db: DB):
    """Загрузить фото. Вернёт id — его передают в media_ids при создании поста."""
    data = await read_upload(file)
    webp, width, height = await process_image(images.process_post_image, data)
    path = await run_in_threadpool(storage.save_file, webp)

    media = Media(owner_id=me.id, path=path, width=width, height=height)
    db.add(media)
    await db.commit()
    await db.refresh(media)
    return media


async def _receive(file: UploadFile, limit_mb: int, what: str):
    """Сохранить загружаемый файл во временный, не держа его целиком в памяти."""
    limit = limit_mb * 1024 * 1024
    tmp = None
    size = 0
    try:
        tmp = storage.video_tmp_dir() / f"upload-{uuid4().hex}"
        with tmp.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"{what} больше {limit_mb} МБ")
                out.write(chunk)
        if size == 0:
            raise HTTPException(400, "Пустой файл")
    except OSError as e:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        if e.errno in (ENOSPC, EDQUOT):
            raise HTTPException(507, "На диске сервера недостаточно места для загрузки записи.") from e
        raise
    except BaseException:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        raise
    return tmp


def _need_ffmpeg():
    if not video.available():
        raise HTTPException(503, "На сервере не установлен ffmpeg — видео и голосовые пока недоступны")


@router.post(
    "/media/video", response_model=MediaOut, status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("video")],
)
async def upload_video(file: UploadFile, me: CurrentUser, db: DB, kind: Literal["video", "circle"] = Form("video")):
    """Загрузить видео до минуты (kind=circle — «кружочек» для чата). Ответ приходит сразу
    со status=processing, а сервер в фоне пережимает видео. Готовность — GET /media/{id}
    или событие media по WebSocket."""
    _need_ffmpeg()
    if file.content_type and not file.content_type.startswith("video/"):
        raise HTTPException(415, "Это не видео")
    tmp = await _receive(file, settings.max_video_mb, "Видео")
    try:
        info = await run_in_threadpool(video.probe, tmp)
        video.check(info)
    except video.VideoError as e:
        tmp.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise

    side = video.CIRCLE_SIDE
    media = Media(
        owner_id=me.id, path="", kind=kind, status="processing", duration=round(info.duration, 2),
        width=side if kind == "circle" else info.width, height=side if kind == "circle" else info.height,
    )
    db.add(media)
    await db.commit()
    await db.refresh(media)
    shutil.move(tmp, video_queue.src_path(media.id))
    video_queue.enqueue(media.id)
    return media


@router.post(
    "/media/voice", response_model=MediaOut, status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("voice")],
)
async def upload_voice(file: UploadFile, me: CurrentUser, db: DB):
    """Голосовое сообщение до 10 минут. Готово сразу: звук обрабатывается за доли секунды."""
    _need_ffmpeg()
    ctype = (file.content_type or "").split(";", 1)[0].strip().lower()
    if ctype and not (ctype.startswith("audio/") or ctype in ("video/webm", "video/mp4", "application/octet-stream")):
        raise HTTPException(415, "Это не аудиозапись")
    tmp = await _receive(file, 20, "Запись")
    rel, dst = storage.new_path("m4a")
    try:
        await run_in_threadpool(video.probe_audio, tmp)
        duration, wave = await video_queue.run_heavy(video.transcode_voice, tmp, dst)
    except video.VideoError as e:
        dst.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    finally:
        tmp.unlink(missing_ok=True)
    media = Media(
        owner_id=me.id, path=rel, width=0, height=0, kind="voice", status="ready",
        duration=round(duration, 2), waveform_raw=",".join(map(str, wave)),
    )
    db.add(media)
    await db.commit()
    await db.refresh(media)
    return media


@router.get("/media/{media_id}", response_model=MediaOut)
async def get_media(media_id: int, me: MessengerUser, db: DB):
    """Своё фото или видео — например, проверить, обработалось ли видео."""
    media = await db.get(Media, media_id)
    community_story = await db.scalar(select(Story).where(Story.media_id == media_id, Story.community_id.is_not(None)))
    if media is None or (community_story is not None and not await _can_restore(db,media,me)) or (media.owner_id != me.id and not await _can_restore(db, media, me)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Не найдено")
    return media


async def _can_restore(db, media: Media, me) -> bool:
    """Достать из архива может тот, кто и так мог это видеть:
    история — только её автор; видео из чата — участники этого чата."""
    story = await db.scalar(select(Story).where(Story.media_id == media.id))
    if story is not None:
        from app.services.stories import can_manage
        return await can_manage(db, story, me)
    conversation_id = await db.scalar(
        select(Message.conversation_id)
        .join(message_media, message_media.c.message_id == Message.id)
        .where(message_media.c.media_id == media.id)
    )
    if conversation_id is None:
        return False
    return await db.get(ConversationMember, (conversation_id, me.id)) is not None


@router.post("/media/{media_id}/restore", response_model=MediaOut, dependencies=[per_user("restore")])
async def restore_media(media_id: int, me: MessengerUser, db: DB):
    """Достать видео или историю из архива на 24 часа — посмотреть и скачать."""
    media = await db.get(Media, media_id)
    if media is None or media.available_until is None and not media.archived or not await _can_restore(db, media, me):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Не найдено")
    try:
        await run_in_threadpool(archive.restore, media)
    except archive.ArchiveError as e:
        raise HTTPException(status.HTTP_410_GONE, str(e)) from e
    except OSError as e:
        log.exception("Could not restore archived media %s", media_id)
        if e.errno in (ENOSPC, EDQUOT):
            raise HTTPException(507, "На диске сервера недостаточно места для восстановления файла.") from e
        raise HTTPException(503, "Сервер не смог восстановить файл. Проверьте доступ к хранилищу или попробуйте позже.") from e
    await db.commit()
    await db.refresh(media)
    return media


async def save_avatar(file: UploadFile) -> str:
    """Загрузить квадратный аватар и вернуть его адрес /files/...
    Используется для аватаров пользователей, сообществ и групповых чатов."""
    data = await read_upload(file)
    webp = await process_image(images.process_avatar, data)
    path = await run_in_threadpool(storage.save_file, webp)
    return storage.PUBLIC_PREFIX + path


@router.post("/users/me/avatar", response_model=UserMe)
async def upload_avatar(file: UploadFile, me: CurrentUser, db: DB):
    new_url = await save_avatar(file)
    old_url = me.avatar_url
    me.avatar_url = new_url
    await db.commit()
    await db.refresh(me)
    await run_in_threadpool(storage.delete_by_url, old_url)  # старый аватар больше не нужен
    return me


@router.delete("/users/me/avatar", response_model=UserMe)
async def delete_avatar(me: CurrentUser, db: DB):
    old_url = me.avatar_url
    me.avatar_url = None
    await db.commit()
    await db.refresh(me)
    await run_in_threadpool(storage.delete_by_url, old_url)
    return me


@router.post("/users/me/cover", response_model=UserMe)
async def upload_cover(file: UploadFile, me: CurrentUser, db: DB):
    """Шапка профиля: картинка приводится к формату 3:1."""
    data = await read_upload(file)
    webp = await process_image(images.process_cover, data)
    path = await run_in_threadpool(storage.save_file, webp)
    new_url = storage.PUBLIC_PREFIX + path
    old_url = me.cover_url
    me.cover_url = new_url
    await db.commit()
    await db.refresh(me)
    await run_in_threadpool(storage.delete_by_url, old_url)
    return me


@router.delete("/users/me/cover", response_model=UserMe)
async def delete_cover(me: CurrentUser, db: DB):
    old_url = me.cover_url
    me.cover_url = None
    await db.commit()
    await db.refresh(me)
    await run_in_threadpool(storage.delete_by_url, old_url)
    return me


@router.get("/gifs/config", response_model=GifConfig, tags=["GIF"])
async def gif_config():
    """Подключён ли каталог GIF. Ключ отдаётся браузеру: по правилам KLIPY
    поиск идёт напрямую из приложения пользователя."""
    key = settings.klipy_api_key or None
    return GifConfig(enabled=bool(key), key=key)
