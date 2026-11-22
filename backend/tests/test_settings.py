"""Настройки: аккаунт, безопасность, приватность, уведомления, чёрный список,
настройки чатов и сообществ, управление рекомендациями."""


def login(client, username, password="Vy9!kQ-pLm-28"):
    r = client.post("/auth/login", data={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_settings_defaults_and_update(client, make_user):
    u = make_user("set_a")
    s = client.get("/settings", headers=u).json()
    assert s["posts_visibility"] == "everyone" and s["show_online"] is True and s["theme"] == "system"

    r = client.patch("/settings", json={"theme": "dark", "notify_likes": False}, headers=u)
    assert r.json()["theme"] == "dark" and r.json()["notify_likes"] is False
    assert r.json()["show_online"] is True  # не переданное — не меняется
    assert client.get("/users/me", headers=u).json()["theme"] == "dark"

    assert client.patch("/settings", json={"posts_visibility": "secret"}, headers=u).status_code == 422


def test_account_security(client, make_user):
    old = make_user("set_b")
    other_device = login(client, "set_b")

    # Смена пароля: новый токен работает, старые — нет
    assert client.post(
        "/settings/password", json={"current_password": "wrong", "new_password": "Nov0e-Slovo!77"}, headers=old
    ).status_code == 403
    r = client.post(
        "/settings/password",
        json={"current_password": "Vy9!kQ-pLm-28", "new_password": "Nov0e-Slovo!77"},
        headers=old,
    )
    fresh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/users/me", headers=old).status_code == 401
    assert client.get("/users/me", headers=other_device).status_code == 401
    assert client.get("/users/me", headers=fresh).status_code == 200
    login(client, "set_b", "Nov0e-Slovo!77")

    # Выйти на всех устройствах
    r = client.post("/settings/logout-all", headers=fresh)
    newest = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/users/me", headers=fresh).status_code == 401
    assert client.get("/users/me", headers=newest).status_code == 200

    # Имя и email
    assert client.post("/settings/username", json={"username": "set_b2"}, headers=newest).json()["username"] == "set_b2"
    assert client.post("/settings/username", json={"username": "settings"}, headers=newest).status_code == 409
    # Почта меняется только с кодом, пришедшим на НОВУЮ почту
    assert client.post(
        "/settings/email/start", json={"email": "b2@example.com", "password": "wrong"}, headers=newest
    ).status_code == 403
    r = client.post(
        "/settings/email/start", json={"email": "b2@example.com", "password": "Nov0e-Slovo!77"}, headers=newest
    )
    code = r.json()["dev_code"]
    bad = str((int(code) + 1) % 1000000).zfill(6)
    assert client.post("/settings/email", json={"email": "b2@example.com", "code": bad}, headers=newest).status_code == 400
    r = client.post("/settings/email", json={"email": "b2@example.com", "code": code}, headers=newest)
    assert r.json()["email"] == "b2@example.com"

    # Удаление аккаунта
    assert client.post("/settings/delete-account", json={"password": "nope"}, headers=newest).status_code == 403
    assert client.post("/settings/delete-account", json={"password": "Nov0e-Slovo!77"}, headers=newest).status_code == 204
    assert client.get("/users/set_b2").status_code == 404


def test_privacy(client, make_user):
    owner = make_user("prv_owner")
    fan = make_user("prv_fan")
    stranger = make_user("prv_str")
    post = client.post("/posts", json={"text": "только для своих"}, headers=owner).json()
    client.post("/users/prv_owner/follow", headers=fan)

    client.patch(
        "/settings",
        json={
            "posts_visibility": "followers",
            "comments_from": "followers",
            "messages_from": "nobody",
            "show_online": False,
            "searchable": False,
        },
        headers=owner,
    )

    # Записи видят только подписчики
    assert client.get("/users/prv_owner/posts", headers=stranger).status_code == 403
    assert client.get(f"/posts/{post['id']}", headers=stranger).status_code == 404
    assert client.get("/users/prv_owner/posts", headers=fan).status_code == 200
    profile = client.get("/users/prv_owner", headers=stranger).json()
    assert profile["posts_visible"] is False and profile["can_message"] is False
    assert profile["online"] is False and profile["last_seen_at"] is None

    # Комментарии — только подписчики
    assert client.post(f"/posts/{post['id']}/comments", json={"text": "x"}, headers=fan).status_code == 201

    # Сообщения закрыты
    r = client.post("/conversations/direct", json={"username": "prv_owner"}, headers=fan)
    assert r.status_code == 403

    # Поиск: только по точному имени
    assert client.get("/users/search", params={"q": "prv_own"}).json() == []
    assert [u["username"] for u in client.get("/users/search", params={"q": "prv_owner"}).json()] == ["prv_owner"]


def test_blocking(client, make_user):
    me = make_user("blk_me")
    pest = make_user("blk_pest")
    post = client.post("/posts", json={"text": "мой пост"}, headers=me).json()
    client.post("/users/blk_me/follow", headers=pest)
    client.post("/users/blk_pest/follow", headers=me)

    assert client.post("/users/blk_pest/block", headers=me).status_code == 204
    assert [u["username"] for u in client.get("/settings/blocks", headers=me).json()] == ["blk_pest"]

    # Подписки удалились, снова подписаться нельзя
    assert client.get("/users/blk_me", headers=pest).json()["is_following"] is False
    assert client.post("/users/blk_me/follow", headers=pest).status_code == 403
    # Не видит записи, не лайкает, не комментирует, не пишет
    assert client.get(f"/posts/{post['id']}", headers=pest).status_code == 404
    assert client.post(f"/posts/{post['id']}/like", headers=pest).status_code == 404
    assert client.post("/conversations/direct", json={"username": "blk_me"}, headers=pest).status_code == 403
    profile = client.get("/users/blk_me", headers=pest).json()
    assert profile["blocked_me"] is True and profile["posts_visible"] is False
    assert client.get("/users/blk_pest", headers=me).json()["i_blocked"] is True
    # Не находится в поиске
    assert client.get("/users/search", params={"q": "blk_me"}, headers=pest).json() == []

    client.delete("/users/blk_pest/block", headers=me)
    assert client.get(f"/posts/{post['id']}", headers=pest).status_code == 200


def test_notification_settings(client, make_user):
    quiet = make_user("ntf_quiet")
    fan = make_user("ntf_fan")
    post = client.post("/posts", json={"text": "x"}, headers=quiet).json()
    client.patch("/settings", json={"notify_likes": False}, headers=quiet)
    client.post(f"/posts/{post['id']}/like", headers=fan)
    client.post(f"/posts/{post['id']}/comments", json={"text": "привет"}, headers=fan)
    types = [n["type"] for n in client.get("/notifications", headers=quiet).json()["items"] if n["type"] != "achievement"]
    assert types == ["comment"]


def test_chat_and_community_settings(client, make_user):
    a = make_user("cs_a")
    b = make_user("cs_b")
    cid = client.post("/conversations/direct", json={"username": "cs_b"}, headers=a).json()["id"]
    client.post(f"/conversations/{cid}/messages", json={"text": "привет"}, headers=a)
    assert client.get("/conversations/unread", headers=b).json() == {"conversations": 1}

    # Без звука — не входит в счётчик
    r = client.put(f"/conversations/{cid}/settings", json={"muted": True}, headers=b)
    assert r.json()["muted"] is True
    assert client.get("/conversations/unread", headers=b).json() == {"conversations": 0}

    # Скрыл отчёты о прочтении — собеседник не видит «прочитано»
    last = client.get(f"/conversations/{cid}/messages", headers=b).json()["items"][-1]["id"]
    client.patch("/settings", json={"read_receipts": False}, headers=b)
    client.post(f"/conversations/{cid}/read", json={"message_id": last}, headers=b)
    assert client.get(f"/conversations/{cid}", headers=a).json()["peer_last_read_message_id"] == 0

    # Сообщество: скрыть из ленты и правила комментариев
    client.post("/communities", json={"slug": "cs_club", "name": "Клуб", "kind": "group"}, headers=a)
    client.post("/communities/cs_club/join", headers=b)
    community = client.get("/communities/cs_club", headers=b).json()
    client.post("/posts", json={"text": "в клубе", "community_id": community["id"]}, headers=a)
    assert "в клубе" in [p["text"] for p in client.get("/feed", headers=b).json()["items"]]
    assert client.put("/communities/cs_club/settings", json={"show_in_feed": False}, headers=b).json()["show_in_feed"] is False
    assert "в клубе" not in [p["text"] for p in client.get("/feed", headers=b).json()["items"]]

    post_id = client.get("/communities/cs_club/posts").json()["items"][0]["id"]
    client.patch("/communities/cs_club", json={"comments_policy": "nobody"}, headers=a)
    assert client.post(f"/posts/{post_id}/comments", json={"text": "x"}, headers=b).status_code == 403

    # Удалить сообщество может только владелец
    assert client.delete("/communities/cs_club", headers=b).status_code == 403
    assert client.delete("/communities/cs_club", headers=a).status_code == 204
    assert client.get("/communities/cs_club").status_code == 404


def test_recommendation_controls(client, make_user):
    me = make_user("rc_me")
    bore = make_user("rc_bore")
    p1 = client.post("/posts", json={"text": "скучно 1"}, headers=bore).json()
    p2 = client.post("/posts", json={"text": "скучно 2"}, headers=bore).json()

    def rec_ids():
        return [p["id"] for p in client.get("/feed/recommended", params={"count": 50}, headers=me).json()["items"]]

    assert p1["id"] in rec_ids()
    # «Не интересно» — пост пропадает
    assert client.post(f"/posts/{p1['id']}/not-interested", headers=me).status_code == 204
    assert p1["id"] not in rec_ids() and p2["id"] in rec_ids()

    # Скрыть автора целиком
    client.post("/settings/recommendations/hidden", json={"username": "rc_bore"}, headers=me)
    assert p2["id"] not in rec_ids()
    hidden = client.get("/settings/recommendations/hidden", headers=me).json()
    assert hidden[0]["author"]["username"] == "rc_bore"

    # Сброс — всё снова доступно
    client.post("/settings/recommendations/reset", headers=me)
    assert p1["id"] in rec_ids() and p2["id"] in rec_ids()

    # Выключить людей в рекомендациях
    client.patch("/settings", json={"rec_people": False}, headers=me)
    assert p1["id"] not in rec_ids()
