"""Видео: проверка и обработка через ffmpeg.

Что делаем с каждым загруженным видео:
- проверяем, что это действительно видео и оно не длиннее минуты;
- пережимаем в H.264 + AAC (MP4) — такой формат играет на любом телефоне
  и в любом браузере; самая длинная сторона — до 1280 пикселей;
- удаляем метаданные (в том числе место съёмки с GPS);
- делаем обложку — кадр с начала видео.

Сервер маленький, поэтому видео обрабатываются строго по одному
(остальные ждут в очереди) и с ограничением по потокам процессора.
"""
import array
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

MAX_SECONDS = 60
MAX_VOICE_SECONDS = 10 * 60  # голосовое — до 10 минут
CIRCLE_SIDE = 400  # «кружочек» — квадрат 400×400, круглым его делает сайт
WAVE_BARS = 48
MAX_SIDE_LANDSCAPE = 1280  # горизонтальное видео: ширина до 1280
MAX_SIDE_PORTRAIT = 720  # вертикальное: ширина до 720 (высота тогда до 1280)
TIMEOUT = 600  # секунд на одно видео — с запасом для слабого сервера


class VideoError(Exception):
    """Понятная пользователю причина, почему видео не подошло."""


@dataclass
class Probe:
    duration: float
    width: int
    height: int
    has_audio: bool


def available() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _measure_duration(path: Path) -> float:
    """Запись из браузера (MediaRecorder) часто без длительности в заголовке —
    тогда честно прогоняем файл и смотрим, где он закончился."""
    try:
        err = subprocess.run(
            ["ffmpeg", "-v", "info", "-nostats", "-i", str(path), "-f", "null", "-"],
            capture_output=True, timeout=120,
        ).stderr.decode(errors="ignore")
    except (subprocess.SubprocessError, OSError):
        return 0.0
    times = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if not times:
        return 0.0
    h, m, sec = times[-1]
    return int(h) * 3600 + int(m) * 60 + float(sec)


def probe_audio(path: Path) -> float:
    """Длительность голосового (секунды). Проверяет, что в файле есть звук."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, timeout=30, check=True,
        ).stdout
        info = json.loads(out)
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError):
        raise VideoError("Не удалось прочитать запись")
    if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
        raise VideoError("В записи нет звука")
    try:
        duration = float(info.get("format", {}).get("duration") or 0)
    except ValueError:
        duration = 0.0
    if duration <= 0:
        duration = _measure_duration(path)
    if duration < 0.3:
        raise VideoError("Запись слишком короткая")
    if duration > MAX_VOICE_SECONDS + 1:
        raise VideoError("Голосовое длиннее 10 минут")
    return duration


def transcode_voice(src: Path, dst: Path) -> tuple[float, list[int]]:
    """Голосовое → AAC в .m4a (играет везде, в том числе на iPhone) + «волна» для показа."""
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-map", "0:a:0",
             "-t", str(MAX_VOICE_SECONDS), "-c:a", "aac", "-b:a", "48k", "-ac", "1", "-ar", "32000",
             "-map_metadata", "-1", "-movflags", "+faststart", str(dst)],
            capture_output=True, timeout=TIMEOUT, check=True,
        )
        pcm = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(dst), "-ac", "1", "-ar", "4000", "-f", "s16le", "-"],
            capture_output=True, timeout=120, check=True,
        ).stdout
    except subprocess.TimeoutExpired:
        raise VideoError("Запись обрабатывалась слишком долго")
    except subprocess.CalledProcessError:
        raise VideoError("Не удалось обработать запись")
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    return len(samples) / 4000, waveform(samples)


def waveform(samples, bars: int = WAVE_BARS) -> list[int]:
    """Громкость по кусочкам, 0–100: пики, подогнанные под самый громкий кусок."""
    n = len(samples)
    if n == 0:
        return [0] * bars
    peaks = []
    for i in range(bars):
        chunk = samples[i * n // bars : (i + 1) * n // bars]
        peaks.append(max((abs(x) for x in chunk), default=0))
    top = max(peaks) or 1
    return [round(100 * p / top) for p in peaks]


def probe(path: Path) -> Probe:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, timeout=30, check=True,
        ).stdout
        info = json.loads(out)
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError):
        raise VideoError("Не удалось прочитать файл — это точно видео?")
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise VideoError("В файле нет видео")
    try:
        duration = float(info.get("format", {}).get("duration") or video.get("duration") or 0)
    except ValueError:
        duration = 0.0
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    # Телефоны часто пишут вертикальное видео как горизонтальное + «поверни на 90°»
    rotation = 0
    for side in video.get("side_data_list", []) or []:
        if "rotation" in side:
            rotation = abs(int(side["rotation"]))
    if (video.get("tags") or {}).get("rotate"):
        rotation = abs(int(video["tags"]["rotate"]))
    if rotation in (90, 270):
        width, height = height, width
    if width <= 0 or height <= 0:
        raise VideoError("Не удалось определить размер видео")
    if duration <= 0:
        duration = _measure_duration(path)
    return Probe(duration, width, height, any(s.get("codec_type") == "audio" for s in streams))


def check(p: Probe) -> None:
    if p.duration <= 0:
        raise VideoError("Видео пустое")
    if p.duration > MAX_SECONDS + 0.5:
        raise VideoError(f"Видео длиннее минуты ({int(p.duration)} с). Обрежьте его до {MAX_SECONDS} секунд")


def target_size(width: int, height: int) -> tuple[int, int]:
    """Размер после сжатия: не больше 1280 по длинной стороне, чётные числа (так требует H.264)."""
    limit = MAX_SIDE_LANDSCAPE if width >= height else MAX_SIDE_PORTRAIT
    scale = min(1.0, limit / width)
    w = max(2, int(width * scale) // 2 * 2)
    h = max(2, int(height * scale) // 2 * 2)
    return w, h


def transcode(src: Path, dst: Path, poster: Path, p: Probe, circle: bool = False) -> tuple[int, int, float]:
    """Пережать видео и сделать обложку. Возвращает (ширина, высота, длительность).
    circle=True — «кружочек»: вырезаем квадрат по центру, 400×400."""
    if circle:
        w = h = CIRCLE_SIDE
        vf = f"crop='min(iw,ih)':'min(iw,ih)',scale={w}:{h}"
    else:
        w, h = target_size(p.width, p.height)
        vf = f"scale={w}:{h}"
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(src),
        "-map", "0:v:0", "-map", "0:a:0?",
        "-t", str(MAX_SECONDS),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-profile:v", "baseline",
        "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "96k", "-ac", "2",
        "-map_metadata", "-1",  # без метаданных: место съёмки, модель телефона и т. п.
        "-movflags", "+faststart",  # видео начинает играть до полной загрузки
        "-threads", "2",
        str(dst),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=TIMEOUT, check=True)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", "0.3", "-i", str(dst), "-frames:v", "1", "-q:v", "4", str(poster)],
            capture_output=True, timeout=60, check=True,
        )
    except subprocess.TimeoutExpired:
        raise VideoError("Видео обрабатывалось слишком долго")
    except subprocess.CalledProcessError as e:
        tail = (e.stderr or b"").decode(errors="ignore")[-300:]
        raise VideoError(f"Не удалось обработать видео: {tail.strip() or 'ошибка ffmpeg'}")
    done = probe(dst)
    return done.width, done.height, round(done.duration, 2)
