"""Обычная переписка (регрессия ошибки 500 в v0.17), «Избранное», закрепление, правка."""
from tests.test_secret import register_device


def test_plain_messages_and_comments_still_work(client, make_user):
    a = make_user("reg_a")
    b = make_user("reg_b")
    conv = client.post("/conversations/direct", json={"username": "reg_b"}, headers=a).json()["id"]
    r = client.post(f"/conversations/{conv}/messages", json={"text": "привет"}, headers=a)
    assert r.status_code == 201, r.text
    assert r.json()["secret"] is None and r.json()["edited_at"] is None
    assert client.get(f"/conversations/{conv}/messages", headers=b).json()["items"][-1]["text"] == "привет"
    assert client.get("/conversations", headers=b).status_code == 200

    post = client.post("/posts", json={"text": "пост"}, headers=a).json()["id"]
    assert client.post(f"/posts/{post}/comments", json={"text": "коммент"}, headers=b).status_code == 201
    assert client.get(f"/posts/{post}/comments").json()["items"][0]["text"] == "коммент"


def test_saved_messages(client, make_user):
    a = make_user("sv_a")
    convs = [c for c in client.get("/conversations", headers=a).json() if c["kind"] == "saved"]
    assert convs[0]["kind"] == "saved" and convs[0]["title"] == "Избранное" and convs[0]["can_send"]
    saved = convs[0]["id"]
    assert client.get("/conversations/saved", headers=a).json()["id"] == saved
    # Второй раз не создаётся
    assert [c["id"] for c in client.get("/conversations", headers=a).json() if c["kind"] == "saved"] == [saved]

    r = client.post(f"/conversations/{saved}/messages", json={"text": "заметка"}, headers=a)
    assert r.status_code == 201
    # Чужое «Избранное» не открыть
    b = make_user("sv_b")
    assert client.get(f"/conversations/{saved}/messages", headers=b).status_code == 404
    assert client.get("/conversations", headers=b).json()[0]["id"] != saved
    # Из «Избранного» нельзя выйти
    me_id = client.get("/users/me", headers=a).json()["id"]
    assert client.delete(f"/conversations/{saved}/members/{me_id}", headers=a).status_code == 400


def test_edit_and_pin(client, make_user):
    a = make_user("ep_a")
    b = make_user("ep_b")
    conv = client.post("/conversations/direct", json={"username": "ep_b"}, headers=a).json()["id"]
    m = client.post(f"/conversations/{conv}/messages", json={"text": "опечатка"}, headers=a).json()

    url = f"/conversations/{conv}/messages/{m['id']}"
    assert client.patch(url, json={"text": "чужое"}, headers=b).status_code == 403
    assert client.patch(url, json={"text": "  "}, headers=a).status_code == 422
    r = client.patch(url, json={"text": "исправлено"}, headers=a)
    assert r.status_code == 200 and r.json()["text"] == "исправлено" and r.json()["edited_at"]
    assert client.get(f"/conversations/{conv}/messages", headers=b).json()["items"][-1]["text"] == "исправлено"

    # Закрепить может любой из двоих; закреп виден в карточке чата
    assert client.put(f"{url}/pin", headers=b).status_code == 200
    card = client.get(f"/conversations/{conv}", headers=a).json()
    assert card["pinned"]["id"] == m["id"] and card["pinned_count"] == 1
    assert [x["id"] for x in client.get(f"/conversations/{conv}/pins", headers=a).json()] == [m["id"]]
    assert client.delete(f"{url}/pin", headers=a).status_code == 200
    assert client.get(f"/conversations/{conv}", headers=a).json()["pinned"] is None

    # В группе закрепляют только админы
    g = client.post("/conversations/group", json={"title": "Г", "usernames": ["ep_b"]}, headers=a).json()["id"]
    gm = client.post(f"/conversations/{g}/messages", json={"text": "правила"}, headers=b).json()
    assert client.put(f"/conversations/{g}/messages/{gm['id']}/pin", headers=b).status_code == 403
    assert client.put(f"/conversations/{g}/messages/{gm['id']}/pin", headers=a).status_code == 200
    assert client.get(f"/conversations/{g}", headers=b).json()["can_pin"] is False


def test_secret_edit_needs_ciphertext(client, make_user):
    a = make_user("se_a")
    b = make_user("se_b")
    dev_a = register_device(client, a)
    dev_b = register_device(client, b)
    cid = client.post("/secret/chats", json={"username": "se_b", "device_id": dev_a}, headers=a).json()["id"]
    client.post(f"/secret/chats/{cid}/accept", json={"device_id": dev_b}, headers=b)
    m = client.post(f"/conversations/{cid}/messages", json={"secret": "QUJD.REVG"}, headers=a).json()
    url = f"/conversations/{cid}/messages/{m['id']}"
    assert client.patch(url, json={"text": "открытым текстом"}, headers=a).status_code == 422
    r = client.patch(url, json={"secret": "R0hJ.SktM"}, headers=a)
    assert r.status_code == 200 and r.json()["secret"] == "R0hJ.SktM" and r.json()["edited_at"]
