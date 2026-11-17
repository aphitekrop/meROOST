"""Push-уведомления: подписка устройства и что именно уходит на телефон."""
import json
import time

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.config import settings
from app.services import push, webpush

FCM = "https://fcm.googleapis.com/fcm/send/"


def device():
    key = ec.generate_private_key(ec.SECP256R1())
    keys = {"p256dh": webpush.b64u(webpush._public_bytes(key)), "auth": webpush.b64u(b"sixteen-bytes-ok")}
    return key, keys


@pytest.fixture
def outbox(monkeypatch):
    """Вместо отправки в интернет — складываем уведомления сюда."""
    sent = []

    async def fake_sender(sub, body, authorization):
        sent.append((sub.endpoint, body, authorization))
        return 201

    monkeypatch.setattr(settings, "push_enabled", True)
    monkeypatch.setattr(push, "sender", fake_sender)
    return sent


def wait_for(sent, n, timeout=3.0):
    end = time.time() + timeout
    while len(sent) < n and time.time() < end:
        time.sleep(0.05)
    return sent


def test_subscribe_validation(client, make_user):
    u = make_user("push_v")
    _, keys = device()
    assert client.get("/push/key").json()["public_key"]
    # Чужие адреса (в том числе внутри сети сервера) не принимаем
    for bad in ("https://127.0.0.1/x", "http://fcm.googleapis.com/x", "https://evil.example/x"):
        assert client.post("/push/subscribe", json={"endpoint": bad, "keys": keys}, headers=u).status_code == 400
    bad_keys = {"p256dh": "abc", "auth": "def"}
    assert client.post("/push/subscribe", json={"endpoint": FCM + "1", "keys": bad_keys}, headers=u).status_code == 400
    assert client.post("/push/subscribe", json={"endpoint": FCM + "1", "keys": keys}, headers=u).status_code == 204
    assert client.post("/push/unsubscribe", json={"endpoint": FCM + "1"}, headers=u).status_code == 204


def test_message_push_is_encrypted_for_device(client, make_user, outbox):
    alice = make_user("push_a")
    bob = make_user("push_b")
    key, keys = device()
    client.post("/push/subscribe", json={"endpoint": FCM + "bob", "keys": keys}, headers=bob)

    conv = client.post("/conversations/direct", json={"username": "push_b"}, headers=alice).json()["id"]
    client.post(f"/conversations/{conv}/messages", json={"text": "Привет, Боб!"}, headers=alice)

    endpoint, body, authorization = wait_for(outbox, 1)[0]
    assert endpoint == FCM + "bob" and authorization.startswith("vapid t=")
    assert "Боб".encode() not in body  # push-сервис видит только шифр
    payload = json.loads(webpush.decrypt(body, key, keys["auth"]))
    assert payload == {"url": f"/messages/{conv}", "tag": f"conv-{conv}", "title": "Push_A", "body": "Привет, Боб!"}

    # Скрыл текст в настройках — только «Новое сообщение»
    client.patch("/settings", json={"push_preview": False}, headers=bob)
    client.post(f"/conversations/{conv}/messages", json={"text": "секрет"}, headers=alice)
    payload = json.loads(webpush.decrypt(wait_for(outbox, 2)[1][1], key, keys["auth"]))
    assert payload["title"] == "Новое сообщение" and "секрет" not in json.dumps(payload, ensure_ascii=False)

    # Чат «без звука» — push не приходит; своё сообщение — тоже
    client.put(f"/conversations/{conv}/settings", json={"muted": True}, headers=bob)
    client.post(f"/conversations/{conv}/messages", json={"text": "тихо"}, headers=alice)
    client.post(f"/conversations/{conv}/messages", json={"text": "от Боба"}, headers=bob)
    time.sleep(0.5)
    assert len(outbox) == 2


def test_notification_push_and_dead_subscription(client, make_user, outbox, monkeypatch):
    author = make_user("push_c")
    fan = make_user("push_d")
    key, keys = device()
    client.post("/push/subscribe", json={"endpoint": FCM + "c", "keys": keys}, headers=author)
    post_id = client.post("/posts", json={"text": "пост"}, headers=author).json()["id"]
    client.post(f"/posts/{post_id}/like", headers=fan)
    payload = json.loads(webpush.decrypt(wait_for(outbox, 1)[0][1], key, keys["auth"]))
    assert payload["title"] == "Push_D" and "оценил" in payload["body"] and payload["url"] == f"/post/{post_id}"

    # Браузер отписался (сервис ответил 410) — подписку удаляем, больше не шлём
    async def gone(sub, body, authorization):
        outbox.append("gone")
        return 410

    monkeypatch.setattr(push, "sender", gone)
    client.post("/push/test", headers=author)
    wait_for(outbox, 2)
    client.post("/push/test", headers=author)
    time.sleep(0.5)
    assert outbox.count("gone") == 1
