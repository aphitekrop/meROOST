"""Обработка загруженных картинок.

Что делаем с каждым файлом и зачем:
- проверяем, что это действительно изображение (а не .exe с расширением .jpg);
- поворачиваем по EXIF (иначе фото с телефона ложатся «на бок»);
- уменьшаем до разумного размера, чтобы лента грузилась быстро;
- пересохраняем в WebP — так из файла пропадают метаданные, в том числе
  GPS-координаты, где было сделано фото. Это важно для приватности.
"""
import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

# Защита от «zip-бомб» в картинках: крошечный файл, который при распаковке
# занимает гигабайты памяти. Всё больше ~50 мегапикселей отклоняем.
Image.MAX_IMAGE_PIXELS = 50_000_000

POST_MAX_SIDE = 1600
AVATAR_SIZE = 400


class ImageError(ValueError):
    pass


def _open(data: bytes) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data))
            img.load()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageError("Изображение слишком большое")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ImageError("Файл не похож на изображение")

    img = ImageOps.exif_transpose(img)
    has_alpha = "A" in img.getbands() or "transparency" in img.info
    return img.convert("RGBA" if has_alpha else "RGB")


def _to_webp(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.save(out, "WEBP", quality=85, method=4, exif=b"", xmp=b"", icc_profile=b"")
    return out.getvalue()


def process_post_image(data: bytes) -> tuple[bytes, int, int]:
    """Фото для поста: длинная сторона не больше POST_MAX_SIDE. Возвращает (байты, ширина, высота)."""
    # Keep animation, but re-encode every frame to remove metadata and cap work.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            source = Image.open(io.BytesIO(data))
            if getattr(source, "is_animated", False):
                frames, durations = [], []
                pixels = elapsed = decoded = 0
                if source.n_frames > 300:
                    raise ImageError("В анимации больше 300 кадров")
                for i in range(source.n_frames):
                    source.seek(i)
                    decoded += source.width * source.height
                    if decoded > 100_000_000:
                        raise ImageError("Анимация слишком большая")
                    frame = source.convert("RGBA")
                    frame.thumbnail((POST_MAX_SIDE, POST_MAX_SIDE), Image.Resampling.LANCZOS)
                    pixels += frame.width * frame.height
                    duration = max(20, int(source.info.get("duration", 100) or 100))
                    elapsed += duration
                    if pixels > 50_000_000 or elapsed > 60_000:
                        raise ImageError("Анимация слишком большая или длиннее минуты")
                    frames.append(frame)
                    durations.append(duration)
                out = io.BytesIO()
                frames[0].save(out, "WEBP", save_all=True, append_images=frames[1:],
                               duration=durations, loop=0, quality=85, method=4)
                return out.getvalue(), frames[0].width, frames[0].height
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageError("Изображение слишком большое")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ImageError(str(exc) if isinstance(exc, ImageError) else "Файл не похож на изображение") from exc
    img = _open(data)
    img.thumbnail((POST_MAX_SIDE, POST_MAX_SIDE), Image.Resampling.LANCZOS)
    return _to_webp(img), img.width, img.height


def process_avatar(data: bytes) -> bytes:
    """Аватар: квадрат AVATAR_SIZE×AVATAR_SIZE, обрезанный по центру."""
    img = _open(data)
    img = ImageOps.fit(img, (AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)
    return _to_webp(img)


THUMB_SIDE = 360


def make_thumbnail(data: bytes) -> bytes:
    """Маленькая обложка (JPEG) — для фото-историй в архиве."""
    img = _open(data).convert("RGB")
    img.thumbnail((THUMB_SIDE, THUMB_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=70)
    return out.getvalue()


COVER_SIZE = (1500, 500)


def process_cover(data: bytes) -> bytes:
    """Шапка профиля: 3:1, обрезка по центру (редактор на сайте уже подогнал кадр)."""
    img = _open(data)
    img = ImageOps.fit(img, COVER_SIZE, Image.Resampling.LANCZOS)
    return _to_webp(img)
