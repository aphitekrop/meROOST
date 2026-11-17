"""Сквозной сценарий: регистрация → посты → подписка → лента → лайки → комментарии → репост."""


def test_auth(client, make_user):
    alice = make_user("alice")
    r = client.get("/users/me", headers=alice)
    assert r.status_code == 200
    assert r.json()["username"] == "alice"

    # Повторная регистрация того же имени — конфликт (ещё до отправки кода)
    r = client.post(
        "/auth/register/start",
        json={"age_confirmed": True, "accepted_terms": True, "username": "Alice", "email": "x@example.com", "password": "Vy9!kQ-pLm-28",
              "display_name": "X"},
    )
    assert r.status_code == 409

    # Неверный пароль и вход по email
    assert client.post("/auth/login", data={"username": "alice", "password": "wrong-pass"}).status_code == 401
    assert client.post("/auth/login", data={"username": "alice@example.com", "password": "Vy9!kQ-pLm-28"}).status_code == 200

    # Без токена — 401
    assert client.get("/users/me").status_code == 401


def test_feed_likes_comments_reposts(client, make_user):
    bob = make_user("bob")
    carol = make_user("carol")

    # Кэрол пишет 3 поста
    ids = []
    for i in range(3):
        r = client.post("/posts", json={"text": f"пост {i}"}, headers=carol)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])

    # Пустой пост нельзя
    assert client.post("/posts", json={"text": "   "}, headers=carol).status_code == 422

    # Пока Боб не подписан — в его ленте пусто
    assert client.get("/feed", headers=bob).json()["items"] == []

    # Подписка
    assert client.post("/users/carol/follow", headers=bob).status_code == 204
    profile = client.get("/users/carol", headers=bob).json()
    assert profile["followers_count"] == 1 and profile["is_following"] is True

    # Лента с пагинацией по 2: сначала новые
    page1 = client.get("/feed", params={"count": 2}, headers=bob).json()
    assert [p["text"] for p in page1["items"]] == ["пост 2", "пост 1"]
    assert page1["next_from"] is not None
    page2 = client.get("/feed", params={"count": 2, "start_from": page1["next_from"]}, headers=bob).json()
    assert [p["text"] for p in page2["items"]] == ["пост 0"]
    assert page2["next_from"] is None

    # Лайк: идемпотентный, счётчик растёт один раз
    for _ in range(2):
        r = client.post(f"/posts/{ids[0]}/like", headers=bob)
        assert r.status_code == 200
    assert r.json()["likes_count"] == 1 and r.json()["liked_by_me"] is True
    r = client.delete(f"/posts/{ids[0]}/like", headers=bob)
    assert r.json()["likes_count"] == 0 and r.json()["liked_by_me"] is False

    # Комментарии
    r = client.post(f"/posts/{ids[0]}/comments", json={"text": "круто!"}, headers=bob)
    assert r.status_code == 201
    comment_id = r.json()["id"]
    assert client.get(f"/posts/{ids[0]}").json()["comments_count"] == 1
    comments = client.get(f"/posts/{ids[0]}/comments").json()
    assert comments["items"][0]["author"]["username"] == "bob"
    # Автор поста может удалить чужой комментарий под своим постом
    assert client.delete(f"/posts/{ids[0]}/comments/{comment_id}", headers=carol).status_code == 204
    assert client.get(f"/posts/{ids[0]}").json()["comments_count"] == 0

    # Репост и репост репоста — оба указывают на оригинал
    r = client.post("/posts", json={"text": "смотрите", "repost_of_id": ids[1]}, headers=bob)
    assert r.status_code == 201
    repost = r.json()
    assert repost["repost_of"]["id"] == ids[1]
    dave = make_user("dave")
    r = client.post("/posts", json={"repost_of_id": repost["id"]}, headers=dave)
    assert r.json()["repost_of"]["id"] == ids[1]
    assert client.get(f"/posts/{ids[1]}").json()["reposts_count"] == 2

    # Чужой пост удалить нельзя, свой — можно, счётчик репостов уменьшается
    assert client.delete(f"/posts/{ids[1]}", headers=bob).status_code == 403
    assert client.delete(f"/posts/{repost['id']}", headers=bob).status_code == 204
    assert client.get(f"/posts/{ids[1]}").json()["reposts_count"] == 1

    # Отписка — посты Кэрол пропадают из ленты Боба
    client.delete("/users/carol/follow", headers=bob)
    assert client.get("/feed", headers=bob).json()["items"] == []
