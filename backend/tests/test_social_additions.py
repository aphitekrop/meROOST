"""Regression coverage for the new account and discussion features."""
from io import BytesIO

from PIL import Image, PngImagePlugin

from tests.test_media import upload
from tests.test_security import set_role


def test_reply_reaction_and_repost_target(client, make_user):
    author = make_user("update_post_author")
    reader = make_user("update_post_reader")

    post = client.post("/posts", json={"text": "Discussion"}, headers=author).json()
    post_url = f"/posts/{post['id']}"
    comments = f"{post_url}/comments"
    top = client.post(comments, json={"text": "Question"}, headers=reader).json()
    reply = client.post(comments, json={"text": "Answer", "parent_id": top["id"]}, headers=author)
    assert reply.status_code == 201, reply.text
    assert reply.json()["parent_id"] == top["id"]
    assert reply.json()["reply_to_username"] == "update_post_reader"
    notices = client.get("/notifications", params={"kind": "reply"}, headers=reader).json()["items"]
    assert notices[0]["comment_text"] == "Answer"
    url = f"{comments}/{top['id']}/reaction"
    assert client.put(url, json={"value": 1}, headers=author).json()["likes_count"] == 1
    result = client.put(url, json={"value": -1}, headers=author).json()
    assert (result["likes_count"], result["dislikes_count"], result["my_reaction"]) == (0, 1, -1)
    assert client.get(comments, headers=reader).json()["items"][0]["my_reaction"] == 0
    assert client.put(url, json={"value": 0}, headers=author).json()["dislikes_count"] == 0
    assert client.delete(f"{comments}/{top['id']}", headers=reader).status_code == 204
    assert client.get(comments).json()["items"][0]["parent_id"] is None

    repost = client.post("/posts", json={"repost_of_id": post["id"]}, headers=reader).json()
    quote = client.post("/posts", json={"repost_of_id": post["id"], "text": "My view"}, headers=reader).json()
    repost_url = f"/posts/{repost['id']}"
    assert client.post(f"{repost_url}/like", headers=reader).json()["repost_of"]["likes_count"] == 1
    assert client.get(post_url).json()["likes_count"] == 1
    assert client.post(f"/posts/{quote['id']}/like", headers=author).json()["likes_count"] == 1
    assert client.get(post_url).json()["likes_count"] == 1
    assert client.delete(f"{repost_url}/like", headers=reader).json()["likes_count"] == 0
    assert client.get(post_url).json()["likes_count"] == 0


def test_wall_visibility_appearance_and_community_limit(client, make_user):
    owner = make_user("update_wall_owner")
    viewer = make_user("update_wall_viewer")
    media_id = upload(client, owner).json()["id"]
    assert client.post("/posts", json={"media_ids": [media_id]}, headers=owner).status_code == 201
    assert client.put(f"/wall/media/{media_id}", headers=owner).status_code == 204
    assert client.put(f"/wall/media/{media_id}", headers=owner).status_code == 204
    wall = "/wall/update_wall_owner"
    assert len(client.get(wall, headers=owner).json()["items"]) == 1
    assert client.get(wall, headers=viewer).json()["items"] == []
    appearance = {"options": {"style": "space", "font": "mono", "tintStatus": True, "scale": 1.25, "dim": 0.35}, "photo": None}
    assert client.patch("/settings", json={"wall_public": True, "appearance": appearance}, headers=owner).status_code == 200
    assert client.get("/settings", headers=owner).json()["appearance"] == appearance
    assert len(client.get(wall, headers=viewer).json()["items"]) == 1
    assert client.patch("/settings", json={"posts_visibility": "nobody"}, headers=owner).status_code == 200
    assert client.get(wall, headers=viewer).json()["items"] == []
    assert client.delete(f"/wall/media/{media_id}", headers=owner).status_code == 204
    assert client.get(wall, headers=owner).json()["items"] == []

    for i in range(10):
        result = client.post("/communities", headers=owner, json={"slug": f"update_forum_{i}", "name": "Test group", "kind": "group"})
        assert result.status_code == 201, result.text
    result = client.post("/communities", headers=owner, json={"slug": "update_limit", "name": "Limit", "kind": "group"})
    assert result.status_code == 409, result.text
    forums = client.get("/communities", params={"kind": "group", "q": "update_forum"}).json()
    assert len(forums) == 10 and all(forum["kind"] == "group" for forum in forums)


