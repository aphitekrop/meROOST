"""Хранение файлов на диске.

Сейчас файлы лежат в папке uploads/ рядом с бэкендом. Когда появится хостинг,
этот модуль можно заменить на S3-хранилище — остальной код не изменится.
"""
from errno import EXDEV
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from uuid import uuid4

from app.config import settings

PUBLIC_PREFIX = "/files/"


def media_root() -> Path:
    root = Path(settings.media_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_file(data: bytes, ext: str = "webp") -> str:
    """Сохраняет файл под случайным именем и возвращает относительный путь.

    Раскладываем по подпапкам из первых двух символов имени, чтобы в одной
    папке не скапливались десятки тысяч файлов.
    """
    name = uuid4().hex
    rel = f"{name[:2]}/{name}.{ext}"
    full = media_root() / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(data)
    return rel


def new_path(ext: str) -> tuple[str, Path]:
    """Свободное случайное имя файла: (относительный путь, полный путь)."""
    name = uuid4().hex
    rel = f"{name[:2]}/{name}.{ext}"
    full = media_root() / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    return rel, full


def delete_rel(rel: str | None) -> None:
    """Удалить файл — где бы он ни был: на сайте или в архиве."""
    if rel:
        delete_by_url(PUBLIC_PREFIX + rel)
        target = _inside(archive_root(), rel)
        if target and target.is_file():
            target.unlink()


def archive_root() -> Path:
    """Закрытая папка архива (рядом с uploads). Веб-сервер её не отдаёт."""
    d = Path(settings.media_dir).resolve().parent / "archive"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _inside(root: Path, rel: str) -> Path | None:
    root = root.resolve()
    target = (root / rel).resolve()
    return target if target.is_relative_to(root) and target != root else None


def _move(rel: str, src_root: Path, dst_root: Path) -> bool:
    src, dst = _inside(src_root, rel), _inside(dst_root, rel)
    if not src or not dst:
        return False
    if src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            src.replace(dst)
        except FileNotFoundError:
            return dst.is_file()
        except OSError as exc:
            if exc.errno != EXDEV:
                raise
            # Copy across mounts, publishing only a complete file.
            temporary = None
            try:
                with src.open("rb") as source, NamedTemporaryFile(dir=dst.parent, delete=False) as target:
                    temporary = Path(target.name)
                    copyfileobj(source, target)
                    # Match the source permissions so the web server can read the restored file.
                    temporary.chmod(src.stat().st_mode & 0o777)
                temporary.replace(dst)
                src.unlink(missing_ok=True)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
    return dst.is_file()


def to_archive(rel: str) -> bool:
    return _move(rel, media_root(), archive_root())


def from_archive(rel: str) -> bool:
    """Вернуть файл из архива на сайт. False — файла нет ни там, ни там."""
    return _move(rel, archive_root(), media_root())


def video_tmp_dir() -> Path:
    """Куда складываются загруженные видео до обработки (рядом с папкой фото)."""
    d = Path(settings.media_dir).resolve().parent / "video_tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def delete_by_url(url: str | None) -> None:
    """Удаляет файл по публичному адресу /files/..., если он наш."""
    if not url or not url.startswith(PUBLIC_PREFIX):
        return
    rel = url.removeprefix(PUBLIC_PREFIX)
    root = media_root().resolve()
    target = (root / rel).resolve()
    # Не даём выйти за пределы папки (защита от путей вида ../../)
    if target.is_relative_to(root) and target.is_file():
        target.unlink()
