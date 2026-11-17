"""Обработка видео через настоящий ffmpeg (тест пропускается, если ffmpeg не установлен)."""
import subprocess

import pytest

from app.services import video

pytestmark = pytest.mark.skipif(not video.available(), reason="нет ffmpeg")


def make_clip(path, seconds=2, size="1080x1920", gps=True):
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"testsrc=size={size}:rate=30:duration={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
        "-shortest",
    ]
    if str(path).endswith(".webm"):  # как пишет браузер (MediaRecorder)
        cmd += ["-c:v", "libvpx", "-deadline", "realtime", "-c:a", "libopus"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac"]
    if gps:
        cmd += ["-metadata", "location=+55.7558+037.6173/"]
    subprocess.run([*cmd, str(path)], check=True, capture_output=True)
    return path


def test_target_size():
    assert video.target_size(1920, 1080) == (1280, 720)
    assert video.target_size(1080, 1920) == (720, 1280)
    assert video.target_size(640, 360) == (640, 360)
    w, h = video.target_size(1001, 777)
    assert w % 2 == 0 and h % 2 == 0


def test_transcode_portrait_strips_gps(tmp_path):
    src = make_clip(tmp_path / "in.mp4")
    info = video.probe(src)
    assert (info.width, info.height) == (1080, 1920) and info.has_audio
    video.check(info)
    dst, poster = tmp_path / "out.mp4", tmp_path / "out.jpg"
    w, h, d = video.transcode(src, dst, poster, info)
    assert (w, h) == (720, 1280) and 1.5 < d < 2.5
    assert poster.stat().st_size > 0
    tags = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(dst)],
        capture_output=True, text=True, check=True,
    ).stdout
    assert "location" not in tags and "55.7558" not in tags


def test_too_long_rejected(tmp_path):
    src = make_clip(tmp_path / "long.mp4", seconds=62, size="160x90", gps=False)
    with pytest.raises(video.VideoError, match="длиннее минуты"):
        video.check(video.probe(src))


def test_not_a_video(tmp_path):
    bad = tmp_path / "x.mp4"
    bad.write_bytes(b"definitely not a video")
    with pytest.raises(video.VideoError):
        video.probe(bad)


def browser_like_webm(path, seconds=2):
    """WebM без длительности в заголовке — так бывает у записей из браузера."""
    data = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=size=640x480:rate=30:duration={seconds}",
         "-f", "lavfi", "-i", f"sine=duration={seconds}", "-shortest",
         "-c:v", "libvpx", "-deadline", "realtime", "-c:a", "libopus", "-f", "webm", "pipe:1"],
        capture_output=True, check=True,
    ).stdout
    path.write_bytes(data)
    return path


def test_circle_from_webm_without_duration(tmp_path):
    src = browser_like_webm(tmp_path / "rec.webm")
    info = video.probe(src)
    assert 1.5 < info.duration < 2.6  # длительность нашлась, хотя в заголовке её нет
    w, h, d = video.transcode(src, tmp_path / "c.mp4", tmp_path / "c.jpg", info, circle=True)
    assert (w, h) == (400, 400)


def test_voice_transcode_and_waveform(tmp_path):
    src = tmp_path / "v.ogg"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=1",
         "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-filter_complex", "[0][1]concat=n=2:v=0:a=1,atrim=0:2",
         "-c:a", "libopus", str(src)],
        check=True, capture_output=True,
    )
    assert 1.5 < video.probe_audio(src) < 2.5
    duration, wave = video.transcode_voice(src, tmp_path / "v.m4a")
    assert 1.5 < duration < 2.5 and len(wave) == 48
    assert min(wave[2:20]) > 60 and max(wave[-10:]) < 5  # первая секунда — звук, вторая — тишина


def test_voice_rejects_silence_file(tmp_path):
    bad = make_clip(tmp_path / "x.mp4", seconds=1, size="160x90", gps=False)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(bad), "-an", str(tmp_path / "noaudio.mp4")], check=True)
    with pytest.raises(video.VideoError, match="нет звука"):
        video.probe_audio(tmp_path / "noaudio.mp4")


def test_waveform_shape():
    assert video.waveform([], 4) == [0, 0, 0, 0]
    assert video.waveform([0, 100, -200, 50], 4) == [0, 50, 100, 25]