def test_sticker_pack_lifecycle_and_review_history(client, make_user):
    owner = make_user("update_sticker_owner")
    viewer = make_user("update_sticker_viewer")
    mod = make_user("update_sticker_mod")
    set_role("update_sticker_mod", "moderator")
    source = Image.new("RGBA", (80, 40), (255, 0, 0, 0))
    source.paste((255, 0, 0, 255), (0, 0, 40, 40))
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("sample", "metadata to remove")
    file = BytesIO()
    source.save(file, "PNG", pnginfo=metadata)
    image = [("files", ("test.png", file.getvalue(), "image/png"))]
    invalid = [("files", ("test.png", b"not an image", "image/png"))]
    assert client.post("/stickers", headers=owner, data={"name": "Fake file"}, files=invalid).status_code == 422
    created = client.post("/stickers", headers=owner, data={"name": "Cosmic Cats"}, files=image)
    assert created.status_code == 201, created.text
    pack = created.json()
    pack_id = pack["id"]
    assert client.get("/stickers/name", headers=viewer, params={"name": "cosmic cats"}).json() == {"available": False}
    assert client.post("/stickers", headers=viewer, data={"name": "COSMIC CATS"}, files=image).status_code == 409
    assert client.get("/stickers", headers=owner).json()[0]["id"] == pack_id
    for i in range(4):
        response = client.post("/stickers", headers=owner, data={"name": f"Extra pack {i}"}, files=image)
        assert response.status_code == 201, response.text
    response = client.post("/stickers", headers=owner, data={"name": "Sixth pack"}, files=image)
    assert response.status_code == 409, response.text
    sticker_id = pack["sticker_ids"][0]
    image_url = f"/stickers/images/{sticker_id}"
    loaded = client.get(image_url)
    assert loaded.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(loaded.content)) as normalized:
        assert normalized.size == (512, 512)
        assert normalized.getchannel("A").getextrema() == (0, 255)
        assert "sample" not in normalized.info
    cid = client.post("/conversations/direct", headers=owner, json={"username": "update_sticker_viewer"}).json()["id"]
    sent = client.post(f"/conversations/{cid}/messages", headers=owner, json={"sticker_id": sticker_id})
    assert sent.status_code == 201, sent.text
    assert sent.json()["sticker_pack_id"] == pack_id
    assert client.put(f"/stickers/{pack_id}/collection", headers=viewer).json()["added"]
    assert client.get("/stickers", headers=viewer).json()[0]["id"] == pack_id
    removed = client.delete(f"/stickers/{pack_id}/collection", headers=viewer)
    assert removed.status_code == 200 and not removed.json()["added"]
    assert not any(item["id"] == pack_id for item in client.get("/stickers", headers=viewer).json())
    assert client.get(image_url).status_code == 200
    assert client.put(f"/stickers/{pack_id}/collection", headers=viewer).json()["added"]
    assert client.post(f"/stickers/{pack_id}/images", headers=viewer, files=image).status_code == 403
    edited = client.post(f"/stickers/{pack_id}/images", headers=owner, files=image).json()
    new_id = edited["sticker_ids"][-1]
    assert client.delete(f"/stickers/{pack_id}/images/{new_id}", headers=owner).json()["sticker_ids"] == [sticker_id]

    target = {"target_type": "sticker_pack", "target_id": pack_id}
    queue = client.get("/moderation/reports", headers=mod).json()
    assert any(item["target_type"] == "sticker_pack" and item["reasons"] == {"review": 1} for item in queue)
    assert client.post("/reports", headers=viewer, json={**target, "reason": "other"}).status_code == 201
    resolved = client.post("/moderation/resolve", headers=mod, json={**target, "action": "remove", "reason": "Нарушение правил: материал стикерпака"})
    assert resolved.status_code == 204, resolved.text
    assert client.get(image_url).status_code == 404
    assert client.get(f"/stickers/{pack_id}", headers=viewer).status_code == 404
    done = client.get("/moderation/reports", params={"status": "done"}, headers=mod).json()
    item = next(item for item in done if item["target_type"] == "sticker_pack" and item["target_id"] == pack_id)
    assert item["reports_count"] == 2 and item["reports_total"] == 1 and item["owner_reports_total"] == 1


