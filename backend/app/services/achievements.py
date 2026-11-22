"""Server-side awards with a small persisted snapshot, no message/content tracking."""
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import aliased
from app.models import (AchievementGrant, AchievementState, ActivityDay, Comment, CommunityMember,
                        Follow, Media, Post, RewardGrant, Sticker, StickerCollection, StickerPack, post_media)
from app.services.achievement_catalog import CATALOG, BY_CODE
from app.services.rewards import progress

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
    result['creator'] = int(bool(result['posts'] and result['groups_owned'] and result['sticker_packs']))
    return result


async def evaluate(db, user, force=False):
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
        if values.get(item['metric'], 0) >= item['target'] or (item['rewards'] and set(item['rewards']) & rewards):
            eligible.add(item['code'])
    values['collected'] = sum(1 for a in CATALOG if not a['secret'] and a['code'] in eligible)
    if values['collected'] >= 20:
        eligible.add('secret_collection')
    for code in eligible - set(grants):
        await db.execute(insert_for(db, AchievementGrant).values(user_id=user.id,code=code,earned_at=now,seen=False).on_conflict_do_nothing(index_elements=['user_id','code']))
    for code in eligible & set(BY_CODE):
        for reward in BY_CODE[code]['rewards']:
            if reward not in rewards:
                await db.execute(insert_for(db, RewardGrant).values(user_id=user.id,code=reward,reason='',granted_by=None).on_conflict_do_nothing(index_elements=['user_id','code']))
                rewards.add(reward)
    await db.execute(insert_for(db, AchievementState).values(user_id=user.id, metrics=values, checked_at=now).on_conflict_do_update(index_elements=['user_id'],set_=dict(metrics=values,checked_at=now)))
    await db.commit()
    _dirty.discard(user.id)
    grants = {g.code:g for g in (await db.scalars(select(AchievementGrant).where(AchievementGrant.user_id == user.id))).all()}
    return values, grants


def serialize(item, grant=None, values=None):
    # Explicit allow-list: metrics/threshold names and hidden conditions stay server-side.
    result = {k:item[k] for k in ('code','name','category','description','rarity','rewards','secret')}
    result.update(unlocked=grant is not None, earned_at=grant.earned_at.isoformat() if grant else None,
                  current=item['target'] if grant else min((values or {}).get(item['metric'],0),item['target']), target=item['target'])
    return result


def personal_catalog(values, grants):
    result=[]
    for i,item in enumerate(CATALOG):
        grant=grants.get(item['code'])
        if item['secret'] and not grant:
            result.append(dict(code=f'unknown_{i}',name='???',description='Условие неизвестно',category='special',secret=True,unlocked=False,rarity=None,rewards=[],current=None,target=None,earned_at=None))
        else:
            result.append(serialize(item, grant, values))
    return result
