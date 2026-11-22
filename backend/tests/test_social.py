"""Уведомления, сообщества и каналы, групповые чаты, рекомендации."""
from tests.test_messenger import connect_ws, wait_for


def user_id(client, headers) -> int:
    return client.get("/users/me", headers=headers).json()["id"]


# ---------- Уведомления ----------

def test_notifications(client, make_user):
    ann = make_user("ann_n")
    ben = make_user("ben_n")
    post = client.post("/posts", json={"text": "пост Анны"}, headers=ann).json()

    ann_ws, ann_s = connect_ws(client, ann)
    try:
        # Лайк → уведомление приходит в реальном времени
        client.post(f"/posts/{post['id']}/like", headers=ben)
        event = wait_for(ann_s, "notification")
        assert event["notification"]["type"] == "like"
        assert event["notification"]["actor"]["username"] == "ben_n"
        assert event["unread"] == 1
    finally:
        ann_ws.__exit__(None, None, None)

    client.post(f"/posts/{post['id']}/comments", json={"text": "класс"}, headers=ben)
    client.post("/users/ann_n/follow", headers=ben)
    client.post("/posts", json={"repost_of_id": post["id"]}, headers=ben)
    # Свои действия уведомлений не создают
    client.post(f"/posts/{post['id']}/like", headers=ann)

    items = client.get("/notifications", headers=ann).json()["items"]
    social = [n for n in items if n["type"] != "achievement"]
    assert [n["type"] for n in social] == ["repost", "follow", "comment", "like"]
    assert social[2]["comment_text"] == "класс"
    assert client.get("/notifications/unread", headers=ann).json() == {"count": len(items)}

    # Сняли лайк и отписались — уведомления исчезли
    client.delete(f"/posts/{post['id']}/like", headers=ben)
    client.delete("/users/ann_n/follow", headers=ben)
    types = [n["type"] for n in client.get("/notifications", headers=ann).json()["items"] if n["type"] != "achievement"]
    assert types == ["repost", "comment"]

    assert client.post("/notifications/read", headers=ann).status_code == 204
    assert client.get("/notifications/unread", headers=ann).json() == {"count": 0}


# ---------- Сообщества и каналы ----------

def test_communities_and_channels(client, make_user):
    owner = make_user("cora_c")
    fan = make_user("dan_c")
    stranger = make_user("eve_c")

    group = client.post(
        "/communities",
        json={"slug": "Cats_Club", "name": "Клуб котов", "kind": "group"},
        headers=owner,
    )
    assert group.status_code == 201, group.text
    group = group.json()
    assert group["slug"] == "cats_club" and group["my_role"] == "owner" and group["members_count"] == 1
    assert client.post("/communities", json={"slug": "cats_club", "name": "X"}, headers=fan).status_code == 409

    channel = client.post(
        "/communities", json={"slug": "news_ch", "name": "Новости", "kind": "channel"}, headers=owner
    ).json()

    # Не участник не может писать на стене группы
    r = client.post("/posts", json={"text": "привет", "community_id": group["id"]}, headers=fan)
    assert r.status_code == 403

    # Вступил — может
    joined = client.post("/communities/cats_club/join", headers=fan).json()
    assert joined["my_role"] == "member" and joined["can_post"] is True and joined["members_count"] == 2
    r = client.post("/posts", json={"text": "мяу", "community_id": group["id"]}, headers=fan)
    assert r.status_code == 201
    assert r.json()["community"]["slug"] == "cats_club"

    # В канале пишут только админы
    client.post("/communities/news_ch/join", headers=fan)
    assert client.get("/communities/news_ch", headers=fan).json()["can_post"] is False
    r = client.post("/posts", json={"text": "новость", "community_id": channel["id"]}, headers=fan)
    assert r.status_code == 403
    r = client.post("/posts", json={"text": "Новость дня", "community_id": channel["id"]}, headers=owner)
    assert r.status_code == 201

    # Посты сообществ — в ленте участника, но не на личной стене автора
    feed = [p["text"] for p in client.get("/feed", headers=fan).json()["items"]]
    assert "Новость дня" in feed and "мяу" in feed
    assert client.get("/users/cora_c/posts").json()["items"] == []
    wall = client.get("/communities/cats_club/posts").json()["items"]
    assert [p["text"] for p in wall] == ["мяу"]

    # Админ сообщества может удалить чужой пост на стене
    fan_post = wall[0]
    assert client.get(f"/posts/{fan_post['id']}", headers=owner).json()["can_delete"] is True
    assert client.delete(f"/posts/{fan_post['id']}", headers=stranger).status_code == 403
    assert client.delete(f"/posts/{fan_post['id']}", headers=owner).status_code == 204

    # Роли: владелец назначает админа, админ меняет описание
    assert client.put(
        "/communities/cats_club/members/dan_c/role", json={"role": "admin"}, headers=owner
    ).status_code == 204
    r = client.patch("/communities/cats_club", json={"description": "Про котов"}, headers=fan)
    assert r.json()["description"] == "Про котов"
    members = client.get("/communities/cats_club/members").json()
    assert [m["role"] for m in members] == ["owner", "admin"]

    # Владелец уйти не может, участник — может
    assert client.delete("/communities/cats_club/join", headers=owner).status_code == 400
    left = client.delete("/communities/news_ch/join", headers=fan).json()
    assert left["my_role"] is None

    # Поиск и «мои»
    found = client.get("/communities", params={"q": "кот"}).json()
    assert [c["slug"] for c in found] == ["cats_club"]
    mine = [c["slug"] for c in client.get("/communities/mine", headers=owner).json()]
    assert set(mine) == {"cats_club", "news_ch"}