def test_standalone_forum_with_public_chat_and_anonymous_header(client, make_user):
    owner = make_user("standalone_forum_owner")
    reader = make_user("standalone_forum_reader")
    media_id = upload(client, owner).json()["id"]
    body = {"title": "Forum", "description": "Topic", "anonymous": True, "media_ids": [media_id]}
    created = client.post("/forums", headers=owner, json=body)
    assert created.status_code == 201, created.text
    forum = created.json()
    assert forum["author"] is None and "author_id" not in forum
    assert forum["media"][0]["id"] == media_id
    assert client.post("/posts", headers=owner, json={"media_ids": [media_id]}).status_code == 400
    assert not any(item["name"] == "Forum" for item in client.get("/communities", headers=reader).json())
    assert client.get("/forums", headers=reader).json()[0]["id"] == forum["id"]
    chat_url = f"/forums/{forum['id']}/chat"
    joined = client.put(chat_url, headers=reader)
    assert joined.status_code == 200, joined.text
    cid = joined.json()["conversation_id"]
    assert client.put(chat_url, headers=owner).json()["conversation_id"] == cid
    assert client.put(chat_url, headers=reader).json()["conversation_id"] == cid
    chat = client.get(f"/conversations/{cid}", headers=reader).json()
    assert chat["kind"] == "forum" and chat["can_send"]
    response = client.post(f"/conversations/{cid}/messages", headers=reader, json={"text": "Hello from chat"})
    assert response.status_code == 201, response.text
    history = client.get(f"/conversations/{cid}/messages", headers=owner).json()
    assert history["items"][0]["text"] == "Hello from chat"
    assert cid not in {chat["id"] for chat in client.get("/conversations", headers=owner).json()}
    message_url = f"/conversations/{cid}/messages/{response.json()['id']}"
    assert client.delete(message_url, headers=owner).status_code == 403
    deleted = client.delete(message_url, headers=reader)
    assert deleted.status_code == 204, deleted.text
    assert client.get(f"/conversations/{cid}/messages", headers=owner).json()["items"] == []



def test_sticker_image_can_be_edited_without_changing_message_reference(client, make_user):
    owner = make_user("edit_sticker_owner")
    guest = make_user("edit_sticker_guest")

    def opaque_png(color):
        file = BytesIO()
        Image.new("RGB", (32, 32), color).save(file, "PNG")
        return ("image.png", file.getvalue(), "image/png")

    created = client.post("/stickers", headers=owner, data={"name": "Editable pack"}, files={"files": opaque_png("red")})
    assert created.status_code == 201, created.text
    pack = created.json()
    sticker_id = pack["sticker_ids"][0]
    url = f"/stickers/{pack['id']}/images/{sticker_id}"
    assert client.put(url, headers=guest, files={"file": opaque_png("blue")}).status_code == 403
    updated = client.put(url, headers=owner, files={"file": opaque_png("blue")})
    assert updated.status_code == 200, updated.text
    assert updated.json()["sticker_ids"] == [sticker_id]
    raw = client.get(f"/stickers/images/{sticker_id}").content
    with Image.open(BytesIO(raw)) as image:
        assert image.getpixel((0, 0))[3] == 0
        assert image.getpixel((256, 256)) == (0, 0, 255, 255)


