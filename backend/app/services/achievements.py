"""Server-side awards with a small persisted snapshot, no message/content tracking."""
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import aliased
from app.models import (AchievementGrant, AchievementState, ActivityDay, Comment, CommunityMember,
                        Follow, Media, Notification, Post, RewardGrant, Sticker, StickerCollection, StickerPack, post_media)
from app.services.achievement_catalog import CATALOG, BY_CODE
from app.services.rewards import progress, BY_CODE as REWARD_CATALOG
from app.services.reward_extras import PINK_REQUIREMENTS

_dirty: set[int] = set()
CACHE_SECONDS = 60


def invalidate(user_id):
    if len(_dirty) > 200_000:
        _dirty.clear()
    _dirty.add(user_id)


def insert_for(db, table):
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    return (sqlite_insert if db.bind.dialect.name == "sqlite" else pg_insert)(table)


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


async def metrics(db, user):
    result = await progress(db, user)
    async def count(stmt):
        return int((await db.scalar(stmt)) or 0)
    original = (Post.author_id == user.id, Post.is_repost.is_(False), Post.repost_of_id.is_(None))
    result.update(account=1, avatar=int(bool(user.avatar_url)), bio=int(bool(user.bio.strip())), cover=int(bool(user.cover_url)))
    result['posts'] = await count(select(func.count()).select_from(Post).where(*original))
    result['night_posts']=await count(select(func.count()).select_from(Post).where(*original,Post.local_hour==4))
    result['dawn_posts']=await count(select(func.count()).select_from(Post).where(*original,Post.local_hour.in_((5,6))))
    result['tea_posts']=await count(select(func.count()).select_from(Post).where(*original,Post.local_hour.in_((15,16))))
    result['weekend_posts']=await count(select(func.count()).select_from(Post).where(*original,Post.local_weekday.in_((5,6))))
    result['post_days'] = await count(select(func.count(func.distinct(func.date(Post.created_at)))).where(*original))
    result['image_posts'] = await count(select(func.count(func.distinct(Post.id))).select_from(Post).join(post_media, post_media.c.post_id == Post.id).join(Media, Media.id == post_media.c.media_id).where(*original, Media.kind == 'image', Media.status == 'ready'))
    source = aliased(Post)
    result['reposts'] = await count(select(func.count()).select_from(Post).join(source, source.id == Post.repost_of_id).where(Post.author_id == user.id, source.author_id != user.id))
    result['comments'] = await count(select(func.count()).select_from(Comment).join(Post, Post.id == Comment.post_id).where(Comment.author_id == user.id, Post.author_id != user.id))
    result['comment_threads'] = await count(select(func.count(func.distinct(Comment.post_id))).select_from(Comment).join(Post, Post.id == Comment.post_id).where(Comment.author_id == user.id, Post.author_id != user.id))
    result['following'] = await count(select(func.count()).select_from(Follow).where(Follow.follower_id == user.id, Follow.followee_id != user.id))
    reverse = aliased(Follow)
    result['friends'] = await count(select(func.count()).select_from(Follow).join(reverse, (reverse.follower_id == Follow.followee_id) & (reverse.followee_id == Follow.follower_id)).where(Follow.follower_id == user.id, Follow.followee_id != user.id))
    result['groups_owned'] = await count(select(func.count()).select_from(CommunityMember).where(CommunityMember.user_id == user.id, CommunityMember.role == 'owner'))
    result['groups_joined'] = await count(select(func.count()).select_from(CommunityMember).where(CommunityMember.user_id == user.id, CommunityMember.role != 'owner'))
    result['sticker_packs'] = await count(select(func.count()).select_from(StickerPack).where(StickerPack.owner_id == user.id, select(Sticker.id).where(Sticker.pack_id == StickerPack.id).exists()))
    result['sticker_collection'] = await count(select(func.count()).select_from(StickerCollection).join(StickerPack, StickerPack.id == StickerCollection.pack_id).where(StickerCollection.user_id == user.id, StickerPack.owner_id != user.id))
    result['both_clients'] = int(bool(await db.scalar(select(ActivityDay.user_id).where(ActivityDay.user_id == user.id, ActivityDay.used_android.is_(True), ActivityDay.used_web.is_(True)).limit(1))))
    owned_groups=select(CommunityMember.community_id).where(CommunityMember.user_id==user.id,CommunityMember.role=='owner')
    sizes=select(CommunityMember.community_id,func.count().label('members')).where(CommunityMember.community_id.in_(owned_groups)).group_by(CommunityMember.community_id).subquery()
    result['group_size']=await count(select(func.max(sizes.c.members)))
    result['connected_days']=result['days'] if result['both_clients'] else 0
    result['creator']=int(result['post_days']>=30 and result['group_size']>=50 and result['sticker_packs']>=5)
    return result


