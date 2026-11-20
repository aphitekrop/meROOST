from sqlalchemy import select
from app.db import SessionLocal
from app.models import ActivityDay, User
from app.realtime import ConnectionManager
from app.services import activity


def test_clients_share_daily_row_and_export(client, make_user):
    user = make_user('client_reader')
    for kind in ['android', 'android', 'web', 'web', 'not-a-client']:
        assert client.get('/users/me', headers={**user, 'X-Roost-Client': kind}).status_code == 200
    async def check():
        async with SessionLocal() as db:
            uid = await db.scalar(select(User.id).where(User.username == 'client_reader'))
            rows = (await db.scalars(select(ActivityDay).where(ActivityDay.user_id == uid))).all()
            assert len(rows) == 1 and rows[0].used_android and rows[0].used_web
    client.portal.call(check)
    exported = client.get('/settings/export?scope=all', headers=user)
    assert exported.status_code == 200, exported.text
    row = exported.json()['activity_days'][-1]
    assert row['android'] is True and row['web'] is True


def test_counts_are_unique_and_admin_only(client, make_user):
    owner, a, b = make_user('client_boss'), make_user('client_a'), make_user('client_b')
    async def promote():
        async with SessionLocal() as db:
            user = await db.scalar(select(User).where(User.username == 'client_boss'))
            user.role = 'admin'
            await db.commit()
    client.portal.call(promote)
    client.get('/users/me', headers={**a, 'X-Roost-Client': 'android'})
    client.get('/users/me', headers={**a, 'X-Roost-Client': 'web'})
    client.get('/users/me', headers={**b, 'X-Roost-Client': 'web'})
    assert client.get('/admin/stats', headers=a).status_code == 403
    result = client.get('/admin/stats', headers=owner)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data['today_android'] == 1 and data['today_web'] == 2 and data['today_both'] == 1
    assert data['today_unknown'] >= 1


def test_online_counts_deduplicate_tabs():
    manager = ConnectionManager()
    a, b, c, d, e = object(), object(), object(), object(), object()
    manager.connect(1, a, 'web'); manager.connect(1, b, 'web'); manager.connect(1, c, 'android')
    manager.connect(2, d, 'web'); manager.connect(3, e)
    assert manager.client_counts() == {'online_android': 1, 'online_web': 2, 'online_both': 1, 'online_unknown': 1}
    manager.disconnect(1, a); manager.disconnect(1, b)
    assert manager.client_counts()['online_web'] == 1
    manager.disconnect(1, c)
    assert c not in manager._client_types and manager.client_counts()['online_android'] == 0


def test_websocket_client_and_legacy_auth(client, make_user):
    h = make_user('client_socket')
    token = h['Authorization'].removeprefix('Bearer ')
    from app.realtime import manager
    with client.websocket_connect('/ws') as web:
        web.send_json({'type': 'auth', 'token': token, 'client': 'web'})
        assert web.receive_json()['type'] == 'ready'
        with client.websocket_connect('/ws') as apk:
            apk.send_json({'type': 'auth', 'token': token, 'client': 'android'})
            assert apk.receive_json()['type'] == 'ready'
            assert manager.client_counts()['online_both'] == 1
        assert manager.client_counts()['online_android'] == 0
    assert manager.client_counts()['online_web'] == 0
    with client.websocket_connect('/ws') as legacy:
        legacy.send_json({'type': 'auth', 'token': token})
        assert legacy.receive_json()['type'] == 'ready'
        assert manager.client_counts()['online_unknown'] == 1
    assert manager.client_counts()['online_unknown'] == 0
    assert activity.client_kind(['bad']) == 'unknown'