def test_mentions_check_friendship_privacy_and_content_access(client, make_user):
    author = make_user("mention_author")
    friend = make_user("mention_friend")
    stranger = make_user("mention_stranger")

    def received(headers):
        return client.get("/notifications", headers=headers, params={"kind": "mention"}).json()["items"]

    client.post("/users/mention_friend/follow", headers=author)
    client.post("/users/mention_author/follow", headers=friend)
    choices = client.get("/users/me/mention-friends", headers=author, params={"q": "mention_f"}).json()
    assert [user["username"] for user in choices] == ["mention_friend"]
    assert client.patch("/settings", headers=stranger, json={"mentions_from": "everyone"}).status_code == 200
    post = client.post("/posts", headers=author, json={
        "text": "Привет @mention_friend и @MENTION_FRIEND, @mention_stranger",
        "audience": "friends",
    }).json()
    assert "mention_friend" in post["allowed_mentions"]
    assert [n["post"]["id"] for n in received(friend)] == [post["id"]]
    assert not received(stranger)

    comment = client.post(f"/posts/{post['id']}/comments", headers=author, json={
        "text": "Уточнение для @mention_friend",
    })
    assert comment.status_code == 201, comment.text
    assert received(friend)[0]["comment_text"] == "Уточнение для @mention_friend"

    cid = client.post("/conversations/direct", headers=author, json={"username": "mention_friend"}).json()["id"]
    assert client.post(f"/conversations/{cid}/messages", headers=author, json={
        "text": "@mention_friend @mention_stranger",
    }).status_code == 201
    assert len(received(friend)) == 2 and not received(stranger)

    forum = client.post("/forums", headers=author, json={
        "title": "Тест отметки", "description": "@mention_friend", "anonymous": True,
    }).json()
    assert received(friend)[0]["forum_id"] == forum["id"]
    assert received(friend)[0]["actor"] is None

    assert client.patch("/settings", headers=friend, json={"mentions_from": "nobody"}).status_code == 200
    assert client.get("/users/me/mention-friends", headers=author).json() == []
    denied = client.post("/posts", headers=author, json={
        "text": "[@mention_friend](https://meroost.duckdns.org/u/mention_friend)",
    }).json()
    assert denied["allowed_mentions"] == []
    assert client.get(f"/posts/{post['id']}", headers=author).json()["allowed_mentions"] == ["mention_stranger"]
    assert len(received(friend)) == 3

    # Если доступ отозван, старые отметки к записи больше не раскрывают её текст.
    client.patch("/settings", headers=author, json={"posts_visibility": "nobody"})
    assert len(received(friend)) == 1


def test_profile_pin_replaces_previous_and_respects_visibility(client, make_user):
    owner = make_user("profile_pin_owner")
    viewer = make_user("profile_pin_viewer")
    first = client.post("/posts", headers=owner, json={"text": "Old"}).json()["id"]
    second = client.post("/posts", headers=owner, json={"text": "New", "audience": "friends"}).json()["id"]
    url = "/users/me/pinned-post/"
    assert client.put(url + str(first), headers=viewer).status_code == 404
    assert client.put(url + str(first), headers=owner).status_code == 204
    assert client.put(url + str(second), headers=owner).status_code == 204
    profile = "/users/profile_pin_owner/posts"
    posts = client.get(profile, headers=owner).json()["items"]
    assert [(post["id"], post["pinned_in_profile"]) for post in posts] == [(second, True), (first, False)]
    public = client.get(profile, headers=viewer).json()["items"]
    assert [(post["id"], post["pinned_in_profile"]) for post in public] == [(first, False)]
    assert client.delete(url + str(second), headers=owner).status_code == 204
    assert not any(post["pinned_in_profile"] for post in client.get(profile, headers=owner).json()["items"])


def test_message_reactions_are_exclusive_and_visible_to_participants(client, make_user):
    author = make_user("message_react_author")
    reader = make_user("message_react_reader")
    outsider = make_user("message_react_out")
    cid = client.post("/conversations/direct", headers=author, json={"username": "message_react_reader"}).json()["id"]
    messages = f"/conversations/{cid}/messages"
    message_id = client.post(messages, headers=author, json={"text": "React"}).json()["id"]
    url = f"{messages}/{message_id}/reaction"
    assert client.put(url, headers=outsider, json={"reaction": "heart"}).status_code == 404
    assert client.put(url, headers=reader, json={"reaction": "laugh"}).status_code == 422
    assert client.put(url, headers=reader, json={"reaction": "up"}).json()["reactions"] == {"up": 1}
    assert client.put(url, headers=reader, json={"reaction": "poop"}).json()["reactions"] == {"poop": 1}
    assert client.put(url, headers=author, json={"reaction": "heart"}).status_code == 200
    for headers, expected in ((author, "heart"), (reader, "poop")):
        saved = client.get(messages, headers=headers).json()["items"][0]
        assert saved["reactions"] == {"heart": 1, "poop": 1}
        assert saved["my_reaction"] == expected
    assert client.put(url, headers=reader, json={"reaction": None}).json()["reactions"] == {"heart": 1}


