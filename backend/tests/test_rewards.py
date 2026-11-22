from datetime import timedelta
from sqlalchemy import select
from app.db import SessionLocal
from app.models import ActivityDay, User
from app.services.activity import today
from tests.helpers import PASSWORD


def promote(client, username):
    async def change():
        async with SessionLocal() as db:
            user = await db.scalar(select(User).where(User.username == username))
            user.role = 'admin'
            await db.commit()
    client.portal.call(change)


def signup(client, username, code=None):
    r = client.post('/auth/signup', json=dict(username=username, password=PASSWORD, age_confirmed=True, accepted_terms=True, invite_code=code))
    assert r.status_code == 201, r.text
    return {'Authorization': 'Bearer ' + r.json()['access_token']}


def test_locked_selection_and_admin_beta_final_closure(client, make_user):
    owner, user = make_user('reward_owner'), make_user('reward_user')
    promote(client, 'reward_owner')
    data = client.get('/rewards', headers=user).json()
    assert data['equipped'] == {} and all(not i['unlocked'] for i in data['items'] if i['kind'] in ('frame','profile','name','palette') and i['code']!='starter_frame')
    assert next(i for i in data['items'] if i['code'] == 'beta_founder')['description'] == ''
    assert client.put('/rewards/selection', headers=user, json={'kind':'frame','code':'beta_founder'}).status_code == 403
    grant = dict(username='reward_user', code='beta_founder')
    assert client.post('/rewards/admin/grant', headers=user, json=grant).status_code == 403
    assert client.post('/rewards/admin/grant', headers=owner, json=grant).status_code == 200
    assert client.post('/rewards/admin/grant', headers=owner, json=grant).status_code == 200
    assert client.put('/rewards/selection', headers=user, json={'kind':'name','code':'beta_founder'}).status_code == 403
    assert client.put('/rewards/selection', headers=user, json={'kind':'frame','code':'beta_founder'}).status_code == 200
    assert client.get('/users/me', headers=user).json()['cosmetics']['frame'] == 'beta_founder'
    assert client.post('/rewards/admin/close-beta', headers=owner).status_code == 200
    assert client.post('/rewards/admin/grant', headers=owner, json=dict(username='reward_owner',code='beta_founder')).status_code == 409
    assert client.get('/rewards', headers=user).json()['equipped']['frame'] == 'beta_founder'
    assert client.post('/rewards/admin/grant',headers=owner,json=dict(username='reward_user',code='helper_3',reason='Подтверждён полезный отчёт')).status_code == 200
    assert client.put('/rewards/selection', headers=user, json={'kind':'frame','code':None}).json()['equipped'] == {}


def test_manual_helpers_require_admin_and_reason(client, make_user):
    user, owner = make_user('helper_user'), make_user('helper_owner')
    promote(client, 'helper_owner')
    payload=dict(username='helper_user',code='helper_3',reason='Нашёл воспроизводимую ошибку загрузки')
    assert client.post('/rewards/admin/grant', headers=user, json=payload).status_code == 403
    assert client.post('/rewards/admin/grant', headers=owner, json={**payload,'reason':' '}).status_code == 422
    assert client.post('/rewards/admin/grant', headers=owner, json={**payload,'code':'invite_50'}).status_code == 400
    assert client.post('/rewards/admin/grant', headers=owner, json=payload).status_code == 200
    data=client.get('/rewards',headers=user).json()
    assert next(i for i in data['items'] if i['code']=='helper_3')['reason'] == ''
    assert next(i for i in client.get('/settings/export?scope=all',headers=user).json()['customization']['rewards'] if i['code']=='helper_3')['reason']==payload['reason']


def test_referral_two_circles_only_and_private_score(client, make_user):
    a = make_user('invite_a')
    ca=client.get('/rewards',headers=a).json()['invite_code']
    b=signup(client,'invite_b',ca)
    cb=client.get('/rewards',headers=b).json()['invite_code']
    c=signup(client,'invite_c',cb)
    cc=client.get('/rewards',headers=c).json()['invite_code']
    signup(client,'invite_d',cc)
    progress=client.get('/rewards',headers=a).json()['progress']
    assert (progress['direct'],progress['second'],progress['score']) == (1,1,1.5)
    assert client.get('/rewards/profile/invite_a').json() == {'score':None}
    client.put('/rewards/visibility',headers=a,json={'show':True})
    assert client.get('/rewards/profile/invite_a').json() == {'score':1.5}
    # Invalid code never prevents registration or creates an attribution.
    bad=signup(client,'invite_bad','invalid')
    assert client.get('/rewards',headers=bad).json()['progress']['score'] == 0
    assert client.get('/rewards',headers=a).json()['invite_code'] == ca


