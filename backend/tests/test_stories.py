"""Видео в записях и истории: видны только своим, в рекомендации не попадают."""
import io
import subprocess
import time
from datetime import timedelta

import pytest
from PIL import Image
from sqlalchemy import select

from app.services import video
from tests.test_video_units import make_clip


def upload_photo(client, headers) -> dict:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (120, 170, 220)).save(buf, "PNG")
    r = client.post("/media", files={"file": ("p.png", buf.getvalue(), "image/png")}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def upload_video(client, headers, tmp_path) -> dict:
    clip = make_clip(tmp_path / "clip.mp4", seconds=1, size="320x568")
    r = client.post("/media/video", files={"file": ("c.mp4", clip.read_bytes(), "video/mp4")}, headers=headers)
    assert r.status_code == 201, r.text
    media = r.json()
    assert media["kind"] == "video" and media["status"] == "processing"
    for _ in range(100):
        media = client.get(f"/media/{media['id']}", headers=headers).json()
        if media["status"] != "processing":
            break
        time.sleep(0.1)
    assert media["status"] == "ready", media
    assert media["url"].endswith(".mp4") and media["poster_url"].endswith(".jpg")
    return media


def follow(client, who, username):
    assert client.post(f"/users/{username}/follow", headers=who).status_code == 204


def feed_authors(client, headers):
    r = client.get("/stories/feed", headers=headers)
    assert r.status_code == 200, r.text
    return [g["author"]["username"] for g in r.json()]


def test_stories_visibility_views_and_expiry(client, make_user):
    a = make_user("st_author")
    fan = make_user("st_fan")
    friend = make_user("st_friend")
    stranger = make_user("st_stranger")
    follow(client, fan, "st_author")
    follow(client, friend, "st_author")
    follow(client, a, "st_friend")  # взаимная подписка = друзья

    photo = upload_photo(client, a)
    r = client.post("/stories", json={"media_id": photo["id"], "caption": " привет "}, headers=a)
    assert r.status_code == 201, r.text
    public = r.json()
    assert public["audience"] == "followers" and public["caption"] == "привет"
    # Одно фото — одна история
    assert client.post("/stories", json={"media_id": photo["id"]}, headers=a).status_code == 400
    # Чужое фото — нельзя
    assert client.post("/stories", json={"media_id": photo["id"]}, headers=fan).status_code in (400, 403, 404)

    only_friends = client.post(
        "/stories", json={"media_id": upload_photo(client, a)["id"], "audience": "friends"}, headers=a
    ).json()

    assert feed_authors(client, a)[0] == "st_author"
    assert "st_author" in feed_authors(client, fan)
    assert "st_author" not in feed_authors(client, stranger)
    fan_group = next(g for g in client.get("/stories/feed", headers=fan).json() if g["author"]["username"] == "st_author")
    assert [s["id"] for s in fan_group["stories"]] == [public["id"]]  # «только друзьям» подписчик не видит
    assert fan_group["all_seen"] is False and fan_group["stories"][0]["views_count"] is None
    friend_group = next(g for g in client.get("/stories/feed", headers=friend).json() if g["author"]["username"] == "st_author")
    assert len(friend_group["stories"]) == 2

    # Посторонний не может ни посмотреть, ни узнать, есть ли история
    assert client.post(f"/stories/{public['id']}/view", headers=stranger).status_code == 404
    assert client.post(f"/stories/{only_friends['id']}/view", headers=fan).status_code == 404

    assert client.post(f"/stories/{public['id']}/view", headers=fan).status_code == 204
    assert client.post(f"/stories/{public['id']}/view", headers=fan).status_code == 204  # повторно — не ошибка
    fan_group = next(g for g in client.get("/stories/feed", headers=fan).json() if g["author"]["username"] == "st_author")
    assert fan_group["all_seen"] is True

    viewers = client.get(f"/stories/{public['id']}/viewers", headers=a)
    assert viewers.status_code == 200 and [v["user"]["username"] for v in viewers.json()] == ["st_fan"]
    assert client.get(f"/stories/{public['id']}/viewers", headers=fan).status_code == 403
    mine = client.get("/stories/feed", headers=a).json()[0]
    assert {s["id"]: s["views_count"] for s in mine["stories"]}[public["id"]] == 1

    # Блокировка прячет истории
    assert client.post("/users/st_fan/block", headers=a).status_code in (200, 204)
    assert "st_author" not in feed_authors(client, fan)

    # Удаление — только автор
    assert client.delete(f"/stories/{only_friends['id']}", headers=friend).status_code == 404
    assert client.delete(f"/stories/{only_friends['id']}", headers=a).status_code == 204
    assert len(client.get("/stories/feed", headers=friend).json()[0]["stories"]) == 1


def age(client, media_id):
    """Сделать вид, что 24 часа прошли, и запустить архивацию."""
    from app.db import SessionLocal
    from app.models import Media, Story
    from app.services.archive import archive_due, now

    async def run():
        async with SessionLocal() as db:
            m = await db.get(Media, media_id)
            m.available_until = now() - timedelta(minutes=1)
            story = await db.scalar(select(Story).where(Story.media_id == media_id))
            if story:
                story.expires_at = now() - timedelta(minutes=1)
            await db.commit()
            return await archive_due(db)

    return client.portal.call(run)


def test_story_goes_to_authors_archive(client, make_user):
    from app.services import storage

    a = make_user("st_old")
    fan = make_user("st_old_fan")
    follow(client, fan, "st_old")
    photo = upload_photo(client, a)
    story = client.post("/stories", json={"media_id": photo["id"]}, headers=a).json()
    path = story["media"]["url"].removeprefix("/files/")
    assert client.get("/stories/archive", headers=a).json()["items"] == []
    client.post(f"/stories/{story['id']}/view", headers=fan)

    assert age(client, photo["id"]) >= 1
    # С сайта история пропала: ни в кружках, ни по прямой ссылке
    assert client.get("/stories/feed", headers=fan).json() == []
    assert client.post(f"/stories/{story['id']}/view", headers=fan).status_code == 404
    assert not (storage.media_root() / path).exists()
    assert (storage.archive_root() / path).exists()

    # …а у автора — в архиве, с обложкой и счётчиком просмотров
    items = client.get("/stories/archive", headers=a).json()["items"]
    assert [i["id"] for i in items] == [story["id"]]
    assert items[0]["media"]["archived"] is True and items[0]["media"]["url"] == ""
    assert items[0]["media"]["poster_url"] and items[0]["views_count"] == 1
    assert client.get("/stories/archive", headers=fan).json()["items"] == []
    assert client.get(f"/stories/{story['id']}/viewers", headers=a).status_code == 200

    # Достать может только автор; файл возвращается на сайт на 24 часа
    assert client.post(f"/media/{photo['id']}/restore", headers=fan).status_code == 404
    r = client.post(f"/media/{photo['id']}/restore", headers=a)
    assert r.status_code == 200 and r.json()["archived"] is False and r.json()["url"]
    assert r.json()["available_until"]
    assert (storage.media_root() / path).exists()
    assert client.get(f"/files/{path}").status_code == 200
    # Через 24 часа — снова в архив
    age(client, photo["id"])
    assert not (storage.media_root() / path).exists()

    # Удалить из архива совсем
    assert client.delete(f"/stories/{story['id']}", headers=a).status_code == 204
    assert not (storage.archive_root() / path).exists()
    assert client.get("/stories/archive", headers=a).json()["items"] == []


@pytest.mark.skipif(not video.available(), reason="нет ffmpeg")
def test_video_posts_only_for_own_people(client, make_user, tmp_path):
    a = make_user("vid_author")
    fan = make_user("vid_fan")
    stranger = make_user("vid_stranger")
    follow(client, fan, "vid_author")

    clip = upload_video(client, a, tmp_path)
    r = client.post("/posts", json={"text": "моё видео", "media_ids": [clip["id"]]}, headers=a)
    assert r.status_code == 201, r.text
    post = r.json()
    assert post["audience"] == "followers"  # видео — по умолчанию только подписчикам
    assert post["media"][0]["kind"] == "video"

    assert client.get(f"/posts/{post['id']}", headers=fan).status_code == 200
    assert client.get(f"/posts/{post['id']}", headers=stranger).status_code in (403, 404)
    assert client.get(f"/posts/{post['id']}").status_code in (401, 403, 404)
    wall = client.get("/users/vid_author/posts", headers=stranger).json()["items"]
    assert post["id"] not in [p["id"] for p in wall]
    assert post["id"] in [p["id"] for p in client.get("/feed", headers=fan).json()["items"]]

    # В рекомендации не попадает никому
    rec = client.get("/feed/recommended", headers=stranger).json()["items"]
    assert post["id"] not in [p["id"] for p in rec]

    # Репостнуть видео «для своих» нельзя
    r = client.post("/posts", json={"repost_of_id": post["id"]}, headers=fan)
    assert r.status_code in (400, 403), r.text

    # Видео + фото в одной записи и два видео — нельзя; видео в сообществе — нельзя
    clip2 = upload_video(client, a, tmp_path)
    photo = upload_photo(client, a)
    assert client.post("/posts", json={"media_ids": [clip2["id"], photo["id"]]}, headers=a).status_code == 400

    # То же видео — в историю для друзей
    story = client.post("/stories", json={"media_id": clip2["id"], "audience": "friends"}, headers=a)
    assert story.status_code == 201 and story.json()["media"]["kind"] == "video"
    assert "vid_author" not in feed_authors(client, fan)  # fan — подписчик, но не друг

    # Слишком длинное видео не принимается сразу
    long = make_clip(tmp_path / "long.mp4", seconds=62, size="160x90", gps=False)
    r = client.post("/media/video", files={"file": ("l.mp4", long.read_bytes(), "video/mp4")}, headers=a)
    assert r.status_code == 400 and "минуты" in r.json()["detail"]


def conversation(client, a, username):
    return client.post("/conversations/direct", json={"username": username}, headers=a).json()["id"]


@pytest.mark.skipif(not video.available(), reason="нет ffmpeg")
def test_chat_video_archive_restore(client, make_user, tmp_path):
    from app.services import storage

    a = make_user("cv_a")
    b = make_user("cv_b")
    outsider = make_user("cv_out")
    conv = conversation(client, a, "cv_b")
    clip = upload_video(client, a, tmp_path)
    r = client.post(f"/conversations/{conv}/messages", json={"media_ids": [clip["id"]]}, headers=a)
    assert r.status_code == 201, r.text
    media = r.json()["media"][0]
    assert media["kind"] == "video" and media["available_until"] and not media["archived"]
    assert client.get(f"/media/{clip['id']}", headers=b).json()["archived"] is False
    partial = client.get(clip["url"], headers={"Range": "bytes=0-15"})
    assert partial.status_code == 206 and len(partial.content) == 16

    age(client, clip["id"])
    media = client.get(f"/conversations/{conv}/messages", headers=b).json()["items"][-1]["media"][0]
    assert media["archived"] is True and media["url"] == "" and media["poster_url"]
    assert not (storage.media_root() / clip["url"].removeprefix("/files/")).exists()

    # Достать может любой участник чата, посторонний — нет
    assert client.post(f"/media/{clip['id']}/restore", headers=outsider).status_code == 404
    r = client.post(f"/media/{clip['id']}/restore", headers=b)
    assert r.status_code == 200 and r.json()["url"] == clip["url"]
    assert client.get(clip["url"]).status_code == 200


def make_voice(path, seconds=2):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=300:duration={seconds}",
         "-c:a", "libopus", str(path)],
        check=True, capture_output=True,
    )
    return path


