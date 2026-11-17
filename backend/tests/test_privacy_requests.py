import asyncio
from datetime import datetime, timezone

from sqlalchemy import delete, select

from app.db import SessionLocal
from app.models import ErasureReceipt, FileDeletion, PrivacyRequest, User
from app.routers.privacy_requests import add_months
from app.services.erasure_ledger import export_ledger, replay_ledger
from tests.helpers import PASSWORD
from tests.test_security import set_role


def test_calendar_month_deadlines():
    assert add_months(datetime(2024, 1, 31, tzinfo=timezone.utc), 1).day == 29
    assert add_months(datetime(2025, 1, 31, tzinfo=timezone.utc), 1).day == 28
    assert add_months(datetime(2025, 12, 31, tzinfo=timezone.utc), 2) == datetime(2026, 2, 28, tzinfo=timezone.utc)


def test_request_access_history_extension_and_conflict(client, make_user):
    owner, other, admin = make_user('rights_owner'), make_user('rights_other'), make_user('rights_admin')
    set_role('rights_admin', 'admin')
    created = client.post('/privacy/requests', json={'kind': 'access', 'details': 'Нужна копия всех данных'}, headers=owner)
    assert created.status_code == 201
    assert created.headers['cache-control'] == 'no-store'
    item = created.json()
    assert item['status'] == 'new' and len(item['history']) == 1
    assert client.get('/privacy/requests', headers=other).json() == []
    assert client.get('/privacy/admin/requests', headers=other).status_code == 403
    payload = {'status': 'in_review', 'response': 'Собираем данные', 'expected_updated_at': item['updated_at'],
               'extend_months': 2, 'extension_reason': 'Нужны сведения из архивного хранилища'}
    changed = client.patch('/privacy/admin/requests/' + item['id'], json=payload, headers=admin)
    assert changed.status_code == 200, changed.text
    changed = changed.json()
    assert changed['extended_at'] and len(changed['history']) == 2
    assert client.patch('/privacy/admin/requests/' + item['id'], json=payload, headers=admin).status_code == 409
    assert client.get('/privacy/requests', headers=owner).json()[0]['response'] == 'Собираем данные'
    done = {'status': 'completed', 'response': 'Копия предоставлена через согласованный канал', 'expected_updated_at': changed['updated_at']}
    assert client.patch('/privacy/admin/requests/' + item['id'], json=done, headers=admin).status_code == 200
    assert client.patch('/privacy/admin/requests/' + item['id'], json={**done, 'status': 'in_review'}, headers=admin).status_code == 409


def test_banned_user_can_request_data_and_moderator_cannot_read(client, make_user):
    from tests.test_security import sql
    h, mod = make_user('rights_banned'), make_user('rights_mod')
    set_role('rights_mod', 'moderator')
    sql("UPDATE users SET banned_until = '2099-01-01 00:00:00' WHERE username = 'rights_banned'")
    result = client.post('/privacy/requests', json={'kind': 'objection', 'details': 'Проверьте основание обработки'}, headers=h)
    assert result.status_code == 201
    assert client.get('/privacy/requests', headers=h).status_code == 200
    assert client.get('/privacy/admin/requests', headers=mod).status_code == 403


def test_cannot_extend_without_reason_or_after_first_month(client, make_user):
    h, admin = make_user('rights_extend'), make_user('rights_extend_admin')
    set_role('rights_extend_admin', 'admin')
    item = client.post('/privacy/requests', json={'kind': 'other', 'details': 'Вопрос'}, headers=h).json()
    data = {'status': 'in_review', 'response': 'Ответ', 'expected_updated_at': item['updated_at'], 'extend_months': 1}
    assert client.patch('/privacy/admin/requests/' + item['id'], json=data, headers=admin).status_code == 422
    async def age():
        async with SessionLocal() as db:
            row = await db.get(PrivacyRequest, item['id'])
            row.created_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
            await db.commit()
    asyncio.run(age())
    assert client.patch('/privacy/admin/requests/' + item['id'], json={**data, 'extension_reason': 'Сложность'}, headers=admin).status_code == 422