async def evaluate(db, user, force=False):
    from app.services import test_mode
    if test_mode.active(user):return await metrics(db,user),test_mode.grants(CATALOG,user)
    now = datetime.now(timezone.utc)
    state = await db.get(AchievementState, user.id)
    rewards = {r.code for r in (await db.scalars(select(RewardGrant).where(RewardGrant.user_id == user.id))).all()}
    grants = {g.code:g for g in (await db.scalars(select(AchievementGrant).where(AchievementGrant.user_id == user.id))).all()}
    if not force and user.id not in _dirty and state and (now-utc(state.checked_at)).total_seconds() < CACHE_SECONDS:
        return state.metrics, grants
    values = await metrics(db, user)
    values['beta'] = int(bool({'beta_founder','beta_profile'} & rewards))
    values['helper'] = int('helper_3' in rewards)
    # Preserve achievements that correspond to cosmetics earned before the redesign.
    eligible = set(grants)
    for item in CATALOG:
        if item['metric'] == 'collected':
            continue
        if values.get(item['metric'], 0) >= item['target']:
            eligible.add(item['code'])
    values['collected'] = sum(1 for a in CATALOG if not a['secret'] and a['code'] in eligible)
    if values['collected'] >= 20:
        eligible.add('secret_collection')
    for code in eligible - set(grants):
        await db.execute(insert_for(db, AchievementGrant).values(user_id=user.id,code=code,earned_at=now,seen=False).on_conflict_do_nothing(index_elements=['user_id','code']))
    for code in eligible & set(BY_CODE):
        for reward in BY_CODE[code]['rewards']:
            definition=REWARD_CATALOG[reward]
            if definition.get('manual'):
                continue  # Exclusive items are issued only by the explicit admin endpoint.
            required=PINK_REQUIREMENTS.get(reward)
            if required and values.get(required[0],0)<required[1]:
                continue
            achievement=BY_CODE[code]
            if definition['kind'] in ('palette','profile','frame','name') and values.get(achievement['metric'],0)<achievement['target']:
                continue
            if reward not in rewards:
                await db.execute(insert_for(db, RewardGrant).values(user_id=user.id,code=reward,reason='',granted_by=None).on_conflict_do_nothing(index_elements=['user_id','code']))
                rewards.add(reward)
    # One inbox entry per earned achievement, including grants from older releases.
    notices=[]
    existing_notices=set((await db.scalars(select(Notification.achievement_code).where(Notification.user_id==user.id, Notification.achievement_code.is_not(None)))).all())
    for code in sorted((eligible & set(BY_CODE)) - existing_notices):
        result=await db.execute(insert_for(db, Notification).values(user_id=user.id, actor_id=user.id,
            type="achievement", achievement_code=code, created_at=grants[code].earned_at if code in grants else now).on_conflict_do_nothing(
            index_elements=['user_id','achievement_code']).returning(Notification.id))
        notice_id=result.scalar_one_or_none()
        if notice_id is not None:
            notices.append(notice_id)
    await db.execute(insert_for(db, AchievementState).values(user_id=user.id, metrics=values, checked_at=now).on_conflict_do_update(index_elements=['user_id'],set_=dict(metrics=values,checked_at=now)))
    await db.commit()
    if notices:
        from app.services.notifications import NOTIFICATION_LOAD, unread_count, serialize as serialize_notice
        from app.realtime import manager
        rows=(await db.scalars(select(Notification).where(Notification.id.in_(notices)).options(*NOTIFICATION_LOAD))).all()
        unread=await unread_count(db,user.id)
        for notice in rows:
            await manager.send_to_user(user.id, {"type":"notification", "notification":serialize_notice(notice).model_dump(mode="json"), "unread":unread})
    _dirty.discard(user.id)
    grants = {g.code:g for g in (await db.scalars(select(AchievementGrant).where(AchievementGrant.user_id == user.id))).all()}
    return values, grants


def serialize(item, grant=None, values=None):
    # Explicit allow-list: metrics/threshold names and hidden conditions stay server-side.
    result = {k:item[k] for k in ('code','name','category','description','rarity','rewards','secret')}
    result.update(unlocked=grant is not None, earned_at=grant.earned_at.isoformat() if grant and not getattr(grant,'test_only',False) else None,
                  current=item['target'] if grant else min((values or {}).get(item['metric'],0),item['target']), target=item['target'])
    return result


def personal_catalog(values, grants, reveal=False):
    result=[]
    for i,item in enumerate(CATALOG):
        grant=grants.get(item['code'])
        if item['secret'] and not grant and not reveal:
            result.append(dict(code=f'unknown_{i}',name='???',description='Условие неизвестно',category='special',secret=True,unlocked=False,rarity=None,rewards=[],current=None,target=None,earned_at=None))
        else:
            row=serialize(item, grant, values)
            if item["secret"] and not grant and reveal: row["admin_visible"]=True
            result.append(row)
    return result