def test_automatic_tiers_and_export(client, make_user, monkeypatch):
    from app.services import rewards
    monkeypatch.setattr(rewards, "ACTIVITY_START", today()-timedelta(days=100))
    owner=make_user('tier_owner')
    async def seed():
        async with SessionLocal() as db:
            user=await db.scalar(select(User).where(User.username=='tier_owner'))
            for n in range(1,90): db.add(ActivityDay(user_id=user.id,day=today()-timedelta(days=n)))
            from app.models import Follow
            for n in range(300):
                peer=User(username=f'tier_friend{n}',display_name='Friend',password_hash='',inviter_id=user.id if n<50 else None)
                db.add(peer)
                await db.flush()
                db.add(Follow(follower_id=peer.id,followee_id=user.id))
            await db.commit()
    client.portal.call(seed)
    for _ in range(2):
        data=client.get('/rewards',headers=owner).json()
        owned={i['code'] for i in data['items'] if i['unlocked']}
        assert owned >= {'invite_badge','invite_10','invite_30','invite_50','active_7','active_30','active_90','helper_2'}
    assert client.put('/rewards/selection',headers=owner,json={'kind':'profile','code':'active_90'}).status_code == 200
    exported=client.get('/settings/export?scope=all',headers=owner).json()['customization']
    assert len(exported['rewards']) >= 9
    assert exported['equipped']['profile'] == 'active_90'
    assert client.get('/users/tier_owner',headers=owner).json()['cosmetics']['profile'] == 'active_90'


def test_referral_erasure_preserves_other_accounts(client, make_user):
    owner=make_user('erase_inviter')
    code=client.get('/rewards',headers=owner).json()['invite_code']
    friend=signup(client,'erase_invited',code)
    r=client.post('/settings/delete-account',headers=owner,json={'password':PASSWORD})
    assert r.status_code == 204, r.text
    assert client.get('/users/me',headers=friend).status_code == 200
    async def check():
        async with SessionLocal() as db:
            user=await db.scalar(select(User).where(User.username=='erase_invited'))
            assert user.inviter_id is None
    client.portal.call(check)


def test_email_and_google_attribution_only_on_creation(client, make_user, monkeypatch):
    from app.services import bots
    owner=make_user('mixed_inviter')
    code=client.get('/rewards',headers=owner).json()['invite_code']
    payload=dict(username='mixed_email',display_name='Email user',email='mixed_email@example.com',password=PASSWORD,age_confirmed=True,accepted_terms=True,invite_code=code)
    start=client.post('/auth/register/start',json=payload)
    assert start.status_code == 200, start.text
    assert client.post('/auth/register',json={**payload,'code':start.json()['dev_code']}).status_code == 201
    monkeypatch.setattr(bots,'verify_google_token',lambda _:dict(sub='reward-google-sub',email='reward-google@example.com',email_verified=True,name='Google user'))
    google=client.post('/auth/google',json=dict(credential='test-google-credential',age_confirmed=True,accepted_terms=True,invite_code=code))
    assert google.status_code == 200, google.text
    assert google.json()['new_account'] is True
    # A later Google login with a different referral code never reassigns the account.
    other=make_user('mixed_other')
    other_code=client.get('/rewards',headers=other).json()['invite_code']
    again=client.post('/auth/google',json=dict(credential='test-google-credential',invite_code=other_code))
    assert again.status_code == 200 and not again.json()['new_account']
    assert client.get('/rewards',headers=owner).json()['progress']['direct'] == 2
    assert client.get('/rewards',headers=other).json()['progress']['direct'] == 0



def test_admin_preview_is_not_grant_and_disappears_after_demotion(client, make_user):
    owner=make_user('preview_owner')
    promote(client, 'preview_owner')
    assert client.post('/rewards/admin/close-beta', headers=owner).status_code == 200
    assert client.put('/rewards/selection', headers=owner, json={'kind':'frame','code':'beta_founder'}).status_code == 200
    data=client.get('/rewards', headers=owner).json()
    assert data['equipped']['frame'] == 'beta_founder'
    assert next(i for i in data['items'] if i['code']=='beta_founder')['unlocked'] is False
    assert client.get('/users/preview_owner', headers=owner).json()['cosmetics'] == {'frame':'beta_founder'}
    async def demote():
        async with SessionLocal() as db:
            user=await db.scalar(select(User).where(User.username=='preview_owner'))
            user.role='user'
            await db.commit()
    client.portal.call(demote)
    assert not client.get('/users/preview_owner', headers=owner).json()['cosmetics']
    assert client.put('/rewards/selection', headers=owner, json={'kind':'frame','code':'beta_founder'}).status_code == 403


