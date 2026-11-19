"""Проверка обработки картинок (работает без запуска сервера)."""
import io

import pytest
from PIL import Image

from app.services import images


def make_image(size=(3000, 2000), mode="RGB", fmt="JPEG", exif_orientation=None) -> bytes:
    img = Image.new(mode, size, (120, 170, 220) if mode == "RGB" else (120, 170, 220, 128))
    out = io.BytesIO()
    kwargs = {}
    if exif_orientation:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation  # тег Orientation
        exif[0x8825] = {2: (55.0, 45.0, 0.0)}  # GPS — должен исчезнуть
        kwargs["exif"] = exif
    img.save(out, fmt, **kwargs)
    return out.getvalue()


def test_post_image_resized_to_webp():
    data, w, h = images.process_post_image(make_image((3000, 2000)))
    assert (w, h) == (1600, 1067)
    img = Image.open(io.BytesIO(data))
    assert img.format == "WEBP"
    assert img.size == (w, h)


def test_small_image_not_upscaled():
    _, w, h = images.process_post_image(make_image((300, 200), fmt="PNG"))
    assert (w, h) == (300, 200)


def test_exif_rotation_applied_and_metadata_stripped():
    # Orientation=6: камера держалась вертикально → картинку нужно повернуть
    data, w, h = images.process_post_image(make_image((400, 300), exif_orientation=6))
    assert (w, h) == (300, 400)
    assert not Image.open(io.BytesIO(data)).getexif()


def test_transparency_kept():
    data, _, _ = images.process_post_image(make_image((100, 100), mode="RGBA", fmt="PNG"))
    assert Image.open(io.BytesIO(data)).mode == "RGBA"


def test_avatar_is_square():
    data = images.process_avatar(make_image((1200, 500)))
    assert Image.open(io.BytesIO(data)).size == (images.AVATAR_SIZE, images.AVATAR_SIZE)


def test_not_an_image_rejected():
    with pytest.raises(images.ImageError):
        images.process_post_image(b"MZ\x90\x00 definitely not a picture")


def test_decompression_bomb_rejected(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    with pytest.raises(images.ImageError):
        images.process_post_image(make_image((100, 100), fmt="PNG"))


@pytest.mark.parametrize("orientation", range(1, 9))
def test_all_camera_orientations(orientation):
    from PIL import ImageOps
    original = Image.new("RGB", (80, 60), "red")
    original.paste("blue", (40, 0, 80, 30))
    original.paste("green", (0, 30, 40, 60))
    original.paste("yellow", (40, 30, 80, 60))
    exif = Image.Exif()
    exif[274] = orientation
    source = io.BytesIO()
    original.save(source, "JPEG", exif=exif)
    expected = ImageOps.exif_transpose(Image.open(io.BytesIO(source.getvalue())))
    data, w, h = images.process_post_image(source.getvalue())
    actual = Image.open(io.BytesIO(data))
    assert (w, h) == expected.size
    assert not actual.getexif()
    for x, y in [(10, 10), (w - 10, 10), (10, h - 10), (w - 10, h - 10)]:
        assert max(abs(a-b) for a, b in zip(actual.getpixel((x, y)), expected.getpixel((x, y)))) < 25
