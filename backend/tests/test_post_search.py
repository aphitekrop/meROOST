from app.services.hashtags import extract_hashtags


def publish(client, headers, text, **kwargs):
    r = client.post('/posts', headers=headers, json={'text': text, **kwargs})
    assert r.status_code == 201, r.text
    return r.json()['id']


def find(client, headers, q, **kwargs):
    r = client.get('/posts/search', headers=headers, params={'q': q, **kwargs})
    assert r.status_code == 200, r.text
    return r.json()


def test_exact_tags_and_literal_text(client, make_user):
    h = make_user('tag_writer')
    a = publish(client, h, 'Привет #КОТЫ #коты 100%', title='Зима')
    publish(client, h, '#коты_рыжие https://example.org/#коты слово#коты')
    assert [p['id'] for p in find(client, h, '#коты')['items']] == [a]
    assert [p['id'] for p in find(client, h, 'ЗИМА')['items']] == [a]
    assert [p['id'] for p in find(client, h, '%')['items']] == [a]
    for q in ['#', '#two words', '#' + 'a' * 65, '   ']:
        assert client.get('/posts/search', headers=h, params={'q': q}).status_code == 422
    assert client.get('/posts/search', params={'q': '#коты'}).status_code == 401


def test_search_privacy_and_blocks(client, make_user):
    owner = make_user('search_owner')
    visitor = make_user('search_visitor')
    public = publish(client, owner, 'Доступ #проверка')
    private = publish(client, owner, 'Секрет #проверка', audience='followers')
    assert [p['id'] for p in find(client, visitor, '#проверка')['items']] == [public]
    assert client.post('/users/search_owner/follow', headers=visitor).status_code == 204
    assert {p['id'] for p in find(client, visitor, '#проверка')['items']} == {public, private}
    assert client.patch('/settings', headers=owner, json={'posts_visibility': 'nobody'}).status_code == 200
    assert find(client, visitor, '#проверка')['items'] == []
    assert len(find(client, owner, '#проверка')['items']) == 2
    client.patch('/settings', headers=owner, json={'posts_visibility': 'everyone'})
    assert client.post('/users/search_owner/block', headers=visitor).status_code == 204
    assert find(client, visitor, 'Доступ')['items'] == []


def test_search_pagination_and_deletion(client, make_user):
    h = make_user('search_pages')
    ids = [publish(client, h, f'Запись {i} #страница') for i in range(4)]
    first = find(client, h, '#страница', count=2)
    second = find(client, h, '#страница', count=2, start_from=first['next_from'])
    assert [p['id'] for p in first['items'] + second['items']] == list(reversed(ids))
    assert client.delete(f'/posts/{ids[0]}', headers=h).status_code == 204
    assert len(find(client, h, '#страница')['items']) == 3


def test_unicode_and_tag_boundaries():
    assert extract_hashtags('#Straße #STRASSE #Коты #коты') == ['strasse', 'коты']
    assert extract_hashtags('https://example.org/#hidden слово#нет #' + 'a' * 65) == []
    assert extract_hashtags('#2026 #кот_рыжий') == ['2026', 'кот_рыжий']


def test_existing_posts_get_tags_without_text_changes():
    import asyncio
    from alembic import command
    from sqlalchemy import text
    from app.migrate import alembic_config
    from tests.test_migrations import new_engine

    async def scenario():
        engine = new_engine()
        cfg = alembic_config(engine.url.render_as_string(hide_password=False))
        await asyncio.to_thread(command.upgrade, cfg, '0001')
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO users (username,email,password_hash,display_name,bio,created_at) VALUES ('oldtags','oldtags@example.com','x','Old','','2026-01-01')"))
            await conn.execute(text("INSERT INTO posts (author_id,text,created_at,likes_count,comments_count,reposts_count) VALUES (1,:body,'2026-01-01',0,0,0)"), {'body': '#Коты #коты https://example.org/#hidden'})
        await asyncio.to_thread(command.upgrade, cfg, '0039')
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE posts SET title='#ЗИМА' WHERE id=1"))
        await asyncio.to_thread(command.upgrade, cfg, 'head')
        async with engine.connect() as conn:
            tags = (await conn.execute(text('SELECT tag FROM post_tags ORDER BY tag'))).scalars().all()
            body = (await conn.execute(text('SELECT text FROM posts WHERE id=1'))).scalar()
        await engine.dispose()
        return tags, body
    tags, body = asyncio.run(scenario())
    assert tags == ['зима', 'коты']
    assert body == '#Коты #коты https://example.org/#hidden'


def test_public_group_post_remains_searchable_with_private_author(client, make_user):
    owner = make_user('tag_group_owner')
    reader = make_user('tag_group_reader')
    response = client.post('/communities', headers=owner, json={'slug': 'tag_group', 'name': 'Группа'})
    assert response.status_code == 201, response.text
    group_id = response.json()['id']
    pid = publish(client, owner, 'Новости #группа', community_id=group_id, as_community=True)
    assert client.patch('/settings', headers=owner, json={'posts_visibility': 'nobody', 'profile_visibility': 'nobody'}).status_code == 200
    assert [p['id'] for p in find(client, reader, '#группа')['items']] == [pid]
    assert client.post('/users/tag_group_owner/block', headers=reader).status_code == 204
    assert find(client, reader, '#группа')['items'] == []


def test_suggestions_rank_public_tags_without_exposing_private_posts(client, make_user):
    owner = make_user('suggest_owner')
    reader = make_user('suggest_reader')
    other = make_user('suggest_other')
    publish(client, owner, 'Один #популярное #новое')
    publish(client, other, 'Другой #популярное')
    publish(client, owner, 'Только подписчикам #секрет', audience='followers')
    assert client.post('/users/suggest_owner/follow', headers=reader).status_code == 204
    path = '/posts/search/suggestions'
    assert client.get(path, headers=reader).json() == ['#популярное', '#новое']
    # Even the owner must not see private tags promoted as popular suggestions.
    assert '#секрет' not in client.get(path, headers=owner).json()
    assert client.patch('/settings', headers=owner, json={'profile_visibility': 'nobody'}).status_code == 200
    assert client.get(path, headers=reader).json() == ['#популярное']
    assert client.post('/users/suggest_other/block', headers=reader).status_code == 204
    assert client.get(path, headers=reader).json() == []
    assert client.get(path).status_code == 401
