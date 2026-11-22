import json
from sqlalchemy import select
from app.db import SessionLocal
from app.models import AchievementGrant, AchievementState, RewardGrant, User
from tests.helpers import PASSWORD


def test_30_main_and_15_secrets_without_locked_conditions(client,make_user):
    user=make_user('journal_reader')
    r=client.get('/achievements',headers=user)
    assert r.status_code==200,r.text
    data=r.json()
    assert data['main_total']==30 and data['secret_total']==15
    assert len([i for i in data['items'] if not i['secret']])==30
    hidden=[i for i in data['items'] if i['secret'] and not i['unlocked']]
    assert len(hidden)==15
    for item in hidden:
        assert item['name']=='???' and item['target'] is None and item['current'] is None
        assert item['rarity'] is None and item['rewards']==[] and item['code'].startswith('unknown_')
    assert 'secret_bridge' not in r.text and 'Два берега' not in r.text
    progress=client.get('/rewards',headers=user).json()['progress']
    assert 'both_clients' not in progress and 'creator' not in progress
    assert data['showcase']==[]


def test_unique_awards_and_seen_do_not_create_awards(client,make_user):
    user=make_user('journal_once')
    for _ in range(3):
        assert client.get('/achievements',headers=user).status_code==200
    unread=client.get('/achievements/updates',headers=user).json()['items']
    assert 'welcome' in [i['code'] for i in unread]
    client.post('/achievements/seen',headers=user,json={'codes':[i['code'] for i in unread]+['secret_helper']})
    assert client.get('/achievements/updates',headers=user).json()['items']==[]
    async def check():
        async with SessionLocal() as db:
            uid=await db.scalar(select(User.id).where(User.username=='journal_once'))
            grants=(await db.scalars(select(AchievementGrant).where(AchievementGrant.user_id==uid))).all()
            assert len({g.code for g in grants})==len(grants)
            assert 'secret_helper' not in {g.code for g in grants}
            assert await db.get(AchievementState,uid) is not None
    client.portal.call(check)


def test_progress_follows_actions_and_keeps_award_after_deletion(client,make_user):
    user=make_user('journal_writer')
    initial=client.get('/achievements',headers=user).json()
    assert not next(i for i in initial['items'] if i['code']=='post_first')['unlocked']
    post=client.post('/posts',headers=user,json={'text':'Настоящая первая запись'})
    assert post.status_code==201,post.text
    updates=client.get('/achievements/updates',headers=user).json()['items']
    assert 'post_first' in {i['code'] for i in updates}
    journal=client.get('/achievements',headers=user).json()
    assert next(i for i in journal['items'] if i['code']=='post_first')['unlocked']
    assert next(i for i in journal['items'] if i['code']=='post_days')['current']==1
    assert client.delete('/posts/'+str(post.json()['id']),headers=user).status_code==204
    again=client.get('/achievements',headers=user).json()
    assert next(i for i in again['items'] if i['code']=='post_first')['unlocked']
    assert next(i for i in again['items'] if i['code']=='post_days')['current']==0


def test_comments_count_other_authors_and_distinct_threads(client,make_user):
    author,reader=make_user('journal_host'),make_user('journal_reply')
    mine=client.post('/posts',headers=reader,json={'text':'Моя запись'}).json()['id']
    client.post(f'/posts/{mine}/comments',headers=reader,json={'text':'Свой комментарий'})
    data=client.get('/achievements',headers=reader).json()
    assert next(i for i in data['items'] if i['code']=='comment_first')['current']==0
    for n in range(3):
        post=client.post('/posts',headers=author,json={'text':f'Обсуждение {n}'}).json()['id']
        client.post(f'/posts/{post}/comments',headers=reader,json={'text':f'Ответ {n}'})
    data=client.get('/achievements',headers=reader).json()
    thread=next(i for i in data['items'] if i['code']=='comment_threads')
    assert thread['current']==3 and thread['target']==10 and not thread['unlocked']


def test_opt_in_showcase_respects_privacy_and_ownership(client,make_user):
    owner,viewer=make_user('journal_private'),make_user('journal_viewer')
    data=client.get('/achievements',headers=owner).json()
    codes=[i['code'] for i in data['items'] if i['unlocked']][:2]
    assert client.get('/achievements/profile/journal_private',headers=viewer).json()['items']==[]
    assert client.put('/achievements/showcase',headers=owner,json={'codes':['secret_helper']}).status_code==403
    assert client.put('/achievements/showcase',headers=owner,json={'codes':[codes[0],codes[0]]}).status_code==422
    assert client.put('/achievements/showcase',headers=owner,json={'codes':['a','b','c','d']}).status_code==422
    assert client.put('/achievements/showcase',headers=owner,json={'codes':codes}).status_code==200
    assert [i['code'] for i in client.get('/achievements/profile/journal_private',headers=viewer).json()['items']]==codes
    client.post('/settings/privacy/mode',headers=owner,json={'accepted_policy':True,'mode':'private'})
    assert client.get('/achievements/profile/journal_private',headers=viewer).json()['items']==[]
    assert len(client.get('/achievements/profile/journal_private',headers=owner).json()['items'])==len(codes)
    assert 'achievement_showcase' not in client.get('/users/journal_private',headers=viewer).json()


def test_legacy_collection_unlocks_corresponding_achievements_and_exports(client,make_user):
    user=make_user('journal_legacy')
    async def seed():
        async with SessionLocal() as db:
            uid=await db.scalar(select(User.id).where(User.username=='journal_legacy'))
            db.add_all([RewardGrant(user_id=uid,code='active_90'),RewardGrant(user_id=uid,code='beta_founder'),RewardGrant(user_id=uid,code='helper_3',reason='Исправлена ошибка')])
            await db.commit()
    client.portal.call(seed)
    data=client.get('/achievements',headers=user).json()
    unlocked={i['code'] for i in data['items'] if i['unlocked']}
    assert {'secret_beta','secret_helper'} <= unlocked
    assert 'day_90' not in unlocked
    assert next(i for i in client.get('/rewards',headers=user).json()['items'] if i['code']=='active_90')['unlocked']
    exported=client.get('/settings/export?scope=all',headers=user).json()
    assert any(a['code']=='secret_beta' for a in exported['achievements']['earned'])
    assert 'beta_founder' in json.dumps(exported['customization'])
    assert client.post('/settings/delete-account',headers=user,json={'password':PASSWORD}).status_code==204
    async def deleted():
        async with SessionLocal() as db:
            assert (await db.scalars(select(AchievementGrant))).all()==[]
            assert (await db.scalars(select(AchievementState))).all()==[]
    client.portal.call(deleted)
