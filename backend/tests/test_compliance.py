"""Регрессии: подтверждение правил, выгрузка и удаление файлов."""
import asyncio
import io

import pytest
from PIL import Image
from sqlalchemy import select

from app.db import SessionLocal
from app.models import FileDeletion
from app.services import erasure, storage
from tests.helpers import PASSWORD
from tests.test_media import upload


@pytest.mark.parametrize('path', ['/auth/signup', '/auth/register/start', '/auth/register'])
def test_registration_cannot_bypass_rules(client, path):
    payload = {'username': 'rules_missing', 'password': PASSWORD, 'display_name': 'Test',
               'email': 'rules_missing@example.com', 'code': '123456'}
    for extra in ({}, {'age_confirmed': True}, {'accepted_terms': True},
                  {'age_confirmed': False, 'accepted_terms': True}):
        response = client.post(path, json={**payload, **extra})
        assert response.status_code == 422


def test_google_existing_login_and_new_registration(client, monkeypatch):
    from app.services import bots
    monkeypatch.setattr(bots, 'verify_google_token', lambda _: {
        'sub': 'rules-google', 'email': 'rules-google@example.com', 'email_verified': True})
    assert client.post('/auth/google', json={'credential': 'x' * 20}).status_code == 422
    response = client.post('/auth/google', json={'credential': 'x' * 20,
        'age_confirmed': True, 'accepted_terms': True})
    assert response.status_code == 200 and response.json()['new_account']
    assert client.post('/auth/google', json={'credential': 'x' * 20}).status_code == 200


def test_export_includes_acceptance_and_reports_limit(client, make_user, monkeypatch):
    from app.services import export
    h = make_user('rules_export')
    client.post('/posts', json={'text': 'one'}, headers=h)
    client.post('/posts', json={'text': 'two'}, headers=h)
    result = client.get('/settings/export', headers=h)
    assert result.status_code == 200
    assert result.json()['registration']['rules_version'] == '2026-11-17'
    assert result.json()['registration']['age_confirmed_at']
    assert 'password_hash' not in result.text
    monkeypatch.setattr(export, 'MAX_ROWS', 1)
    result = client.get('/settings/export', headers=h)
    assert result.status_code == 409 and 'полной копии' in result.json()['detail']


def test_erasure_cleans_live_and_archived_files(client, make_user):
    h = make_user('rules_erase')
    media = upload(client, h).json()
    rel = media['url'].removeprefix('/files/')
    assert storage.to_archive(rel)
    poster = storage.save_file(b'poster')
    async def set_poster():
        from app.models import Media
        async with SessionLocal() as db:
            obj = await db.get(Media, media['id'])
            obj.poster_path = poster
            await db.commit()
    asyncio.run(set_poster())
    assert client.post('/settings/delete-account', json={'password': PASSWORD}, headers=h).status_code == 204
    assert not (storage.archive_root() / rel).exists()
    assert not (storage.media_root() / poster).exists()
    assert client.get('/users/me', headers=h).status_code == 401


def test_failed_erasure_is_retried(monkeypatch):
    rel = storage.save_file(b'pending')
    async def run():
        async with SessionLocal() as db:
            job = FileDeletion(path=rel, area='media')
            db.add(job)
            await db.commit()
            real_delete = storage.delete_rel
            def fail(_):
                raise OSError('test disk error')
            monkeypatch.setattr(storage, 'delete_rel', fail)
            await erasure.drain(db)
            assert await db.get(FileDeletion, job.id) is not None
            monkeypatch.setattr(storage, 'delete_rel', real_delete)
            await erasure.drain(db)
            assert await db.get(FileDeletion, job.id) is None
    asyncio.run(run())
    assert not (storage.media_root() / rel).exists()


def test_private_file_requires_access_even_with_known_url(client, make_user):
    from tests.helpers import register
    result = register(client, 'files_private', public=False)
    owner = {'Authorization': f"Bearer {result['access_token']}"}
    stranger = make_user('files_stranger')
    media = upload(client, owner).json()
    post = client.post('/posts', json={'text': 'private', 'media_ids': [media['id']]}, headers=owner)
    assert post.status_code == 201
    client.cookies.clear()
    assert client.get(media['url']).status_code == 404
    assert client.get(media['url'], headers=stranger).status_code == 404
    response = client.get(media['url'], headers=owner)
    assert response.status_code == 200 and response.headers['cache-control'] == 'private, no-store'
    # Cookie выставляется после API-запроса с токеном и разрешает только чтение файлов.
    assert client.get('/users/me', headers=owner).status_code == 200
    assert client.get(media['url']).status_code == 200
    assert client.get('/users/me').status_code == 401
    client.delete('/auth/media-session')
    assert client.get(media['url']).status_code == 404


def test_moderation_requires_reason_and_notifies_parties(client, make_user):
    from tests.test_security import set_role
    author = make_user('decision_author')
    reporter = make_user('decision_reporter')
    moderator = make_user('decision_moderator')
    set_role('decision_moderator', 'moderator')
    post = client.post('/posts', json={'text': 'reported'}, headers=author).json()
    assert client.post('/reports', json={'target_type': 'post', 'target_id': post['id'],
        'reason': 'abuse', 'comment': 'review'}, headers=reporter).status_code == 201
    data = {'target_type': 'post', 'target_id': post['id'], 'action': 'remove'}
    assert client.post('/moderation/resolve', json=data, headers=moderator).status_code == 422
    assert client.post('/moderation/resolve', json={**data, 'reason': 'Травля: правило сообщества'},
                       headers=moderator).status_code == 204
    for h in (author, reporter):
        conversations = client.get('/conversations', headers=h).json()
        bot = next(c for c in conversations if c['kind'] == 'roost')
        messages = client.get(f"/conversations/{bot['id']}/messages", headers=h).json()
        assert 'Травля' in str(messages) and 'пересмотр' in str(messages)


def test_profile_cannot_publish_another_file_by_url(client, make_user):
    owner = make_user('files_owner_guard')
    stranger = make_user('files_attacker_guard')
    media = upload(client, owner).json()
    response = client.patch('/users/me', json={'avatar_url': media['url']}, headers=stranger)
    assert response.status_code == 422
    assert client.get(media['url'], headers=stranger).status_code == 404
