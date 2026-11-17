"""Архив: перенос файлов туда и обратно (без базы данных)."""
import io

import pytest
from PIL import Image

from app.config import settings
from app.models import Media
from app.services import archive, storage


@pytest.fixture
def media_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", str(tmp_path / "uploads"))
    return tmp_path


def photo_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), (40, 120, 200)).save(buf, "WEBP")
    return buf.getvalue()


def test_archive_and_restore_photo(media_dir):
    rel = storage.save_file(photo_bytes())
    m = Media(path=rel, kind="image", width=800, height=600, archived=False)
    archive.archive(m)
    assert m.archived and m.url == "" and m.poster_path  # обложка сделана
    assert not (storage.media_root() / rel).exists() and (storage.archive_root() / rel).exists()
    assert (storage.media_root() / m.poster_path).exists()  # обложка остаётся на сайте
    assert storage.archive_root() == media_dir / "archive"

    archive.restore(m)
    assert not m.archived and m.url == f"/files/{rel}" and m.available_until > archive.now()
    assert (storage.media_root() / rel).exists()

    archive.archive(m)
    storage.delete_rel(rel)
    assert not (storage.archive_root() / rel).exists()
    with pytest.raises(archive.ArchiveError):
        archive.restore(m)


def test_paths_cannot_escape(media_dir):
    assert storage.to_archive("../../etc/passwd") is False
    assert storage.from_archive("../x") is False


def test_restore_across_filesystems_preserves_data(media_dir, monkeypatch):
    from errno import EXDEV
    from pathlib import Path

    rel = storage.save_file(b"video bytes", "mp4")
    assert storage.to_archive(rel)
    source = storage.archive_root() / rel
    original_replace = Path.replace

    def cross_device(path, destination):
        if path == source:
            raise OSError(EXDEV, "cross-device link")
        return original_replace(path, destination)

    monkeypatch.setattr(Path, "replace", cross_device)
    assert storage.from_archive(rel)
    assert (storage.media_root() / rel).read_bytes() == b"video bytes"
    assert not source.exists()