@pytest.mark.skipif(not video.available(), reason="нет ffmpeg")
def test_voice_and_circle_messages(client, make_user, tmp_path):
    a = make_user("vc_a")
    b = make_user("vc_b")
    conv = conversation(client, a, "vc_b")

    voice = make_voice(tmp_path / "v.webm")
    r = client.post("/media/voice", files={"file": ("v.webm", voice.read_bytes(), "audio/webm")}, headers=a)
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["kind"] == "voice" and v["url"].endswith(".m4a") and 1.5 < v["duration"] < 2.5
    assert len(v["waveform"]) == 48 and max(v["waveform"]) == 100
    settings_url = f"/conversations/{conv}/settings"
    assert client.put(settings_url, json={"block_voice": True}, headers=b).json()["block_voice"]
    prefs = client.get(f"/conversations/{conv}", headers=a).json()
    assert not prefs["can_send_voice"] and prefs["can_send_circle"]
    assert client.post(f"/conversations/{conv}/messages", json={"media_ids": [v["id"]]}, headers=a).status_code == 403
    assert client.put(settings_url, json={"block_voice": False}, headers=b).status_code == 200
    msg = client.post(f"/conversations/{conv}/messages", json={"media_ids": [v["id"]]}, headers=a).json()
    assert msg["media"][0]["kind"] == "voice" and msg["media"][0]["available_until"] is None  # голосовые не архивируются

    # Голосовое нельзя в запись на стене
    v2 = client.post("/media/voice", files={"file": ("v.webm", voice.read_bytes(), "audio/webm")}, headers=a).json()
    assert client.post("/posts", json={"media_ids": [v2["id"]]}, headers=a).status_code == 400

    clip = make_clip(tmp_path / "c.webm", seconds=1, size="640x480", gps=False)
    r = client.post(
        "/media/video", data={"kind": "circle"},
        files={"file": ("c.webm", clip.read_bytes(), "video/webm")}, headers=a,
    )
    assert r.status_code == 201, r.text
    circle = r.json()
    for _ in range(100):
        circle = client.get(f"/media/{circle['id']}", headers=a).json()
        if circle["status"] != "processing":
            break
        time.sleep(0.1)
    assert circle["kind"] == "circle" and circle["status"] == "ready"
    assert (circle["width"], circle["height"]) == (400, 400)
    assert client.put(settings_url, json={"block_circle": True}, headers=b).json()["block_circle"]
    prefs = client.get(f"/conversations/{conv}", headers=a).json()
    assert prefs["can_send_voice"] and not prefs["can_send_circle"]
    assert client.post(f"/conversations/{conv}/messages", json={"media_ids": [circle["id"]]}, headers=a).status_code == 403
    assert client.put(settings_url, json={"block_circle": False}, headers=b).status_code == 200
    msg = client.post(f"/conversations/{conv}/messages", json={"media_ids": [circle["id"]]}, headers=a).json()
    assert msg["media"][0]["available_until"]  # кружочки уходят в архив, как видео
