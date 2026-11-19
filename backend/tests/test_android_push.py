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


def test_preview_follows_setting_and_redacts_queued_messages(client, make_user, android):
    a, b = make_user('preview_sender'), make_user('preview_reader')
    assert client.post('/push/android/subscribe', json=device(), headers=b).status_code == 204
    conv = client.post('/conversations/direct', json={'username': 'preview_reader'}, headers=a).json()['id']
    client.post(f'/conversations/{conv}/messages', json={'text': 'Предпросмотр сообщения'}, headers=a)
    first = wait_for(android, 1)[0]
    assert first[2]['preview'] is True
    assert first[2]['body'] == 'Предпросмотр сообщения'
    assert client.patch('/settings', json={'push_preview': False}, headers=b).status_code == 200
    client.post(f'/conversations/{conv}/messages', json={'text': 'Не отправлять в Google'}, headers=a)
    hidden = wait_for(android, 2)[1][2]
    assert hidden['preview'] is False and 'body' not in hidden and 'title' not in hidden
    client.portal.call(fcm.send_to, [first[0]], {'preview': True, 'title': 'Sender', 'body': 'Already queued', 'url': '/messages/1'})
    assert android[-1][2]['preview'] is False
    assert 'body' not in android[-1][2] and 'title' not in android[-1][2]


def test_fcm_preview_is_bounded_and_explicit(monkeypatch):
    monkeypatch.setattr(settings, 'fcm_project_id', 'meroost-dd126')
    monkeypatch.setattr(fcm, 'access_token', AsyncMock(return_value='fake-token'))
    captured = []
    class Response:
        status_code = 200
        content = b'{}'
        def json(self): return {}
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, url, **kwargs): captured.append(kwargs['json']['message']); return Response()
    monkeypatch.setattr(fcm.httpx, 'AsyncClient', Client)
    from types import SimpleNamespace
    sub = SimpleNamespace(token='test', binding='a' * 32)
    asyncio.run(fcm._post(sub, {'preview': True, 'title': 'Alice', 'body': 'Длинное сообщение ' * 100, 'url': '/messages/12', 'avatar': '/files/aa/' + 'a' * 32 + '.webp', 'event': 'message'}))
    assert captured[-1]['data']['title'] == 'Alice'
    assert captured[-1]['data']['preview'] == '1'
    assert len(captured[-1]['data']['body']) <= 240
    assert captured[-1]['data']['url'] == '/messages/12'
    assert captured[-1]['data']['event'] == 'message'
    assert captured[-1]['data']['avatar'] == '/api/files/aa/' + 'a' * 32 + '.webp'
    assert 'notification' not in captured[-1]
    asyncio.run(fcm._post(sub, {'title': 'Alice', 'body': 'Secret', 'url': '/messages/12'}))
    assert captured[-1]['data']['preview'] == '0'
    assert captured[-1]['data']['avatar'] == ''
    assert 'Alice' not in json.dumps(captured[-1]) and 'Secret' not in json.dumps(captured[-1])


def test_secret_message_never_marks_native_payload_for_preview(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from app.routers.messenger import _push_message
    from app.services import push
    db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [(42, True)])))
    captured = Mock()
    monkeypatch.setattr(push, 'send', captured)
    asyncio.run(_push_message(db, SimpleNamespace(id=1, kind='direct'), SimpleNamespace(display_name='Alice'),
        SimpleNamespace(text='opaque placeholder', secret_payload='encrypted envelope'), [42]))
    assert captured.call_args_list[0].args[1]['preview'] is False


def test_diagnostics_do_not_print_keys_or_oauth_token(client, make_user, android, monkeypatch, tmp_path, capsys):
    key = tmp_path / 'service.json'
    key.write_text(json.dumps({'type': 'service_account', 'project_id': 'meroost-dd126', 'private_key': 'PRIVATE-KEY-MUST-NOT-PRINT'}))
    monkeypatch.setattr(settings, 'fcm_credentials_file', str(key))
    monkeypatch.setattr(settings, 'fcm_project_id', 'meroost-dd126')
    monkeypatch.setattr(fcm, 'access_token', AsyncMock(return_value='OAUTH-TOKEN-MUST-NOT-PRINT'))
    client.portal.call(fcm.diagnose)
    output = capsys.readouterr().out
    assert 'успешно' in output and 'Подписки Android:' in output
    assert 'PRIVATE-KEY' not in output and 'OAUTH-TOKEN' not in output


def test_social_events_include_actor_avatar_and_respect_preview(client, make_user, android):
    from tests.test_media import png_bytes
    author = make_user('rich_author')
    actor = make_user('rich_actor')
    avatar = client.post('/users/me/avatar', headers=actor, files={'file': ('avatar.png', png_bytes(), 'image/png')}).json()['avatar_url']
    client.post('/push/android/subscribe', json=device(), headers=author)
    pid = client.post('/posts', headers=author, json={'text': 'Текст моей записи', 'title': 'Название записи'}).json()['id']
    assert client.post(f'/posts/{pid}/like', headers=actor).status_code in (200, 204)
    liked = wait_for(android, 1)[-1][2]
    assert liked['preview'] is True and liked['event'] == 'like'
    assert liked['avatar'] == avatar and 'Название записи' in liked['body']
    assert client.post(f'/posts/{pid}/comments', headers=actor, json={'text': 'Текст комментария'}).status_code == 201
    commented = wait_for(android, 2)[-1][2]
    assert commented['event'] == 'comment' and commented['avatar'] == avatar
    assert 'Текст комментария' in commented['body']
    assert client.patch('/settings', headers=author, json={'push_preview': False}).status_code == 200
    assert client.post(f'/posts/{pid}/comments', headers=actor, json={'text': 'Скрытый комментарий'}).status_code == 201
    hidden = wait_for(android, 3)[-1][2]
    assert hidden['preview'] is False
    assert 'avatar' not in hidden and 'title' not in hidden and 'body' not in hidden


def test_anonymous_forum_mention_has_no_real_avatar():
    from types import SimpleNamespace
    from app.services.notifications import _push_payload
    n = SimpleNamespace(type='mention', forum=SimpleNamespace(anonymous=True, title='Форум'), message_id=None,
        post_id=None, forum_id=12, actor_id=42, comment=None, post=None,
        actor=SimpleNamespace(username='hidden_person', display_name='Real person', avatar_url='/files/aa/' + 'a' * 32 + '.webp'))
    payload = _push_payload(n, SimpleNamespace(push_preview=True))
    assert payload['title'] == 'Аноним' and payload['avatar'] is None
    assert 'Real person' not in json.dumps(payload) and 'hidden_person' not in json.dumps(payload)


def test_avatar_filter_only_allows_roost_file_paths():
    valid = '/files/aa/' + 'a' * 32 + '.webp'
    assert fcm.safe_avatar(valid) == '/api' + valid
    for path in [None, 'https://evil.example/a.webp', valid + '?token=secret', '/files/../secret.webp', '/files/aa/bad.webp']:
        assert fcm.safe_avatar(path) == ''
