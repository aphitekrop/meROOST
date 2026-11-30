"""Проверка фото перед прикреплением к посту или сообщению."""
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import scheduled_media, Media, Story, forum_media, message_media, post_media


KIND_NAMES = {"video": "Видео", "voice": "Голосовое", "circle": "Видеосообщение"}


async def claim_media(
    db: AsyncSession, media_ids: list[int], owner_id: int, *, allow_video: bool = False,
    allow_kinds: tuple[str, ...] = (),
) -> list[int]:
    """Фото и видео должны быть загружены этим пользователем, готовы и ещё нигде не использованы.

    Видео, голосовое и «кружочек» — только по одному и без фото. allow_kinds — что ещё,
    кроме фото, можно прикрепить здесь (allow_video=True — то же, что ("video",)).
    Возвращает id без повторов.
    """
    allowed = set(allow_kinds) | ({"video"} if allow_video else set())
    media_ids = list(dict.fromkeys(media_ids))
    if not media_ids:
        return []

    rows = (
        await db.execute(
            select(Media.kind, Media.status).where(Media.id.in_(media_ids), Media.owner_id == owner_id)
        )
    ).all()
    if len(rows) != len(media_ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Некоторые фото не найдены")
    if any(st == "processing" for _, st in rows):
        raise HTTPException(status.HTTP_409_CONFLICT, "Видео ещё обрабатывается — подождите несколько секунд")
    if any(st != "ready" for _, st in rows):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Это видео не удалось обработать, загрузите другое")
    special = [kind for kind, _ in rows if kind != "image"]
    for kind in special:
        if kind not in allowed:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{KIND_NAMES.get(kind, kind)} сюда прикрепить нельзя")
    if special and len(rows) > 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Видео или голосовое отправляется одно, без фото")

    if await db.scalar(select(func.count()).select_from(Story).where(Story.media_id.in_(media_ids))):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Фото уже где-то прикреплено")
    for link_table in (post_media, message_media, forum_media, scheduled_media):
        used = await db.scalar(
            select(func.count())
            .select_from(link_table)
            .where(link_table.c.media_id.in_(media_ids))
        )
        if used:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Фото уже где-то прикреплено")
    return media_ids
