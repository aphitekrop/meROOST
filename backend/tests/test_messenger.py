"""Мессенджер: диалоги, сообщения и события в реальном времени через WebSocket."""


def token_of(headers: dict) -> str:
    return headers["Authorization"].split()[1]


def connect_ws(client, headers):
    ws = client.websocket_connect("/ws")
    session = ws.__enter__()
    session.send_json({"type": "auth", "token": token_of(headers)})
    assert session.receive_json()["type"] == "ready"
    return ws, session


def wait_for(session, kind: str, limit: int = 10) -> dict:
    """Читаем события, пока не встретится нужный тип (остальные пропускаем)."""
    for _ in range(limit):
        event = session.receive_json()
        if event["type"] == kind:
            return event
    raise AssertionError(f"Событие {kind} так и не пришло")


def test_direct_conversation_and_messages(client, make_user):
    mia = make_user("mia")
    noah = make_user("noah")
    olga = make_user("olga")

    # Диалог создаётся один на пару — кто бы его ни открыл
    conv = client.post("/conversations/direct", json={"username": "noah"}, headers=mia).json()
    again = client.post("/conversations/direct", json={"username": "mia"}, headers=noah).json()
    assert conv["id"] == again["id"]
    assert conv["peer"]["username"] == "noah"
    cid = conv["id"]

    # Себе писать нельзя, пустое сообщение нельзя
    assert client.post("/conversations/direct", json={"username": "mia"}, headers=mia).status_code == 400
    assert client.post(f"/conversations/{cid}/messages", json={"text": "  "}, headers=mia).status_code == 422

    # Пустой диалог не виден в списке
    assert [c for c in client.get("/conversations", headers=mia).json() if c["kind"] not in ("saved", "roost")] == []

    m1 = client.post(f"/conversations/{cid}/messages", json={"text": "Привет!"}, headers=mia)
    assert m1.status_code == 201, m1.text
    m1 = m1.json()
    client.post(f"/conversations/{cid}/messages", json={"text": "Как дела?"}, headers=mia)

    # У Ноя: один диалог, два непрочитанных
    lst = [c for c in client.get("/conversations", headers=noah).json() if c["kind"] not in ("saved", "roost")]
    assert len(lst) == 1
    assert lst[0]["unread_count"] == 2
    assert lst[0]["last_message"]["text"] == "Как дела?"
    assert client.get("/conversations/unread", headers=noah).json() == {"conversations": 1}
    # У отправителя своих непрочитанных нет
    assert client.get("/conversations/unread", headers=mia).json() == {"conversations": 0}

    # История — от старых к новым, с подгрузкой более ранних
    page = client.get(f"/conversations/{cid}/messages", params={"count": 1}, headers=noah).json()
    assert [m["text"] for m in page["items"]] == ["Как дела?"]
    older = client.get(
        f"/conversations/{cid}/messages",
        params={"count": 1, "before_id": page["next_before"]},
        headers=noah,
    ).json()
    assert [m["text"] for m in older["items"]] == ["Привет!"] and older["next_before"] is None

    # Ной прочитал → у Мии двойные галочки, у Ноя ноль непрочитанных
    last_id = page["items"][0]["id"]
    assert client.post(f"/conversations/{cid}/read", json={"message_id": last_id}, headers=noah).status_code == 204
    assert client.get("/conversations/unread", headers=noah).json() == {"conversations": 0}
    assert client.get(f"/conversations/{cid}", headers=mia).json()["peer_last_read_message_id"] == last_id

    # Посторонний не видит чужой диалог
    assert client.get(f"/conversations/{cid}/messages", headers=olga).status_code == 404
    assert client.post(f"/conversations/{cid}/messages", json={"text": "эй"}, headers=olga).status_code == 404
    assert m1["sender_id"] != conv["peer"]["id"]  # отправитель — Мия, не собеседник


def test_realtime_events(client, make_user):
    pavel = make_user("pavel")
    rita = make_user("rita")
    cid = client.post("/conversations/direct", json={"username": "rita"}, headers=pavel).json()["id"]
    client.post(f"/conversations/{cid}/messages", json={"text": "первое"}, headers=pavel)

    rita_ws, rita_s = connect_ws(client, rita)
    try:
        # Павел заходит в сеть → Рита видит «в сети»
        pavel_ws, pavel_s = connect_ws(client, pavel)
        presence = wait_for(rita_s, "presence")
        assert presence["online"] is True
        assert client.get("/users/pavel", headers=rita).json()["online"] is True

        # Новое сообщение приходит мгновенно
        sent = client.post(f"/conversations/{cid}/messages", json={"text": "в реальном времени"}, headers=pavel).json()
        event = wait_for(rita_s, "message")
        assert event["message"]["id"] == sent["id"]
        assert event["message"]["text"] == "в реальном времени"

        # «Печатает…»
        pavel_s.send_json({"type": "typing", "conversation_id": cid})
        typing = wait_for(rita_s, "typing")
        assert typing == {"type": "typing", "conversation_id": cid, "user_id": typing["user_id"]}

        # Рита прочитала → Павел получает «прочитано»
        client.post(f"/conversations/{cid}/read", json={"message_id": sent["id"]}, headers=rita)
        read = wait_for(pavel_s, "read")
        assert read["last_read_message_id"] == sent["id"]

        # Проверка связи
        pavel_s.send_json({"type": "ping"})
        wait_for(pavel_s, "pong")

        # Павел закрыл вкладку → Рита видит «был в сети …»
        pavel_ws.__exit__(None, None, None)
        offline = wait_for(rita_s, "presence")
        assert offline["online"] is False and offline["last_seen_at"]
        profile = client.get("/users/pavel", headers=rita).json()
        assert profile["online"] is False and profile["last_seen_at"]
    finally:
        rita_ws.__exit__(None, None, None)


def test_ws_requires_auth(client):
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": "fake"})
        assert ws.receive_json()["type"] == "error"
