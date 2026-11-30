from datetime import datetime,timedelta,timezone
from sqlalchemy import select,func
from app.db import SessionLocal
from app.models import Story,StoryLike,StoryComment
from tests.test_stories import upload_photo


def expire(client,story_id):
    async def change():
        async with SessionLocal() as db:
            s=await db.get(Story,story_id)
            s.expires_at=datetime.now(timezone.utc)-timedelta(minutes=1)
            await db.commit()
    client.portal.call(change)


def test_personal_reactions_comments_preserved_and_private_archive(client,make_user):
    a,b,c=make_user('story_author_new'),make_user('story_fan_new'),make_user('story_stranger_new')
    client.post('/users/story_author_new/follow',headers=b)
    media=upload_photo(client,a)
    created=client.post('/stories',headers=a,json={'media_id':media['id'],'caption':'Обсуждение'}).json()
    sid=created['id']
    assert client.put(f'/stories/{sid}/like',headers=c).status_code==404
    for _ in range(2):
        liked=client.put(f'/stories/{sid}/like',headers=b)
        assert liked.status_code==200,liked.text
        assert liked.json()['likes_count']==1
    assert client.delete(f'/stories/{sid}/like',headers=b).json()['likes_count']==0
    client.put(f'/stories/{sid}/like',headers=b)
    r=client.post(f'/stories/{sid}/comments',headers=b,json={'text':'   Очень красиво!  '})
    assert r.status_code==201,r.text
    comment=r.json()
    assert comment['text']=='Очень красиво!'
    assert client.get(f'/stories/{sid}/comments',headers=a).json()['items'][0]['author']['username']=='story_fan_new'
    assert client.get(f'/stories/{sid}/comments',headers=c).status_code==404
    assert client.post(f'/stories/{sid}/comments',headers=b,json={'text':'   '}).status_code==422
    expire(client,sid)
    assert client.get(f'/stories/{sid}',headers=b).status_code==404
    assert client.get(f'/stories/{sid}/comments',headers=b).status_code==404
    archive=client.get('/stories/archive',headers=a).json()['items'][0]
    assert archive['likes_count']==1 and archive['comments_count']==1 and not archive['can_interact']
    assert len(client.get(f'/stories/{sid}/comments',headers=a).json()['items'])==1
    assert client.post(f'/stories/{sid}/comments',headers=a,json={'text':'После архива'}).status_code==404
    assert client.put(f'/stories/{sid}/like',headers=a).status_code==404
    # A commenter may remove their own text even after it becomes private archive content.
    assert client.delete(f"/stories/{sid}/comments/{comment['id']}",headers=b).status_code==204
    assert client.get(f'/stories/{sid}',headers=a).json()['comments_count']==0