def test_erasure_receipt_export_and_restore_replay(client, make_user, tmp_path):
    h = make_user('ledger_owner')
    async def identity():
        async with SessionLocal() as db:
            u = await db.scalar(select(User).where(User.username == 'ledger_owner'))
            return u.id, u.created_at
    uid, created = asyncio.run(identity())
    result = client.post('/settings/delete-account', json={'password': PASSWORD}, headers=h)
    assert result.status_code == 204 and len(result.headers['x-erasure-receipt']) == 32
    filename = tmp_path / 'ledger.json'
    async def run():
        assert await export_ledger(filename) == 1
        async with SessionLocal() as db:
            await db.execute(delete(ErasureReceipt))
            db.add(User(id=uid, username='restored_owner', display_name='Restored', password_hash='test', created_at=created))
            await db.commit()
        assert (await replay_ledger(filename))['matched'] == 1
        async with SessionLocal() as db:
            assert await db.get(User, uid) is not None  # dry run не удаляет
        assert (await replay_ledger(filename, apply=True))['matched'] == 1
        assert (await replay_ledger(filename, apply=True))['already_absent'] == 1
        async with SessionLocal() as db:
            assert await db.get(User, uid) is None
    asyncio.run(run())


def test_ledger_does_not_delete_reused_user_id(client, make_user, tmp_path):
    h = make_user('ledger_old')
    client.post('/settings/delete-account', json={'password': PASSWORD}, headers=h)
    filename = tmp_path / 'ledger.json'
    asyncio.run(export_ledger(filename))
    new = make_user('ledger_new')  # SQLite может повторно выдать удалённый id
    result = asyncio.run(replay_ledger(filename, apply=True))
    assert result['matched'] == 0
    assert client.get('/users/me', headers=new).status_code == 200


def test_cleanup_status_is_admin_only(client, make_user):
    h, admin = make_user('cleanup_reader'), make_user('cleanup_admin')
    set_role('cleanup_admin', 'admin')
    assert client.get('/privacy/admin/cleanup', headers=h).status_code == 403
    assert client.get('/privacy/admin/cleanup', headers=admin).json()['pending_files'] == 0


def test_owner_can_reply_and_requests_are_in_export(client, make_user):
    owner, other, admin = make_user('rights_reply'), make_user('rights_reply_other'), make_user('rights_reply_admin')
    set_role('rights_reply_admin', 'admin')
    item = client.post('/privacy/requests', json={'kind': 'rectification', 'details': 'Исправить данные'}, headers=owner).json()
    waiting = client.patch('/privacy/admin/requests/' + item['id'], headers=admin, json={
        'status': 'waiting_user', 'response': 'Уточните поле', 'expected_updated_at': item['updated_at']}).json()
    payload = {'message': 'Поле описания профиля', 'expected_updated_at': waiting['updated_at']}
    assert client.post('/privacy/requests/' + item['id'] + '/reply', json=payload, headers=other).status_code == 404
    replied = client.post('/privacy/requests/' + item['id'] + '/reply', json=payload, headers=owner)
    assert replied.status_code == 200 and replied.json()['status'] == 'in_review'
    exported = client.get('/settings/export', headers=owner).json()
    assert exported['privacy_requests'][0]['id'] == item['id']
    assert len(exported['privacy_request_history']) == 3
    from tests.test_security import sql
    raw = sql('SELECT details FROM privacy_requests WHERE id = :id', id=item['id'])[0][0]
    assert 'Исправить данные' not in raw


def test_purge_keeps_open_requests_and_dry_run_changes_nothing(client, make_user):
    from app.services.privacy_records import purge_closed
    h = make_user('rights_purge')
    item = client.post('/privacy/requests', json={'kind': 'other', 'details': 'Открытый запрос'}, headers=h).json()
    async def run():
        async with SessionLocal() as db:
            db.add(PrivacyRequest(id='a' * 32, user_id=None, kind='other', details='Старый ответ', status='completed',
                due_at=datetime(2020, 2, 1, tzinfo=timezone.utc), closed_at=datetime(2020, 1, 2, tzinfo=timezone.utc)))
            await db.commit()
        before = datetime(2021, 1, 1, tzinfo=timezone.utc)
        assert (await purge_closed(before))['closed_requests'] == 1
        async with SessionLocal() as db:
            assert await db.get(PrivacyRequest, 'a' * 32) is not None
        await purge_closed(before, apply=True)
        async with SessionLocal() as db:
            assert await db.get(PrivacyRequest, item['id']) is not None
            assert await db.get(PrivacyRequest, 'a' * 32) is None
    asyncio.run(run())