def test_chat_reply_gallery_jump_and_private_wall(client, make_user):
    a = make_user("gallery_author")
    b = make_user("gallery_peer")
    outsider = make_user("gallery_outsider")
    conversation = client.post("/conversations/direct", headers=a, json={"username": "gallery_peer"}).json()["id"]
    base = f"/conversations/{conversation}"
    photo = upload(client, a).json()
    original = client.post(base + "/messages", headers=a, json={"text": "Фото", "media_ids": [photo["id"]]}).json()
    reply = client.post(base + "/messages", headers=b, json={"text": "Ответ", "reply_to_id": original["id"]})
    assert reply.status_code == 201, reply.text
    assert reply.json()["reply_to"]["preview"] == "Фото"
    assert client.get(base + "/messages", headers=a).json()["items"][-1]["reply_to"]["id"] == original["id"]
    latest = client.post(base + "/messages", headers=b, json={"text": "Новое сообщение"}).json()
    around = client.get(base + "/messages", headers=b, params={"around_id": original["id"], "count": 2}).json()
    reply_id = reply.json()["id"]
    assert [item["id"] for item in around["items"]] == [original["id"], reply_id]
    assert around["next_after"] == reply_id
    newer = client.get(base + "/messages", headers=b, params={"after_id": around["next_after"]}).json()
    assert [item["id"] for item in newer["items"]] == [latest["id"]]
    assert newer["next_after"] is None
    assert client.get(base + "/media", headers=outsider).status_code == 404
    assert client.get(f"/media/{photo['id']}", headers=outsider).status_code == 404
    gallery = client.get(base + "/media", headers=b).json()["items"]
    assert gallery[0]["id"] == photo["id"] and gallery[0]["sender"]["username"] == "gallery_author"
    assert gallery[0]["message_id"] == original["id"]
    assert client.get(f"/media/{photo['id']}", headers=b).status_code == 200
    assert client.put(f"/wall/media/{photo['id']}", headers=outsider).status_code == 404
    assert client.put(f"/wall/media/{photo['id']}", headers=b).status_code == 204
    assert client.patch("/settings", headers=b, json={"wall_public": True}).status_code == 200
    assert client.get("/wall/gallery_peer", headers=b).json()["items"][0]["id"] == photo["id"]
    assert client.get("/wall/gallery_peer", headers=outsider).json()["items"] == []
    saved = client.get("/conversations/saved", headers=b).json()["id"]
    invalid = client.post(f"/conversations/{saved}/messages", headers=b,
                          json={"text": "cross chat", "reply_to_id": original["id"]})
    assert invalid.status_code == 404
    assert client.delete(base + f"/messages/{original['id']}", headers=a).status_code == 204
    assert client.get(base + "/messages", headers=b).json()["items"][0]["reply_to"] is None


