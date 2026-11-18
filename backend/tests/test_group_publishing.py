import io
import pytest
from PIL import Image
from tests.test_media import png_bytes, upload


def group(client, owner):
    r = client.post("/communities", headers=owner, json={"slug": "decor_group", "name": "Группа"})
    assert r.status_code == 201, r.text
    return r.json()


def test_group_cover_permissions_and_cleanup(client, make_user):
    owner, visitor = make_user("cover_owner"), make_user("cover_visitor")
    group(client, owner)
    path = "/communities/decor_group/cover"
    files = {"file": ("cover.png", png_bytes(), "image/png")}
    assert client.post(path, headers=visitor, files=files).status_code == 403
    r = client.post(path, headers=owner, files=files)
    assert r.status_code == 200, r.text
    first = r.json()["cover_url"]
    client.cookies.clear()
    response = client.get(first)
    assert response.status_code == 200
    assert Image.open(io.BytesIO(response.content)).size == (1500, 500)
    second = client.post(path, headers=owner, files=files).json()["cover_url"]
    assert second != first and client.get(first).status_code == 404
    assert client.delete(path, headers=visitor).status_code == 403
    assert client.delete(path, headers=owner).json()["cover_url"] is None
    assert client.get(second).status_code == 404
    third = client.post(path, headers=owner, files=files).json()["cover_url"]
    assert client.delete("/communities/decor_group", headers=owner).status_code == 204
    assert client.get(third).status_code == 404


def gif_bytes(durations=(100, 150)):
    out = io.BytesIO()
    Image.new("RGB", (64, 48), "red").save(out, "GIF", save_all=True,
        append_images=[Image.new("RGB", (64, 48), "blue")], duration=durations, loop=0, comment=b"private metadata")
    return out.getvalue()


def test_gif_preserves_animation(client, make_user):
    owner = make_user("gif_owner")
    c = group(client, owner)
    media = upload(client, owner, gif_bytes(), "animation.gif", "image/gif").json()
    r = client.post("/posts", headers=owner, json={"community_id": c["id"], "media_ids": [media["id"]]})
    assert r.status_code == 201, r.text
    client.cookies.clear()
    result = client.get(media["url"])
    animated = Image.open(io.BytesIO(result.content))
    assert animated.is_animated and animated.n_frames == 2
    assert b"private metadata" not in result.content


def test_post_member_permissions_and_repost_bypass(client, make_user):
    owner, member, stranger = make_user("policy_owner"), make_user("policy_member"), make_user("policy_stranger")
    c = group(client, owner)
    client.post("/communities/decor_group/join", headers=member)
    r = client.post("/posts", headers=owner, json={"community_id": c["id"], "text": "Для участников", "comments_members_only": True, "reposts_members_only": True})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert client.get(f"/posts/{pid}", headers=stranger).json()["can_repost"] is False
    assert client.post(f"/posts/{pid}/comments", headers=stranger, json={"text": "Нет"}).status_code == 403
    assert client.post(f"/posts/{pid}/comments", headers=member, json={"text": "Да"}).status_code == 201
    assert client.post("/posts", headers=stranger, json={"repost_of_id": pid}).status_code == 403
    repost = client.post("/posts", headers=member, json={"repost_of_id": pid}).json()
    assert client.post("/posts", headers=stranger, json={"repost_of_id": repost["id"]}).status_code == 403
    assert client.patch(f"/posts/{pid}/permissions", headers=stranger, json={"reposts_members_only": False}).status_code == 403
    assert client.patch(f"/posts/{pid}/permissions", headers=owner, json={"comments_members_only": False, "reposts_members_only": False}).status_code == 200
    assert client.post("/posts", headers=stranger, json={"repost_of_id": pid}).status_code == 201
    client.patch("/communities/decor_group", headers=owner, json={"comments_policy": "nobody"})
    assert client.post(f"/posts/{pid}/comments", headers=member, json={"text": "Общий запрет"}).status_code == 403


def test_rich_reposts_and_publisher_roles(client, make_user):
    owner, member = make_user("publish_owner"), make_user("publish_member")
    original = client.post("/posts", headers=member, json={"text": "Оригинал"}).json()
    c = group(client, owner)
    client.post("/communities/decor_group/join", headers=member)
    assert client.post("/posts", headers=member, json={"text": "От группы", "community_id": c["id"], "as_community": True}).status_code == 403
    photo = upload(client, owner).json()
    r = client.post("/posts", headers=owner, json={"title": "Заголовок", "text": "**Мой пост**", "media_ids": [photo["id"]], "community_id": c["id"], "as_community": True, "repost_of_id": original["id"]})
    assert r.status_code == 201, r.text
    post = r.json()
    assert post["as_community"] and post["title"] == "Заголовок"
    assert post["media"][0]["id"] == photo["id"] and post["repost_of"]["id"] == original["id"]
    assert post["author"]["username"] == "publish_owner"
    assert client.post("/posts", headers=owner, json={"text": "Подмена", "as_community": True}).status_code == 400
    assert client.post("/posts", headers=owner, json={"text": "Личное", "comments_members_only": True}).status_code == 400
    assert client.post("/posts", headers=owner, json={"repost_of_id": original["id"], "community_id": c["id"]}).status_code == 201


def test_gif_duration_limit():
    from app.services.images import ImageError, process_post_image
    with pytest.raises(ImageError, match="длиннее минуты"):
        process_post_image(gif_bytes((31000, 31000)))


def test_group_repost_keeps_own_reactions_and_hides_blocked_original(client, make_user):
    owner, author, reader = make_user("reaction_owner"), make_user("reaction_author"), make_user("reaction_reader")
    c = group(client, owner)
    client.post("/communities/decor_group/join", headers=author)
    original = client.post("/posts", headers=author, json={"text": "Оригинал", "community_id": c["id"]}).json()
    repost = client.post("/posts", headers=owner, json={"community_id": c["id"], "repost_of_id": original["id"], "as_community": True}).json()
    assert client.post(f"/posts/{repost['id']}/like", headers=reader).status_code == 200
    assert client.get(f"/posts/{original['id']}", headers=reader).json()["likes_count"] == 0
    assert client.get(f"/posts/{repost['id']}", headers=reader).json()["likes_count"] == 1
    assert client.post("/users/reaction_author/block", headers=reader).status_code == 204
    hidden = client.get(f"/posts/{repost['id']}", headers=reader).json()
    assert hidden["repost_of"] is None and hidden["repost_unavailable"]
