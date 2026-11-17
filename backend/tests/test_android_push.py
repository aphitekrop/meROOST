import asyncio
import json
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select, text
from app.config import settings
from app.db import SessionLocal
from app.models import AndroidPushSubscription
from app.services import fcm
from tests.test_push import wait_for

@pytest.fixture
def android(monkeypatch):
    monkeypatch.setattr(settings, "push_enabled", True)
    monkeypatch.setattr(settings, "fcm_enabled", True)
    monkeypatch.setattr(settings, "fcm_credentials_file", "/unused-test-credentials.json")
    sent = []
    async def fake(sub, payload):
        sent.append((sub.user_id, sub.binding, payload))
        return 200
    monkeypatch.setattr(fcm, "sender", fake)
    return sent

def device(binding="a" * 32):
    return {"token": "test-fcm-device-token-value-123456", "binding": binding}

def test_registration_ownership_rebinding_and_encryption(client, make_user, android):
    a, b = make_user("native_a"), make_user("native_b")
    assert client.post("/push/android/subscribe", json=device()).status_code == 401
    assert client.post("/push/android/subscribe", json=device(), headers=a).status_code == 204
    async def check():
        async with SessionLocal() as db:
            raw = (await db.execute(text("select token from android_push_subscriptions"))).scalar()
            assert "test-fcm-device" not in raw
    client.portal.call(check)
    assert client.post("/push/android/subscribe", json=device("b" * 32), headers=b).status_code == 204
    assert client.post("/push/android/unsubscribe", json=device(), headers=a).status_code == 204
    client.post("/push/test", headers=b)
    assert wait_for(android, 1)[0][1] == "b" * 32
    client.post("/push/android/unsubscribe", json=device("b" * 32), headers=b)
    async def count():
        async with SessionLocal() as db:
            assert (await db.scalars(select(AndroidPushSubscription))).all() == []
    client.portal.call(count)
    client.post("/push/android/subscribe", json=device("c" * 32), headers=b)
    from tests.helpers import PASSWORD
    assert client.post("/settings/delete-account", json={"password": PASSWORD}, headers=b).status_code == 204
    client.portal.call(count)

def test_message_mute_and_revocation(client, make_user, android):
    a, b = make_user("native_c"), make_user("native_d")
    client.post("/push/android/subscribe", json=device(), headers=b)
    conv = client.post("/conversations/direct", json={"username": "native_d"}, headers=a).json()["id"]
    client.post(f"/conversations/{conv}/messages", json={"text": "private text"}, headers=a)
    wait_for(android, 1)
    assert len(android) == 1
    client.put(f"/conversations/{conv}/settings", json={"muted": True}, headers=b)
    client.post(f"/conversations/{conv}/messages", json={"text": "muted"}, headers=a)
    client.portal.call(asyncio.sleep, .1)
    assert len(android) == 1
    client.post("/settings/logout-all", headers=b)
    client.portal.call(fcm.send_to, [android[0][0]], {"url": "/notifications"})
    assert len(android) == 1

def test_disabled_configuration_and_input(client, make_user, monkeypatch):
    u = make_user("native_e")
    monkeypatch.setattr(settings, "fcm_enabled", False)
    assert client.get("/push/android/config").json() == {"enabled": False}
    assert client.post("/push/android/subscribe", json=device(), headers=u).status_code == 503
    assert client.post("/push/android/subscribe", json={"token": "x", "binding": "bad"}, headers=u).status_code == 422

def test_provider_receives_generic_data_only(monkeypatch):
    monkeypatch.setattr(settings, "fcm_project_id", "meroost-dd126")
    monkeypatch.setattr(fcm, "access_token", AsyncMock(return_value="fake-access-token"))
    captured = []
    class Response:
        status_code = 200
        content = b'{}'
        def json(self): return {}
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, url, **kwargs): captured.append(kwargs['json']); return Response()
    monkeypatch.setattr(fcm.httpx, "AsyncClient", Client)
    from types import SimpleNamespace
    assert asyncio.run(fcm._post(SimpleNamespace(token="test", binding="a" * 32), {"title": "Alice", "body": "private", "url": "https://evil.example"})) == 200
    serialized = json.dumps(captured)
    assert 'Alice' not in serialized and 'private' not in serialized
    assert captured[0]['message']['data']['url'] == '/notifications'
    assert 'notification' not in captured[0]['message']