def test_stickers_in_comments_and_forums_with_owner_or_staff_deletion(client, make_user):
    owner = make_user("content_author")
    reader = make_user("content_reader")
    mod = make_user("content_moderator")
    set_role("content_moderator", "moderator")

    image = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    image.paste((255, 0, 0, 255), (10, 10, 30, 30))
    buffer = BytesIO()
    image.save(buffer, "PNG")
    files = {"files": ("hello.png", buffer.getvalue(), "image/png")}
    response = client.post("/stickers", headers=owner, data={"name": "Hello from forum"}, files=files)
    assert response.status_code == 201, response.text
    pack = response.json()
    sticker_id = pack["sticker_ids"][0]

    post = client.post("/posts", headers=owner, json={"text": "Sticker comments"}).json()
    comments = f"/posts/{post['id']}/comments"
    parent = client.post(comments, headers=owner, json={"text": "Reply here"}).json()
    response = client.post(comments, headers=reader, json={"sticker_id": sticker_id, "parent_id": parent["id"]})
    assert response.status_code == 201, response.text
    comment = response.json()
    assert comment["sticker_pack_id"] == pack["id"] and comment["parent_id"] == parent["id"]
    # Ни авторство пака, ни его сохранение не влияют на доступ к стикеру.
    image_url = f"/stickers/images/{sticker_id}"
    for headers in (owner, reader, {}):
        visible = client.get(comments, headers=headers, params={"sticker_images": True})
        assert visible.status_code == 200, visible.text
        sticker_comment = next(item for item in visible.json()["items"] if item["id"] == comment["id"])
        assert sticker_comment["sticker_id"] == sticker_id and sticker_comment["gif"] is None
        image_response = client.get(image_url, headers=headers)
        assert image_response.status_code == 200 and image_response.headers["content-type"] == "image/webp"
    legacy = client.get(comments, headers=reader).json()["items"][-1]
    assert legacy["sticker_id"] is None and legacy["gif"]["url"] == "/api" + image_url
    legacy_reaction = client.put(f"{comments}/{comment['id']}/reaction", headers=owner, json={"value": 1}).json()
    assert legacy_reaction["gif"] == legacy["gif"]
    assert client.post(comments, headers=reader, json={"sticker_id": sticker_id, "text": "Mixed"}).status_code == 422

    response = client.post("/forums", headers=owner, json={"title": "Sticker forum", "description": "Topic", "anonymous": True})
    assert response.status_code == 201, response.text
    forum = f"/forums/{response.json()['id']}"
    assert response.json()["author"] is None and response.json()["can_delete"]
    assert not client.get(forum, headers=reader).json()["can_delete"]
    assert client.get(forum, headers=mod).json()["can_delete"]
    chat_id = client.put(forum + "/chat", headers=reader).json()["conversation_id"]
    chat = f"/conversations/{chat_id}/messages"
    response = client.post(chat, headers=reader, json={"sticker_id": sticker_id})
    assert response.status_code == 201, response.text
    assert response.json()["sticker_id"] == sticker_id

    assert client.delete(forum, headers=reader).status_code == 403
    assert client.delete(forum, headers=mod).status_code == 204
    assert client.get(forum, headers=owner).status_code == 404
    assert client.get(chat, headers=reader).status_code == 404

    pack_url = f"/stickers/{pack['id']}"
    assert client.delete(pack_url, headers=reader).status_code == 403
    assert client.delete(pack_url, headers=owner).status_code == 204
    assert client.get(pack_url, headers=reader).status_code == 404
    assert client.post(comments, headers=reader, json={"sticker_id": sticker_id}).status_code == 404
    assert any(item["id"] == comment["id"] and item["sticker_id"] == sticker_id
               for item in client.get(comments, headers=reader, params={"sticker_images": True}).json()["items"])


def test_profile_sections_keep_plain_and_quoted_reposts_separate(client, make_user):
    owner = make_user("profile_section_owner")
    author = make_user("profile_section_author")

    def publish(headers, **payload):
        response = client.post("/posts", headers=headers, json=payload)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    original = publish(author, text="Original")
    own_post = publish(owner, text="My post")
    repost = publish(owner, repost_of_id=original)
    quote = publish(owner, text="My quote", repost_of_id=original)
    assert client.put(f"/users/me/pinned-post/{repost}", headers=owner).status_code == 204

    profile = "/users/profile_section_owner/posts"
    def page(section, **params):
        response = client.get(profile, headers=author, params={"section": section, **params})
        assert response.status_code == 200, response.text
        return response.json()

    assert [item["id"] for item in page("posts")["items"]] == [own_post]
    repost_items = page("reposts", count=1)["items"]
    assert [item["id"] for item in repost_items] == [repost, quote]
    assert repost_items[0]["pinned_in_profile"]
    assert page("reposts", start_from=quote)["items"] == []

    assert client.delete(f"/posts/{original}", headers=author).status_code == 204
    repost_items = page("reposts")["items"]
    assert [item["id"] for item in repost_items] == [repost, quote]
    assert all(item["repost_unavailable"] for item in repost_items)
    assert [item["id"] for item in page("posts")["items"]] == [own_post]

    assert client.patch("/settings", headers=owner, json={"posts_visibility": "nobody"}).status_code == 200
    for section in ("posts", "reposts"):
        assert client.get(profile, headers=author, params={"section": section}).status_code == 403