def test_community_story_identity_members_and_shared_archive(client,make_user):
    owner,admin,member,outsider=[make_user(n) for n in ['story_group_owner','story_group_admin','story_group_member','story_group_outsider']]
    group=client.post('/communities',headers=owner,json={'slug':'story_space','name':'Истории пространства'}).json()
    for h in [admin,member]:
        assert client.post('/communities/story_space/join',headers=h).status_code in (200,204)
    assert client.put('/communities/story_space/members/story_group_admin/role',headers=owner,json={'role':'admin'}).status_code==204
    media=upload_photo(client,admin)
    assert client.post('/stories',headers=member,json={'media_id':media['id'],'community_id':group['id']}).status_code==403
    published=client.post('/stories',headers=admin,json={'media_id':media['id'],'community_id':group['id'],'caption':'От сообщества'})
    assert published.status_code==201,published.text
    story=published.json();sid=story['id']
    assert story['audience']=='members'
    feed=client.get('/stories/feed',headers=member).json()
    g=next(g for g in feed if g.get('community'))
    assert g['author'] is None and g['community']['id']==group['id']
    assert not g['stories'][0]['can_manage']
    assert client.get('/stories/feed',headers=outsider).json()==[]
    assert client.get(media['url'],headers=member).status_code==200
    assert client.get(media['url'],headers=outsider).status_code==404
    assert client.get(f'/stories/{sid}',headers=outsider).status_code==404
    client.put(f'/stories/{sid}/like',headers=member)
    comment=client.post(f'/stories/{sid}/comments',headers=member,json={'text':'Групповой комментарий'}).json()
    client.post(f'/stories/{sid}/view',headers=member)
    viewers=client.get(f'/stories/{sid}/viewers',headers=owner).json()
    assert len(viewers)==1 and viewers[0]['liked'] is True
    assert client.get(f'/stories/{sid}/viewers',headers=member).status_code==403
    expire(client,sid)
    assert client.get('/stories/archive',headers=admin).json()['items']==[]
    archive=client.get('/stories/archive',headers=owner,params={'community_id':group['id']})
    assert archive.status_code==200,archive.text
    assert archive.json()['community']['name']=='Истории пространства'
    assert archive.json()['items'][0]['likes_count']==1
    assert archive.json()['items'][0]['comments_count']==1
    assert client.get('/stories/archive',headers=member,params={'community_id':group['id']}).status_code==403
    # Restoring the file never makes an expired story public to members again.
    restored=client.post(f"/media/{media['id']}/restore",headers=owner)
    assert restored.status_code==200,restored.text
    assert client.get(media['url'],headers=owner).status_code==200
    assert client.get(media['url'],headers=member).status_code==404
    assert client.get(f'/stories/{sid}/comments',headers=owner).json()['items'][0]['id']==comment['id']
    assert client.put('/communities/story_space/members/story_group_admin/role',headers=owner,json={'role':'member'}).status_code==204
    assert client.get('/stories/archive',headers=admin,params={'community_id':group['id']}).status_code==403
    assert client.get(f'/stories/{sid}/comments',headers=admin).status_code==404
    assert client.post(f"/media/{media['id']}/restore",headers=admin).status_code==404
    assert client.get(media["url"],headers=admin).status_code==404
    assert client.get(f"/media/{media['id']}",headers=admin).status_code==404
    assert client.delete(f'/stories/{sid}',headers=admin).status_code==404
    assert client.delete(f'/stories/{sid}',headers=owner).status_code==204
    async def remaining():
        async with SessionLocal() as db:
            return [await db.scalar(select(func.count()).select_from(model).where(model.story_id==sid)) for model in [StoryLike,StoryComment]]
    assert client.portal.call(remaining)==[0,0]


def test_comment_pagination_and_moderation(client,make_user):
    a,b,c=make_user('story_pages_a'),make_user('story_pages_b'),make_user('story_pages_c')
    client.post('/users/story_pages_a/follow',headers=b)
    client.post('/users/story_pages_a/follow',headers=c)
    sid=client.post('/stories',headers=a,json={'media_id':upload_photo(client,a)['id']}).json()['id']
    ids=[]
    for i in range(5):
        r=client.post(f'/stories/{sid}/comments',headers=b,json={'text':f'Комментарий {i}'})
        assert r.status_code==201,r.text
        ids.append(r.json()['id'])
    first=client.get(f'/stories/{sid}/comments',headers=c,params={'count':2}).json()
    second=client.get(f'/stories/{sid}/comments',headers=c,params={'count':2,'before_id':first['next_before']}).json()
    assert not set(i['id'] for i in first['items'])&set(i['id'] for i in second['items'])
    assert client.delete(f'/stories/{sid}/comments/{ids[0]}',headers=c).status_code==403
    assert client.delete(f'/stories/{sid}/comments/{ids[0]}',headers=a).status_code==204


def test_upgrade_keeps_existing_stories_and_view_history():
    import asyncio
    from alembic import command
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession
    from app.models import User,Media,StoryView
    from app.migrate import alembic_config,upgrade_database
    from tests.test_migrations import new_engine
    async def run():
        engine=new_engine()
        await asyncio.to_thread(command.upgrade,alembic_config(engine.url.render_as_string(hide_password=False)),'0055')
        async with AsyncSession(engine,expire_on_commit=False) as db:
            user=User(username='migration_story',email='migration_story@example.test',password_hash='test-only',display_name='Автор',bio='')
            viewer=User(username='migration_view',email='migration_view@example.test',password_hash='test-only',display_name='Зритель',bio='')
            db.add_all([user,viewer]);await db.flush()
            media=Media(owner_id=user.id,path='migration.png',width=32,height=32)
            db.add(media);await db.flush()
            await db.execute(text("INSERT INTO stories (id,author_id,media_id,caption,audience,created_at,expires_at) VALUES (1,:author,:media,'Старая история','followers',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"),{'author':user.id,'media':media.id})
            db.add(StoryView(story_id=1,viewer_id=viewer.id));await db.commit()
        await upgrade_database(engine)
        async with engine.connect() as conn:
            assert (await conn.execute(text('SELECT count(*) FROM stories'))).scalar_one()==1
            assert (await conn.execute(text('SELECT count(*) FROM story_views'))).scalar_one()==1
        await engine.dispose()
    asyncio.run(run())
