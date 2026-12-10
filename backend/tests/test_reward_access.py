from sqlalchemy import select
from app.db import SessionLocal
from app.models import AchievementGrant, RewardGrant, User
from app.services.reward_extras import MANUAL_CODES, PINK_REQUIREMENTS


def role(client,username,value):
    async def apply():
        async with SessionLocal() as db:
            user=await db.scalar(select(User).where(User.username==username))
            user.role=value
            await db.commit()
    client.portal.call(apply)


def test_only_admin_sees_locked_secret_rules_and_rewards(client,make_user):
    user=make_user('secret_permissions')
    for value in ('user','moderator'):
        role(client,'secret_permissions',value)
        data=client.get('/achievements?reveal=true',headers=user).json()
        hidden=[i for i in data['items'] if i['secret']]
        assert len(hidden)==15
        assert all(i['name']=='???' and not i['rewards'] and i['target'] is None for i in hidden)
        assert not any(i.get('admin_visible') for i in hidden)
    role(client,'secret_permissions','admin')
    data=client.get('/achievements',headers=user).json()
    hidden=[i for i in data['items'] if i['secret'] and not i['unlocked']]
    assert len(hidden)==15
    assert all(i['name']!='???' and i['rewards'] and i['description'] and i['target'] for i in hidden)
    assert all(i['admin_visible'] for i in hidden)
    assert next(i for i in hidden if i['code']=='secret_bridge')['target']==90


def test_manual_limited_cannot_be_earned_or_cross_granted(client,make_user):
    owner,user=make_user('limited_owner'),make_user('limited_recipient')
    role(client,'limited_owner','admin')
    initial={i['code']:i for i in client.get('/rewards',headers=user).json()['items']}
    for code in MANUAL_CODES:
        item=initial[code]
        assert item['name']=='limited' and item['description']=='' and item['reason']==''
        assert item['manual'] and not item['unlocked'] and not item['preview_allowed']
    # Twenty legacy achievements cannot automatically produce a gold crown or any other limited.
    async def old_history():
        from app.services.achievement_catalog import CATALOG
        async with SessionLocal() as db:
            uid=await db.scalar(select(User.id).where(User.username=='limited_recipient'))
            existing=set((await db.scalars(select(AchievementGrant.code).where(AchievementGrant.user_id==uid))).all())
            for a in [a for a in CATALOG if not a['secret']][:20]:
                if a['code'] not in existing:
                    db.add(AchievementGrant(user_id=uid,code=a['code']))
            await db.commit()
    client.portal.call(old_history)
    items=client.get('/rewards',headers=user).json()['items']
    assert not any(i['unlocked'] for i in items if i['code'] in MANUAL_CODES)
    for code in MANUAL_CODES:
        payload={'username':'limited_recipient','code':code,'reason':'Подтверждён полезный отчёт' if code=='helper_3' else ''}
        assert client.post('/rewards/admin/grant',headers=user,json=payload).status_code==403
        assert client.post('/rewards/admin/grant',headers=owner,json=payload).status_code==200
        owned={i['code']:i for i in client.get('/rewards',headers=user).json()['items']}
        assert owned[code]['unlocked'] and owned[code]['preview_allowed']
        assert owned[code]['description']=='' and owned[code]['reason']==''
        if code=='beta_founder':
            assert not owned['beta_profile']['unlocked']



def test_admin_can_grant_automatic_cosmetic_catalog_items(client,make_user):
    from app.services.rewards import BY_CODE as REWARDS

    owner, recipient = make_user('cosmetic_grant_owner'), make_user('cosmetic_grant_recipient')
    role(client, 'cosmetic_grant_owner', 'admin')
    codes = ('invite_10', 'active_7', 'helper_1', 'badge_moon', 'palette_mint')
    assert all(not REWARDS[code].get('manual') for code in codes)

    payload = {'username': 'cosmetic_grant_recipient', 'code': codes[0], 'reason': 'Подарок от администрации'}
    assert client.post('/rewards/admin/grant', headers=recipient, json=payload).status_code == 403
    for code in codes:
        payload['code'] = code
        assert client.post('/rewards/admin/grant', headers=owner, json=payload).status_code == 200

    items = {i['code']: i for i in client.get('/rewards', headers=recipient).json()['items']}
    assert all(items[code]['unlocked'] for code in codes)

def test_intro_rewards_are_simple_and_locked_preview_is_role_based(client,make_user):
    from app.services.achievement_catalog import BY_CODE
    assert BY_CODE['welcome']['rewards']==['starter_frame']
    from app.services.rewards import BY_CODE as REWARDS
    for code in ('avatar','bio','cover','day_1','post_first','post_image','repost','comment_first','follow_first','friend_first','followers_1','group_join'):
        assert all(REWARDS[r]['kind']=='badge' for r in BY_CODE[code]['rewards'])
    user=make_user('preview_rule')
    for value in ('user','moderator','admin'):
        role(client,'preview_rule',value)
        items=client.get('/rewards',headers=user).json()['items']
        assert next(i for i in items if i['code']=='starter_frame')['unlocked']
        for item in items:
            assert item['preview_allowed']==(item['unlocked'] or value=='admin')


def test_new_pink_perks_do_not_use_legacy_easy_achievement_grants(client,make_user):
    user=make_user('pink_no_free')
    async def seed():
        async with SessionLocal() as db:
            uid=await db.scalar(select(User.id).where(User.username=='pink_no_free'))
            for code in ('welcome','day_90','post_days','followers_50','secret_bridge'):
                db.add(AchievementGrant(user_id=uid,code=code))
            # A historical item stays owned even though it would be hard under the new rules.
            db.add(RewardGrant(user_id=uid,code='sakura_profile'))
            await db.commit()
    client.portal.call(seed)
    data=client.get('/rewards',headers=user).json()
    owned={i['code'] for i in data['items'] if i['unlocked']}
    assert 'sakura_profile' in owned
    assert not ((set(PINK_REQUIREMENTS)-{'sakura_profile'}) & owned)
    journal=client.get('/achievements',headers=user).json()
    day90=next(i for i in journal['items'] if i['code']=='day_90')
    assert day90['unlocked'] and day90['reward_pending'] and day90['current']<90
    assert 'sakura_profile' in day90['owned_rewards']
