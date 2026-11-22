from datetime import datetime,timezone
from types import SimpleNamespace
from app.db import SessionLocal
from app.models import Post
from app.services import profile_clock
from app.services.reward_extras import ARTIST_CODES
from tests.test_rewards import promote


def test_local_clock_boundaries_and_no_utc_fallback():
    user=SimpleNamespace(profile_timezone='Europe/Moscow')
    for stamp,hour in [('2026-11-22T00:59:59+00:00',3),('2026-11-22T01:00:00+00:00',4),('2026-11-22T01:59:59+00:00',4),('2026-11-22T02:00:00+00:00',5)]:
        assert profile_clock.publication_clock(user,datetime.fromisoformat(stamp))['local_hour']==hour
    user.profile_timezone='Asia/Yekaterinburg'
    r=profile_clock.publication_clock(user,datetime(2026,11,21,23,tzinfo=timezone.utc))
    assert r['local_hour']==4 and r['local_weekday']==6
    user.profile_timezone=None
    assert profile_clock.publication_clock(user)['local_hour'] is None


def test_post_keeps_publication_clock_private_and_timezone_change_does_not_rewrite(client,make_user,monkeypatch):
    user=make_user('local_night')
    assert client.put('/settings/timezone',headers=user,json={'timezone':'No/Such_Zone'}).status_code==422
    assert client.put('/settings/timezone',headers=user,json={'timezone':'Europe/Moscow'}).status_code==200
    original=profile_clock.publication_clock
    monkeypatch.setattr(profile_clock,'publication_clock',lambda me:original(me,datetime(2026,11,22,1,30,tzinfo=timezone.utc)))
    r=client.post('/posts',headers=user,json={'text':'Ночная мысль'})
    assert r.status_code==201,r.text
    assert 'local_hour' not in r.json()
    assert 'profile_timezone' not in client.get('/users/me',headers=user).json()
    assert client.put('/settings/timezone',headers=user,json={'timezone':'UTC'}).status_code==200
    items=client.get('/achievements',headers=user).json()['items']
    assert next(i for i in items if i['code']=='secret_night')['unlocked']
    async def clock():
        async with SessionLocal() as db:
            post=await db.get(Post,r.json()['id'])
            return post.local_hour,post.local_weekday
    assert client.portal.call(clock)==(4,6)
    exported=client.get('/settings/export?scope=all',headers=user).json()
    assert exported['account']['profile_timezone']=='UTC'
    assert exported['posts'][0]['local_hour']==4
    assert client.put('/settings/timezone',headers=user,json={'timezone':None}).status_code==200
    assert client.get('/settings',headers=user).json()['profile_timezone'] is None


def test_artist_only_admin_can_grant_complete_set_and_not_contest(client,make_user):
    admin=make_user('artist_admin');promote(client,'artist_admin')
    user=make_user('artist_recipient')
    data=client.get('/rewards',headers=user).json()
    items={i['code']:i for i in data['items']}
    for c in ARTIST_CODES:
        assert items[c]['manual'] and not items[c]['unlocked']
        assert items[c]['name']=='Художник'
        assert client.put('/rewards/selection',headers=user,json={'kind':items[c]['kind'],'code':c}).status_code==403
    board=client.get('/contest',headers=user).json()
    assert 'artist' not in {s['id'] for s in board['sets']}
    assert not set(ARTIST_CODES)&{p['code'] for p in board['prizes']}
    payload={'username':'artist_recipient','set_id':'artist','reason':'За арты Roost'}
    assert client.post('/rewards/admin/grant-set',headers=user,json=payload).status_code==403
    assert client.post('/rewards/admin/grant-set',headers=admin,json=payload).status_code==200
    assert client.post('/rewards/admin/grant-set',headers=admin,json=payload).status_code==200
    owned={i['code']:i for i in client.get('/rewards',headers=user).json()['items']}
    for c in ARTIST_CODES:
        assert owned[c]['unlocked']
        result=client.put('/rewards/selection',headers=user,json={'kind':items[c]['kind'],'code':c})
        assert result.status_code==200,result.text
    assert client.get('/settings',headers=user).json()['appearance']['options']['hue']==315
    assert not any(c in i['rewards'] for i in client.get('/achievements',headers=admin).json()['items'] for c in ARTIST_CODES)