# ---------- Групповые чаты ----------

def test_group_chats(client, make_user):
    gleb = make_user("gleb_g")
    hana = make_user("hana_g")
    ivan = make_user("ivan_g")
    hana_id, ivan_id, gleb_id = user_id(client, hana), user_id(client, ivan), user_id(client, gleb)

    r = client.post(
        "/conversations/group", json={"title": "Поход", "usernames": ["hana_g", "@ivan_g"]}, headers=gleb
    )
    assert r.status_code == 201, r.text
    conv = r.json()
    cid = conv["id"]
    assert conv["kind"] == "group" and conv["title"] == "Поход"
    assert conv["members_count"] == 3 and conv["my_role"] == "owner" and conv["peer"] is None

    # Новый чат сразу виден у участников, даже без сообщений
    assert [c["id"] for c in client.get("/conversations", headers=hana).json() if c["kind"] not in ("saved", "roost")] == [cid]

    # Неизвестные пользователи — понятная ошибка
    r = client.post("/conversations/group", json={"title": "X", "usernames": ["nobody_xyz"]}, headers=gleb)
    assert r.status_code == 404 and "nobody_xyz" in r.json()["detail"]

    # Сообщения в группе — с именем отправителя
    msg = client.post(f"/conversations/{cid}/messages", json={"text": "Кто идёт?"}, headers=hana).json()
    assert msg["sender"]["username"] == "hana_g"
    assert [c for c in client.get("/conversations", headers=ivan).json() if c["kind"] not in ("saved", "roost")][0]["unread_count"] == 1

    # Переименовать может только админ
    assert client.patch(f"/conversations/{cid}", json={"title": "Хак"}, headers=hana).status_code == 403
    assert client.patch(f"/conversations/{cid}", json={"title": "Поход в горы"}, headers=gleb).json()["title"] == "Поход в горы"

    # Владелец делает Хану админом, Хана исключает Ивана
    assert client.put(
        f"/conversations/{cid}/members/{hana_id}/role", json={"role": "admin"}, headers=gleb
    ).status_code == 204
    assert client.delete(f"/conversations/{cid}/members/{ivan_id}", headers=hana).status_code == 204
    assert client.get(f"/conversations/{cid}/messages", headers=ivan).status_code == 404
    # ...и админ не может исключить владельца
    assert client.delete(f"/conversations/{cid}/members/{gleb_id}", headers=hana).status_code == 403

    # Возвращаем Ивана
    r = client.post(f"/conversations/{cid}/members", json={"usernames": ["ivan_g"]}, headers=hana)
    assert r.json()["members_count"] == 3

    # Владелец уходит — права переходят админу
    assert client.delete(f"/conversations/{cid}/members/{gleb_id}", headers=gleb).status_code == 204
    members = client.get(f"/conversations/{cid}/members", headers=hana).json()
    roles = {m["user"]["username"]: m["role"] for m in members}
    assert roles == {"hana_g": "owner", "ivan_g": "member"}