def test_moderator_symbol_opt_in_and_role_checked_server_side(client, make_user):
    user=make_user('quiet_moderator')
    assert client.put('/rewards/selection',headers=user,json={'kind':'moderator','code':'shield'}).status_code == 403
    async def role(value):
        async with SessionLocal() as db:
            u=await db.scalar(select(User).where(User.username=='quiet_moderator'))
            u.role=value
            await db.commit()
    client.portal.call(role,'moderator')
    data=client.get('/rewards',headers=user).json()
    assert data['can_moderator_badge'] is True and 'moderator' not in data['equipped']
    assert client.put('/rewards/selection',headers=user,json={'kind':'frame','code':'beta_founder'}).status_code == 403
    assert client.put('/rewards/selection',headers=user,json={'kind':'moderator','code':'shield'}).status_code == 200
    public=client.get('/users/quiet_moderator',headers=user).json()
    assert public['cosmetics']['moderator']=='shield' and 'role' not in public
    client.put('/rewards/selection',headers=user,json={'kind':'moderator','code':None})
    assert not client.get('/users/quiet_moderator',headers=user).json()['cosmetics']
    client.put('/rewards/selection',headers=user,json={'kind':'moderator','code':'shield'})
    client.portal.call(role,'user')
    assert not client.get('/users/quiet_moderator',headers=user).json()['cosmetics']


def test_star_color_requires_reward_and_preserves_other_selection(client, make_user):
    user=make_user('colored_star')
    assert client.put('/rewards/selection',headers=user,json={'kind':'badge_color','code':'rose'}).status_code == 403
    async def unlock():
        from app.models import RewardGrant
        async with SessionLocal() as db:
            u=await db.scalar(select(User).where(User.username=='colored_star'))
            db.add(RewardGrant(user_id=u.id,code='invite_badge'))
            await db.commit()
    client.portal.call(unlock)
    assert client.put('/rewards/selection',headers=user,json={'kind':'badge','code':'invite_badge'}).status_code == 200
    assert client.put('/rewards/selection',headers=user,json={'kind':'badge_color','code':'rose'}).json()['equipped'] == {'badge':'invite_badge','badge_color':'rose'}
    assert client.put('/rewards/selection',headers=user,json={'kind':'badge_color','code':'<script>'}).status_code == 403
    assert client.put('/rewards/selection',headers=user,json={'kind':'name','code':'helper_1'}).status_code == 403



def test_activity_starts_from_launch_day_and_catalog_order(client, make_user):
    from app.services.rewards import ACTIVITY_START
    user=make_user('fresh_days')
    async def seed():
        async with SessionLocal() as db:
            u=await db.scalar(select(User).where(User.username=='fresh_days'))
            for n in range(1,100):
                db.add(ActivityDay(user_id=u.id,day=ACTIVITY_START-timedelta(days=n)))
            await db.commit()
    client.portal.call(seed)
    data=client.get('/rewards',headers=user).json()
    assert data['activity_start']=='2026-11-22'
    assert data['progress']['days']==1  # Only today's request, not the 99 old days.
    journal=client.get('/achievements',headers=user).json()
    assert all(not i['unlocked'] for i in journal['items'] if i['code'] in ('day_3','day_7','day_14','day_30','day_90'))
    assert next(i for i in data['items'] if i['kind']=='profile')['code']=='beta_profile'
    assert next(i for i in data['items'] if i['kind']=='name')['code']=='helper_3'
    targets={i['code']:i['target'] for i in journal['items']}
    assert targets['followers_10']==25 and targets['followers_50']==300


def test_admin_has_moderation_toggle_and_gold_profile_requires_separate_grant(client, make_user):
    owner,user=make_user('gold_admin'),make_user('gold_user')
    promote(client,'gold_admin')
    assert client.get('/rewards',headers=owner).json()['can_moderator_badge'] is True
    assert client.put('/rewards/selection',headers=owner,json={'kind':'moderator','code':'shield'}).status_code==200
    assert client.get('/users/gold_admin',headers=user).json()['cosmetics']['moderator']=='shield'
    assert client.post('/rewards/admin/grant',headers=owner,json=dict(username='gold_user',code='beta_founder')).status_code==200
    data=client.get('/rewards',headers=user).json()
    gold=next(i for i in data['items'] if i['code']=='beta_profile')
    assert not gold['unlocked'] and gold['description']=='' and gold['name']=='limited'
    assert client.post('/rewards/admin/grant',headers=owner,json=dict(username='gold_user',code='beta_profile')).status_code==200
    assert client.put('/rewards/selection',headers=user,json={'kind':'profile','code':'beta_profile'}).status_code==200
    client.post('/rewards/admin/close-beta',headers=owner)
    assert client.post('/rewards/admin/grant',headers=owner,json=dict(username='gold_admin',code='beta_profile')).status_code==409
