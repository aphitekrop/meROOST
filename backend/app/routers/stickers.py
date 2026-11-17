from io import BytesIO
import unicodedata

from fastapi import APIRouter, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.deps import DB, CurrentUser
from app.models import Report, Sticker, StickerCollection, StickerPack, User
from app.schemas import StickerPackOut
from app.services.modnotify import notify_staff
from app.services.ratelimit import per_user

router = APIRouter(prefix="/stickers", tags=["Стикеры"])
MAX_FILES = 20
MAX_BYTES = 2 * 1024 * 1024
SIZE = (512, 512)


def pack_name(value: str) -> tuple[str, str]:
    name = " ".join(unicodedata.normalize("NFKC", value).split())
    if not 2 <= len(name) <= 48 or any(unicodedata.category(char).startswith("C") for char in name):
        raise HTTPException(422, "Название должно содержать от 2 до 48 символов")
    return name, name.casefold()


def normalize_image(data: bytes) -> bytes:
    try:
        with Image.open(BytesIO(data), formats=["PNG", "WEBP"]) as original:
            if original.width * original.height > 8_000_000 or getattr(original, "is_animated", False):
                raise HTTPException(422, "Нужен статичный PNG или WebP до 8 мегапикселей")
            rgba = original.convert("RGBA")
            min_alpha, max_alpha = rgba.getchannel("A").getextrema()
            if max_alpha == 0:
                raise HTTPException(422, "Изображение полностью прозрачное")
            bounds = (480, 480) if min_alpha == 255 else SIZE
            rgba = ImageOps.contain(rgba, bounds, Image.Resampling.LANCZOS)
            square = Image.new("RGBA", SIZE)
            square.paste(rgba, ((SIZE[0] - rgba.width) // 2, (SIZE[1] - rgba.height) // 2))
            stream = BytesIO()
            square.save(stream, "WEBP", lossless=True, method=2)
            return stream.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "Не удалось прочитать PNG или WebP") from None


async def normalize_files(files: list[UploadFile]) -> list[bytes]:
    if not 1 <= len(files) <= MAX_FILES:
        raise HTTPException(422, "Выберите от 1 до 20 стикеров")
    images = []
    for file in files:
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Каждый стикер должен быть не больше 2 МБ")
        images.append(await run_in_threadpool(normalize_image, data))
    return images


async def pack_or_404(db: DB, pack_id: int, *, owner: int | None = None) -> StickerPack:
    pack = await db.get(StickerPack, pack_id)
    if pack is None:
        raise HTTPException(404, "Пак не найден или удалён")
    if owner is not None and pack.owner_id != owner:
        raise HTTPException(403, "Редактировать пак может только его автор")
    return pack


async def pack_out(db: DB, pack: StickerPack, user_id: int) -> StickerPackOut:
    ids = await db.scalars(select(Sticker.id).where(Sticker.pack_id == pack.id).order_by(Sticker.id))
    added = pack.owner_id == user_id or await db.get(StickerCollection, (user_id, pack.id)) is not None
    return StickerPackOut(id=pack.id, name=pack.name, own=pack.owner_id == user_id, added=added, sticker_ids=list(ids))


@router.get("/name")
async def check_name(db: DB, me: CurrentUser, name: str = Query(max_length=80)):
    _, key = pack_name(name)
    return {"available": await db.scalar(select(StickerPack.id).where(StickerPack.name_key == key)) is None}


@router.get("", response_model=list[StickerPackOut])
async def mine(db: DB, me: CurrentUser):
    saved = select(StickerCollection.pack_id).where(StickerCollection.user_id == me.id)
    packs = await db.scalars(
        select(StickerPack).where((StickerPack.owner_id == me.id) | StickerPack.id.in_(saved))
        .order_by(StickerPack.id.desc())
    )
    return [await pack_out(db, pack, me.id) for pack in packs]


@router.post("", status_code=201, response_model=StickerPackOut, dependencies=[per_user("sticker_upload")])
async def create_pack(db: DB, me: CurrentUser, files: list[UploadFile], name: str = Form(max_length=80)):
    name, key = pack_name(name)
    images = await normalize_files(files)
    await db.execute(update(User).where(User.id == me.id).values(id=User.id))
    if await db.scalar(select(func.count()).select_from(StickerPack).where(StickerPack.owner_id == me.id)) >= 5:
        raise HTTPException(409, "Можно создать не больше 5 паков")
    pack = StickerPack(owner_id=me.id, name=name, name_key=key)
    db.add(pack)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Такое название уже занято") from None
    db.add_all(Sticker(pack_id=pack.id, image=image) for image in images)
    db.add(Report(
        reporter_id=me.id, target_user_id=me.id, target_type="sticker_pack", target_id=pack.id,
        reason="review", snapshot=name,
    ))
    await db.commit()
    await notify_staff(db, "Новый стикерпак", name, "/moderation", "mod-reports")
    return await pack_out(db, pack, me.id)


@router.get("/images/{sticker_id}", response_class=Response)
async def sticker_image(sticker_id: int, db: DB):
    image = await db.scalar(select(Sticker.image).where(Sticker.id == sticker_id))
    if image is None:
        raise HTTPException(404, "Стикер удалён")
    return Response(image, media_type="image/webp", headers={
        "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff",
    })


@router.get("/{pack_id}", response_model=StickerPackOut)
async def get_pack(pack_id: int, db: DB, me: CurrentUser):
    return await pack_out(db, await pack_or_404(db, pack_id), me.id)


@router.delete("/{pack_id}", status_code=204)
async def delete_pack(pack_id: int, db: DB, me: CurrentUser):
    pack = await pack_or_404(db, pack_id)
    if pack.owner_id != me.id and not me.is_moderator:
        raise HTTPException(403, "Удалить стикерпак может только автор или модератор")
    await db.delete(pack)
    await db.commit()


@router.put("/{pack_id}/collection", response_model=StickerPackOut)
async def add_pack(pack_id: int, db: DB, me: CurrentUser):
    pack = await pack_or_404(db, pack_id)
    if pack.owner_id != me.id:
        if db.get_bind().dialect.name == "sqlite":
            from sqlalchemy.dialects.sqlite import insert
        else:
            from sqlalchemy.dialects.postgresql import insert
        await db.execute(insert(StickerCollection).values(user_id=me.id, pack_id=pack.id).on_conflict_do_nothing())
        await db.commit()
    return await pack_out(db, pack, me.id)


@router.delete("/{pack_id}/collection", response_model=StickerPackOut)
async def remove_pack_from_collection(pack_id: int, db: DB, me: CurrentUser):
    pack = await pack_or_404(db, pack_id)
    await db.execute(delete(StickerCollection).where(
        StickerCollection.user_id == me.id, StickerCollection.pack_id == pack_id,
    ))
    await db.commit()
    return await pack_out(db, pack, me.id)


@router.post("/{pack_id}/images", response_model=StickerPackOut, dependencies=[per_user("sticker_upload")])
async def add_images(pack_id: int, db: DB, me: CurrentUser, files: list[UploadFile]):
    await pack_or_404(db, pack_id, owner=me.id)
    images = await normalize_files(files)
    locked = await db.execute(update(StickerPack).where(StickerPack.id == pack_id).values(id=StickerPack.id))
    if not locked.rowcount:
        raise HTTPException(404, "Пак удалён")
    count = await db.scalar(select(func.count()).select_from(Sticker).where(Sticker.pack_id == pack_id))
    if count + len(images) > MAX_FILES:
        raise HTTPException(409, "В паке может быть не больше 20 стикеров")
    db.add_all(Sticker(pack_id=pack_id, image=image) for image in images)
    await db.commit()
    return await pack_out(db, await pack_or_404(db, pack_id), me.id)


@router.delete("/{pack_id}/images/{sticker_id}", response_model=StickerPackOut)
async def remove_image(pack_id: int, sticker_id: int, db: DB, me: CurrentUser):
    pack = await pack_or_404(db, pack_id, owner=me.id)
    await db.execute(delete(Sticker).where(Sticker.id == sticker_id, Sticker.pack_id == pack_id))
    await db.commit()
    return await pack_out(db, pack, me.id)


@router.put("/{pack_id}/images/{sticker_id}", response_model=StickerPackOut, dependencies=[per_user("sticker_upload")])
async def replace_image(pack_id: int, sticker_id: int, file: UploadFile, db: DB, me: CurrentUser):
    pack = await pack_or_404(db, pack_id, owner=me.id)
    (image,) = await normalize_files([file])
    updated = await db.execute(update(Sticker).where(
        Sticker.id == sticker_id, Sticker.pack_id == pack.id
    ).values(image=image))
    if not updated.rowcount:
        raise HTTPException(404, "Стикер не найден")
    await db.commit()
    return await pack_out(db, pack, me.id)
