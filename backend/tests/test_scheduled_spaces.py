from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from app.db import SessionLocal
from app.models import ScheduledPost, Post, CommunityMember
from app.services.scheduled_posts import publish_one
from tests.test_media import png_bytes, upload


def later():
    return (datetime.now(timezone.utc)+timedelta(hours=2)).isoformat()


def due(client, item_id):
    async def change():
        async with SessionLocal() as db:
            await db.execute(update(ScheduledPost).where(ScheduledPost.id==item_id).values(publish_at=datetime.now(timezone.utc)-timedelta(minutes=1)))
            await db.commit()
    client.portal.call(change)


def test_schedule_private_media_poll_once(client, make_user):
    author, other = make_user('queue_author'), make_user('queue_other')
    image=upload(client,author,png_bytes(),'queue.png','image/png').json()
    post={'title':'Будущее','text':'Ещё не опубликовано','media_ids':[image['id']],
          'poll':{'question':'Выбор?','options':['Да','Нет'],'multiple':True}}
    response=client.post('/scheduled-posts',headers=author,json={'publish_at':later(),'post':post})
    assert response.status_code==201,response.text
    item=response.json()
    assert client.get('/scheduled-posts',headers=other).json()==[]
    assert client.delete(f"/scheduled-posts/{item['id']}",headers=other).status_code==404
    assert client.post('/posts',headers=author,json={'text':'Повтор','media_ids':[image['id']]}).status_code==400
    assert client.portal.call(publish_one) is False
    due(client,item['id'])
    assert client.portal.call(publish_one) is True
    assert client.portal.call(publish_one) is False
    assert client.get('/scheduled-posts',headers=author).json()==[]
    async def find():
        async with SessionLocal() as db:
            return await db.scalar(select(Post.id).where(Post.author_id==item['author_id'],Post.title=='Будущее'))
    post_id=client.portal.call(find)
    assert post_id
    actual=client.get(f'/posts/{post_id}',headers=other)
    assert actual.status_code==200,actual.text
    assert actual.json()['media'][0]['id']==image['id']
    assert client.get(f'/posts/{post_id}/poll',headers=other).json()['multiple'] is True


def test_space_identity_and_revoked_author(client,make_user):
    owner, member=make_user('space_owner'),make_user('space_member')
    c=client.post('/communities',headers=owner,json={'slug':'test_space','name':'Пространство'}).json()
    path='/communities/test_space'
    assert client.patch(path,headers=member,json={'theme':'rose'}).status_code==403
    changed=client.patch(path,headers=owner,json={'theme':'rose','rules':'Будьте добры'})
    assert changed.status_code==200,changed.text
    assert client.get(path).json()['theme']=='rose'
    data={'publish_at':later(),'post':{'text':'Запись пространства','community_id':c['id'],'as_community':True}}
    assert client.post('/scheduled-posts',headers=member,json=data).status_code==403
    response=client.post('/scheduled-posts',headers=owner,json=data)
    assert response.status_code==201,response.text
    item=response.json()
    assert client.get('/scheduled-posts',params={'community_id':c['id']},headers=member).status_code==403
    async def revoke():
        async with SessionLocal() as db:
            role=await db.get(CommunityMember,(c['id'],item['author_id']))
            role.role='member'
            await db.commit()
    client.portal.call(revoke)
    due(client,item['id'])
    assert client.portal.call(publish_one) is True
    async def check():
        async with SessionLocal() as db:
            row=await db.get(ScheduledPost,item['id'])
            return row.error,await db.scalar(select(Post.id).where(Post.community_id==c['id']))
    error,post=client.portal.call(check)
    assert error and not post


def test_schedule_edit_cancel_and_mentions(client,make_user):
    owner=make_user('queue_editor')
    client.post('/communities',headers=owner,json={'slug':'queue_editor','name':'Другое пространство'})
    body={'publish_at':later(),'post':{'text':'Первая версия'}}
    assert client.post('/scheduled-posts',headers=owner,json={**body,'publish_at':'2026-01-01T00:00:00'}).status_code==422
    item=client.post('/scheduled-posts',headers=owner,json=body).json()
    changed=client.patch(f"/scheduled-posts/{item['id']}",headers=owner,json={**body,'post':{'text':'Новая версия'}})
    assert changed.status_code==200,changed.text
    assert changed.json()['post']['text']=='Новая версия'
    assert client.delete(f"/scheduled-posts/{item['id']}",headers=owner).status_code==204
    assert client.get('/scheduled-posts',headers=owner).json()==[]
    r=client.post('/posts',headers=owner,json={'text':'Привет @c/queue_editor и @c/missing_space'})
    assert r.status_code==201,r.text
    assert 'c/queue_editor' in r.json()['allowed_mentions']
    assert 'c/missing_space' not in r.json()['allowed_mentions']


def test_development_private_and_failed_media_retained(client,make_user):
    owner,visitor=make_user('dev_owner'),make_user('dev_visitor')
    c=client.post('/communities',headers=owner,json={'slug':'dev_space','name':'Развитие'}).json()
    assert client.get('/communities/dev_space/development',headers=visitor).status_code==403
    summary=client.get('/communities/dev_space/development',headers=owner)
    assert summary.status_code==200,summary.text
    assert summary.json()['members']==1 and summary.json()['posts']==0
    image=upload(client,owner,png_bytes(),'future.png','image/png').json()
    data={'publish_at':later(),'post':{'text':'С медиа','media_ids':[image['id']],'community_id':c['id'],'as_community':True}}
    response=client.post('/scheduled-posts',headers=owner,json=data)
    assert response.status_code==201,response.text
    item=response.json()
    assert client.patch(f"/scheduled-posts/{item['id']}",headers=owner,json=data).status_code==200
    from app.models import Media, scheduled_media
    async def unavailable():
        async with SessionLocal() as db:
            media=await db.get(Media,image['id'])
            media.status='failed'
            await db.commit()
    client.portal.call(unavailable)
    due(client,item['id'])
    assert client.portal.call(publish_one) is True
    queue=client.get('/scheduled-posts',headers=owner,params={'community_id':c['id']}).json()
    assert queue[0]['error']
    assert client.portal.call(publish_one) is False
    async def reserved():
        async with SessionLocal() as db:
            return await db.scalar(select(scheduled_media.c.media_id).where(scheduled_media.c.schedule_id==item['id']))
    assert client.portal.call(reserved)==image['id']
    assert client.delete(f"/scheduled-posts/{item['id']}",headers=owner).status_code==204
    assert client.portal.call(reserved) is None