# ---------- Рекомендации ----------

def test_recommendations(client, make_user):
    kate = make_user("kate_r")
    star = make_user("star_r")
    quiet = make_user("quiet_r")
    friend = make_user("friend_r")

    popular = client.post("/posts", json={"text": "популярный"}, headers=star).json()
    boring = client.post("/posts", json={"text": "скучный"}, headers=quiet).json()
    followed_post = client.post("/posts", json={"text": "от подписки"}, headers=friend).json()
    client.post("/users/friend_r/follow", headers=kate)
    for h in (quiet, friend):
        client.post(f"/posts/{popular['id']}/like", headers=h)

    page = client.get("/feed/recommended", params={"count": 50}, headers=kate).json()
    ids = [p["id"] for p in page["items"]]
    # Посты тех, на кого подписана, в рекомендациях не повторяются
    assert followed_post["id"] not in ids
    # Популярный пост, который лайкнула подписка, — выше скучного
    assert ids.index(popular["id"]) < ids.index(boring["id"])

    # Лайкнутое пропадает из рекомендаций
    client.post(f"/posts/{popular['id']}/like", headers=kate)
    ids = [p["id"] for p in client.get("/feed/recommended", params={"count": 50}, headers=kate).json()["items"]]
    assert popular["id"] not in ids

    # Просмотры записываются, повторная отправка не ломается
    body = {"post_ids": [boring["id"], 999999], "source": "recommended"}
    assert client.post("/posts/views", json=body, headers=kate).status_code == 204
    assert client.post("/posts/views", json=body, headers=kate).status_code == 204

    # Пагинация курсором
    first = client.get("/feed/recommended", params={"count": 1}, headers=kate).json()
    assert len(first["items"]) == 1
    if first["next_from"]:
        second = client.get(
            "/feed/recommended", params={"count": 1, "start_from": first["next_from"]}, headers=kate
        ).json()
        assert second["items"][0]["id"] != first["items"][0]["id"]


def test_gifs_in_comments_and_messages(client, make_user):
    a = make_user("gif_a")
    b = make_user("gif_b")
    post = client.post("/posts", json={"text": "смешное"}, headers=a).json()["id"]
    gif = {"url": "https://static.klipy.com/ii/abc/cat.webp", "width": 320, "height": 240}

    r = client.post(f"/posts/{post}/comments", json={"gif": gif}, headers=b)
    assert r.status_code == 201 and r.json()["gif"] == gif and r.json()["text"] == ""
    assert client.get(f"/posts/{post}/comments").json()["items"][0]["gif"]["url"] == gif["url"]
    # Пустой комментарий без GIF — нельзя; GIF с чужого сайта — нельзя
    assert client.post(f"/posts/{post}/comments", json={"text": " "}, headers=b).status_code == 422
    evil = {**gif, "url": "https://evil.example/track.gif"}
    assert client.post(f"/posts/{post}/comments", json={"gif": evil}, headers=b).status_code == 400

    conv = client.post("/conversations/direct", json={"username": "gif_b"}, headers=a).json()["id"]
    r = client.post(f"/conversations/{conv}/messages", json={"gif": gif}, headers=a)
    assert r.status_code == 201 and r.json()["gif"] == gif
    assert client.get(f"/conversations/{conv}/messages", headers=b).json()["items"][-1]["gif"] == gif
    assert client.get("/gifs/config").json()["enabled"] is False  # ключ в тестах не задан
