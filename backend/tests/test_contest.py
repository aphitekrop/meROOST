from datetime import timedelta
from sqlalchemy import select
from app.db import SessionLocal
from app.models import User
from app.services import contest
from tests.test_rewards import signup, promote

def code(client,headers):
    return client.get('/rewards',headers=headers).json()['invite_code']

def test_ranking_two_circles_opt_out_and_page(client,make_user):
    a=make_user('contest_alpha')
    b=signup(client,'contest_beta',code(client,a))
    signup(client,'contest_gamma',code(client,b))
    c=make_user('contest_charlie')
    signup(client,'contest_delta',code(client,c))
    page=client.get('/contest',headers=a)
    assert page.status_code==200,page.text
    data=page.json()
    assert data['deadline']=='2026-12-06T21:00:00+00:00'
    assert [(i['user']['username'],i['score']) for i in data['items']]==[('contest_alpha',1.5),('contest_beta',1.0),('contest_charlie',1.0)]
    assert data['me']['place']==1 and data['me']['participating']
    assert client.get('/contest',headers=a,params={'limit':1}).json()['next_offset']==1
    assert client.put('/contest/participation',headers=a,json={'participate':False}).status_code==200
    assert all(i['user']['username']!='contest_alpha' for i in client.get('/contest',headers=c).json()['items'])
    assert client.get('/rewards',headers=a).json()['progress']['score']==1.5
    assert client.put('/contest/participation',headers=a,json={'participate':True}).status_code==200
    assert client.get('/contest',headers=a).json()['me']['place']==1
    assert all(set(i['user'])=={'id','username','display_name','avatar_url','cosmetics'} for i in data['items'])
    assert client.get('/contest').status_code==401
    assert all(s['id']!='first_light' for s in data['sets'])

def test_final_places_and_separate_prizes(client,make_user,monkeypatch):
    people=[]
    for n in range(3):
        h=make_user(f'contest_winner{n}')
        for j in range(3-n):signup(client,f'contest_guest{n}{j}',code(client,h))
        people.append(h)
    first,second,third=people
    complete=['invite_10','active_7','lunar_name','badge_moon','palette_violet']
    assert client.post('/contest/prize',headers=first,json={'codes':complete}).status_code==409
    monkeypatch.setattr(contest,'now',lambda:contest.DEADLINE+timedelta(seconds=1))
    data=client.get('/contest',headers=first).json()
    assert data['ended'] and data['me']['place']==1
    signup(client,'contest_late',code(client,third))
    assert client.get('/contest',headers=third).json()['me']['score']==1
    assert client.post('/contest/prize',headers=first,json={'codes':['beta_founder','beta_profile','helper_3']}).status_code==422
    assert client.post('/contest/prize',headers=first,json={'codes':complete}).status_code==200
    assert client.post('/contest/prize',headers=first,json={'codes':complete}).status_code==200
    achievements=client.get('/achievements',headers=first).json()['items']
    assert not next(a for a in achievements if a['code']=='day_7')['unlocked']
    owned=client.get('/rewards',headers=first).json()['items']
    assert all(next(i for i in owned if i['code']==c)['unlocked'] for c in complete)
    assert client.post('/contest/prize',headers=second,json={'codes':complete}).status_code==422
    assert client.post('/contest/prize',headers=second,json={'codes':['invite_10','active_90','helper_2']}).status_code==200
    assert client.post('/contest/prize',headers=third,json={'codes':['sakura_frame','sakura_name']}).status_code==200
    outsider=make_user('contest_outsider')
    assert client.post('/contest/prize',headers=outsider,json={'codes':['sakura_frame','sakura_name']}).status_code==403
    client.put('/contest/participation',headers=first,json={'participate':False})
    assert client.get('/contest',headers=second).json()['me']['place']==2
    assert client.put('/contest/participation',headers=first,json={'participate':True}).status_code==409

