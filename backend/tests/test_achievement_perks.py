from sqlalchemy import select
from app.db import SessionLocal
from app.models import User
from app.services.achievement_catalog import CATALOG
from app.services.rewards import BY_CODE


def test_every_achievement_has_real_reward_and_sets_are_separate():
    main=[a for a in CATALOG if not a['secret']]
    assert len(main)==30
    assert all(a['rewards'] for a in CATALOG)
    assert all(code in BY_CODE for a in CATALOG for code in a['rewards'])
    assert len({a['rewards'][0] for a in main})==30
    for set_id in ('sakura','cyber','atlantis','phoenix'):
        parts=[r for r in BY_CODE.values() if r.get('set_id')==set_id]
        assert {r['kind'] for r in parts}=={'frame','profile','name'}
        sources=[a['code'] for a in CATALOG if any(r['code'] in a['rewards'] for r in parts)]
        assert len(set(sources))==3


def test_palette_permission_on_both_settings_and_wardrobe(client,make_user,monkeypatch):
    from datetime import timedelta
    from app.services import rewards
    from app.services.activity import today
    monkeypatch.setattr(rewards,"ACTIVITY_START",today()-timedelta(days=3))
    user=make_user('perks_palette')
    assert client.put('/rewards/selection',headers=user,json={'kind':'palette','code':'palette_violet'}).status_code==403
    denied=client.patch('/settings',headers=user,json={'appearance':{'options':{'hue':280}}})
    assert denied.status_code==403,denied.text
    assert client.patch('/settings',headers=user,json={'appearance':{'options':{'hue':999}}}).status_code==422
    assert client.patch('/settings',headers=user,json={'appearance':{'options':{'hue':224,'font':'mono'}}}).status_code==200
    # Palettes now require activity; welcome gives only a plain frame.
    seed_days(client,'perks_palette',3)
    r=client.put('/rewards/selection',headers=user,json={'kind':'palette','code':'palette_mint'})
    assert r.status_code==200,r.text
    assert r.json()['appearance']['options']=={'hue':160,'font':'mono'}
    assert 'palette' not in r.json()['equipped']
    assert client.get('/rewards',headers=user).json()['palette']=='palette_mint'
    assert client.get('/users/perks_palette',headers=user).json()['cosmetics'] is None
    assert client.put('/rewards/selection',headers=user,json={'kind':'palette','code':None}).json()['appearance']['options']['hue']==211


def test_simple_achievement_unlocks_symbols_and_hard_days_open_only_one_set_piece(client,make_user,monkeypatch):
    from datetime import timedelta
    from app.services import rewards
    from app.services.activity import today
    monkeypatch.setattr(rewards,"ACTIVITY_START",today()-timedelta(days=100))
    user=make_user('perks_unlock')
    # Bio is intentionally enough: no real name, photo, email or public profile required.
    assert client.patch('/users/me',headers=user,json={'bio':'Люблю рисовать'}).status_code==200
    assert client.patch('/settings',headers=user,json={'appearance':{'options':{'hue':160}}}).status_code==403
    post=client.post('/posts',headers=user,json={'text':'Первая заметка'})
    assert post.status_code==201,post.text
    data=client.get('/rewards',headers=user).json()
    assert next(i for i in data['items'] if i['code']=='badge_pen')['unlocked']
    assert not next(i for i in data['items'] if i['code']=='sakura_frame')['unlocked']
    seed_days(client,'perks_unlock',90)
    data=client.get('/rewards',headers=user).json()
    pieces={i['code']:i for i in data['items'] if i.get('set_id')=='sakura'}
    assert pieces['sakura_profile']['unlocked']
    assert not pieces['sakura_frame']['unlocked'] and not pieces['sakura_name']['unlocked']
    assert client.put('/rewards/selection',headers=user,json={'kind':'profile','code':'sakura_profile'}).status_code==200
    assert client.put('/rewards/selection',headers=user,json={'kind':'frame','code':'sakura_frame'}).status_code==403
    async def check():
        async with SessionLocal() as db:
            u=await db.scalar(select(User).where(User.username=='perks_unlock'))
            assert u.cosmetics=={'profile':'sakura_profile'}
    client.portal.call(check)


def test_original_themes_are_independent_three_piece_sets(client,make_user):
    from app.services.rewards import BASE_SETS
    user=make_user('perks_original_sets')
    items=client.get('/rewards',headers=user).json()['items']
    assert len(BASE_SETS)==4
    for set_id,(name,codes) in BASE_SETS.items():
        pieces=[i for i in items if i.get('set_id')==set_id]
        assert {i['code'] for i in pieces}==set(codes)
        assert {i['kind'] for i in pieces}=={'frame','profile','name'}
        assert {i['set_name'] for i in pieces}=={name}
        assert not any(i['unlocked'] for i in pieces)
    assert next(i for i in items if i['code']=='beta_profile')['description']==''


def test_palette_names_and_features_keep_existing_codes(client,make_user):
    user=make_user('perks_theme_names')
    items={i['code']:i for i in client.get('/rewards',headers=user).json()['items'] if i['kind']=='palette'}
    assert len(items)==7
    assert items['palette_rose']['name']=='Пикми'
    assert items['palette_rose']['motif']=='hearts' and items['palette_rose']['hue']==330
    assert all(i.get('features') and i['motif'] for code,i in items.items() if code!='palette_amber')
    assert items['palette_amber']['name']=='limited' and items['palette_amber']['description']==''
    for hue in (180,199,217,239,245):
        assert client.patch('/settings',headers=user,json={'appearance':{'options':{'hue':hue}}}).status_code==200



def seed_days(client,username,n):
    from datetime import timedelta
    from app.models import ActivityDay
    from app.services.activity import today
    async def seed():
        async with SessionLocal() as db:
            uid=await db.scalar(select(User.id).where(User.username==username))
            for day in range(1,n):
                db.add(ActivityDay(user_id=uid,day=today()-timedelta(days=day)))
            await db.commit()
    client.portal.call(seed)
