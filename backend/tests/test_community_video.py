"""Real video processing, community publication, files and moderation."""
import pytest

from app.services import video
from tests.test_stories import upload_video, upload_photo

pytestmark = pytest.mark.skipif(not video.available(), reason="нет ffmpeg")


@pytest.mark.parametrize("kind", ["group", "channel"])
def test_community_video_permissions_visibility_and_moderation(client, make_user, tmp_path, kind):
    owner = make_user("clip_owner")
    member = make_user("clip_member")
    stranger = make_user("clip_stranger")
    community = client.post("/communities", headers=owner, json={"slug": "clip_club", "name": "Видео", "kind": kind}).json()
    base = "/communities/clip_club"
    clip = upload_video(client, member, tmp_path)
    payload = {"community_id": community["id"], "media_ids": [clip["id"]]}
    # Clear the uploader's cookie to test genuinely anonymous file access.
    client.cookies.clear()
    # Unpublished upload is private, including its poster.
    assert client.get(clip["url"]).status_code == 404
    assert client.get(clip["poster_url"]).status_code == 404
    assert client.post("/posts", headers=member, json=payload).status_code == 403
    client.post(base + "/join", headers=member)
    if kind == "channel":
        assert client.post("/posts", headers=member, json=payload).status_code == 403
        client.put(base + "/members/clip_member/role", headers=owner, json={"role": "admin"})
    # Community visibility is fixed, personal audiences must not be accepted here.
    assert client.post("/posts", headers=member, json={**payload, "audience": "followers"}).status_code == 400
    photo = upload_photo(client, member)
    assert client.post("/posts", headers=member, json={**payload, "media_ids": [clip["id"], photo["id"]]}).status_code == 400
    result = client.post("/posts", headers=member, json=payload)
    assert result.status_code == 201, result.text
    post = result.json()
    assert post["audience"] is None
    assert post["media"][0]["kind"] == "video"
    assert client.get(f"/posts/{post['id']}", headers=stranger).status_code == 200
    assert client.get(clip["url"]).status_code == 200
    assert client.get(clip["poster_url"]).status_code == 200
    ranged = client.get(clip["url"], headers={"Range": "bytes=0-31"})
    assert ranged.status_code == 206 and len(ranged.content) == 32
    assert ranged.headers["content-range"].startswith("bytes 0-31/")
    assert post["id"] in [p["id"] for p in client.get(base + "/posts").json()["items"]]
    assert post["id"] in [p["id"] for p in client.get("/feed", headers=owner).json()["items"]]
    assert client.post("/posts", headers=member, json=payload).status_code == 400
    client.patch(base, headers=owner, json={"comments_policy": "members"})
    assert client.post(f"/posts/{post['id']}/comments", headers=stranger, json={"text": "Комментарий"}).status_code == 403
    client.patch(base, headers=owner, json={"comments_policy": "nobody"})
    assert client.post(f"/posts/{post['id']}/comments", headers=member, json={"text": "Комментарий"}).status_code == 403
    assert client.delete(f"/posts/{post['id']}", headers=stranger).status_code == 403
    assert client.delete(f"/posts/{post['id']}", headers=owner).status_code == 204
    client.cookies.clear()
    assert client.get(clip["url"]).status_code == 404
    assert client.get(clip["poster_url"]).status_code == 404


def test_private_personal_video_cannot_be_republished_into_group(client, make_user, tmp_path):
    author = make_user("clip_private")
    community = client.post("/communities", headers=author, json={"slug": "clip_private_group", "name": "Группа"}).json()
    clip = upload_video(client, author, tmp_path)
    personal = client.post("/posts", headers=author, json={"media_ids": [clip["id"]]}).json()
    assert personal["audience"] == "followers"
    assert client.post("/posts", headers=author, json={"community_id": community["id"], "repost_of_id": personal["id"]}).status_code == 400
    assert client.post("/posts", headers=author, json={"community_id": community["id"], "media_ids": [clip["id"]]}).status_code == 400
    client.cookies.clear()
    assert client.get(clip["url"]).status_code == 404


def test_video_can_accompany_rich_repost(client, make_user, tmp_path):
    owner = make_user("rich_clip_owner")
    author = make_user("rich_clip_author")
    original = client.post("/posts", headers=author, json={"text": "Публичный оригинал"}).json()
    c = client.post("/communities", headers=owner, json={"slug": "rich_clip_group", "name": "Группа"}).json()
    clip = upload_video(client, owner, tmp_path)
    result = client.post("/posts", headers=owner, json={"community_id": c["id"], "as_community": True,
        "repost_of_id": original["id"], "title": "Видео к репосту", "media_ids": [clip["id"]]})
    assert result.status_code == 201, result.text
    post = result.json()
    assert post["media"][0]["kind"] == "video" and post["repost_of"]["id"] == original["id"]
    assert post["audience"] is None and post["as_community"]