def test_admin_exclusion_and_bans(client,make_user):
    admin=make_user('contest_admin');promote(client,'contest_admin')
    user=make_user('contest_checked');signup(client,'contest_checked_guest',code(client,user))
    payload={'username':'contest_checked','exclude':True,'reason':'Подтверждённые дубли'}
    assert client.put('/contest/admin/exclusion',headers=user,json=payload).status_code==403
    assert client.put('/contest/admin/exclusion',headers=admin,json=payload).status_code==200
    assert client.get('/contest',headers=user).json()['me']['excluded']
    assert not client.get('/contest',headers=admin).json()['items']
    assert client.put('/contest/admin/exclusion',headers=admin,json={**payload,'exclude':False}).status_code==200
    async def ban():
        async with SessionLocal() as db:
            u=await db.scalar(select(User).where(User.username=='contest_checked_guest'))
            u.banned_until=contest.DEADLINE+timedelta(days=30)
            await db.commit()
    client.portal.call(ban)
    assert not client.get('/contest',headers=user).json()['items']


def test_prize_permissions_repeat_and_limited_tampering(client,make_user,monkeypatch):
    from app.models import RewardGrant
    from sqlalchemy import func
    winner=make_user('contest_secure_winner')
    peer=make_user('contest_secure_peer')
    signup(client,'contest_secure_guest',code(client,winner))
    monkeypatch.setattr(contest,'now',lambda:contest.DEADLINE+timedelta(seconds=1))
    client.get('/contest',headers=winner)
    for codes in (['invalid','active_7','lunar_name'],['invite_10','invite_10','lunar_name'],['invite_10','active_7'],['beta_founder','active_7','lunar_name'],['invite_10','beta_profile','lunar_name'],['invite_10','active_7','helper_3']):
        assert client.post('/contest/prize',headers=winner,json={'codes':codes}).status_code==422
    complete=['sakura_frame','sakura_profile','sakura_name','badge_leaf','palette_rose']
    assert client.post('/contest/prize',headers=winner,json={'codes':complete[:3]}).status_code==422
    assert client.post('/contest/prize',headers=winner,json={'codes':complete[:-1]+['palette_mint']}).status_code==422
    assert client.post('/contest/prize',headers=peer,json={'codes':complete,'user_id':1}).status_code==403
    assert client.post('/contest/prize',headers=winner,json={'codes':complete}).status_code==200
    assert client.post('/contest/prize',headers=winner,json={'codes':list(reversed(complete))}).status_code==200
    assert client.post('/contest/prize',headers=winner,json={'codes':['cyber_frame','cyber_profile','cyber_name']}).status_code==409
    async def count():
        async with SessionLocal() as db:
            uid=await db.scalar(select(User.id).where(User.username=='contest_secure_winner'))
            return await db.scalar(select(func.count()).select_from(RewardGrant).where(RewardGrant.user_id==uid,RewardGrant.code.in_(complete)))
    assert client.portal.call(count)==5
    data=client.get('/contest',headers=winner).json()
    assert data['me']['choice']==complete


import pytest

@pytest.mark.parametrize('set_id',['lunar','aurora','pickmi','sakura','cyber','atlantis','phoenix'])
def test_every_full_set_can_be_received_and_applied(client,make_user,monkeypatch,set_id):
    winner=make_user('contest_set_winner')
    signup(client,'contest_set_guest',code(client,winner))
    monkeypatch.setattr(contest,'now',lambda:contest.DEADLINE+timedelta(seconds=1))
    data=client.get('/contest',headers=winner).json()
    selected=next(s for s in data['sets'] if s['id']==set_id)
    codes=[p['code'] for p in selected['parts']]
    if set_id=='pickmi':
        assert 'badge_heart' in codes and 'invite_badge' not in codes
    response=client.post('/contest/prize',headers=winner,json={'codes':codes})
    assert response.status_code==200,response.text
    for part in selected['parts']:
        applied=client.put('/rewards/selection',headers=winner,json={'kind':part['kind'],'code':part['code']})
        assert applied.status_code==200,applied.text
        if part['kind']=='palette':
            assert applied.json()['appearance']['options']['hue']==part['hue']
        else:
            assert applied.json()['equipped'][part['kind']]==part['code']
