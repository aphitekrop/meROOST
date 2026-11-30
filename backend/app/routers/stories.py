"""Stories: personal/community publishing, reactions, discussion and private archives."""
from typing import Annotated
from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from app.deps import DB, CurrentUser
from app.models import CloseFriend, Community, CommunityMember, Follow, Media, Story, StoryComment, StoryLike, StoryView, User
from app.schemas import (CommunityBrief, MediaOut, StoryArchivePage, StoryCreate, StoryGroup, StoryOut, StoryViewer, UserPublic,
                         StoryCommentCreate, StoryCommentOut, StoryCommentPage)
from app.services import storage, spam
from app.services.achievements import insert_for
from app.services.communities import require_admin
from app.services.media import claim_media
from app.services.privacy import not_blocked_with, relations
from app.services.ratelimit import per_user
from app.services.stories import LIFETIME, aware, now, can_manage, get_visible

router = APIRouter(prefix="/stories", tags=["Истории"])


async def outs(db, stories, me, *, force_seen=False):
    ids=[s.id for s in stories]
    if not ids:
        return []
    likes=dict((await db.execute(select(StoryLike.story_id,func.count()).where(StoryLike.story_id.in_(ids)).group_by(StoryLike.story_id))).all())
    comments=dict((await db.execute(select(StoryComment.story_id,func.count()).where(StoryComment.story_id.in_(ids)).group_by(StoryComment.story_id))).all())
    views=dict((await db.execute(select(StoryView.story_id,func.count()).where(StoryView.story_id.in_(ids)).group_by(StoryView.story_id))).all())
    liked=set(await db.scalars(select(StoryLike.story_id).where(StoryLike.story_id.in_(ids),StoryLike.user_id==me.id)))
    seen=set(await db.scalars(select(StoryView.story_id).where(StoryView.story_id.in_(ids),StoryView.viewer_id==me.id)))
    managed=set(await db.scalars(select(CommunityMember.community_id).where(CommunityMember.user_id==me.id,CommunityMember.role.in_(("owner","admin")),CommunityMember.community_id.in_([s.community_id for s in stories if s.community_id]))))
    result=[]
    for s in stories:
        manage=s.community_id in managed if s.community_id else s.author_id==me.id
        result.append(StoryOut(id=s.id,community_id=s.community_id,can_manage=manage,can_interact=aware(s.expires_at)>now(),
            media=MediaOut.model_validate(s.media),caption=s.caption,audience=s.audience,created_at=aware(s.created_at),expires_at=aware(s.expires_at),
            seen=force_seen or manage or s.id in seen,views_count=views.get(s.id,0) if manage else None,
            likes_count=likes.get(s.id,0),liked_by_me=s.id in liked,comments_count=comments.get(s.id,0)))
    return result


@router.post("", response_model=StoryOut, status_code=201, dependencies=[per_user("story")])
async def create_story(data: StoryCreate, me: CurrentUser, db: DB):
    if data.community_id:
        community=await db.get(Community,data.community_id)
        if not community:
            raise HTTPException(404,"Сообщество не найдено")
        await require_admin(db,community,me.id)
    await claim_media(db,[data.media_id],me.id,allow_video=True)
    media=await db.get(Media,data.media_id)
    expires_at=now()+LIFETIME
    media.available_until=expires_at
    story=Story(author_id=me.id,community_id=data.community_id,media_id=data.media_id,caption=data.caption.strip(),
        audience="members" if data.community_id else data.audience,expires_at=expires_at)
    db.add(story)
    await db.commit()
    story=await db.scalar(select(Story).where(Story.id==story.id).options(selectinload(Story.media)))
    return (await outs(db,[story],me,force_seen=True))[0]


@router.get("/feed", response_model=list[StoryGroup])
async def stories_feed(me: CurrentUser, db: DB, community_id: int | None=None):
    if community_id:
        if not await db.get(CommunityMember,(community_id,me.id)):
            raise HTTPException(403,"Вступите в сообщество, чтобы смотреть его истории")
        clause=Story.community_id==community_id
    else:
        followees=select(Follow.followee_id).where(Follow.follower_id==me.id)
        close_of=select(CloseFriend.owner_id).where(CloseFriend.friend_id==me.id)
        communities=select(CommunityMember.community_id).where(CommunityMember.user_id==me.id,CommunityMember.show_in_feed.is_(True))
        clause=((Story.community_id.is_(None)) & ((Story.author_id==me.id)|Story.author_id.in_(followees)|Story.author_id.in_(close_of))) | Story.community_id.in_(communities)
    stories=list(await db.scalars(select(Story).where(Story.expires_at>now(),clause).options(
        selectinload(Story.media),selectinload(Story.author),selectinload(Story.community)).order_by(Story.created_at)))
    rels=await relations(db,me,{s.author_id for s in stories})
    roles=dict((await db.execute(select(CommunityMember.community_id,CommunityMember.role).where(CommunityMember.user_id==me.id,CommunityMember.community_id.in_([s.community_id for s in stories if s.community_id])))).all())
    visible=[]
    for story in stories:
        if story.community_id:
            allowed=roles.get(story.community_id) in ("owner","admin") or (story.community_id in roles and not rels[story.author_id].blocked)
        else:
            allowed=rels[story.author_id].allows(story.audience)
        if allowed:
            visible.append(story)
    rendered={s.id:o for s,o in zip(visible,await outs(db,visible,me))}
    groups={}
    for s in visible:
        key=('community',s.community_id) if s.community_id else ('user',s.author_id)
        groups.setdefault(key,[]).append(s)
    result=[]
    for key,items in groups.items():
        result.append(StoryGroup(author=None if items[0].community_id else UserPublic.model_validate(items[0].author),
            community=CommunityBrief.model_validate(items[0].community) if items[0].community_id else None,
            can_manage=rendered[items[0].id].can_manage,stories=[rendered[s.id] for s in items],all_seen=all(rendered[s.id].seen for s in items)))
    result.sort(key=lambda g:(not(g.author and g.author.id==me.id),g.all_seen,-max(o.created_at.timestamp() for o in g.stories)))
    return result


@router.get("/archive", response_model=StoryArchivePage)
async def stories_archive(me: CurrentUser, db: DB, start_from: int | None=None, count: Annotated[int,Query(ge=1,le=60)]=30, community_id: int | None=None):
    community=None
    if community_id:
        community=await db.get(Community,community_id)
        if not community:
            raise HTTPException(404,"Сообщество не найдено")
        await require_admin(db,community,me.id)
        clause=Story.community_id==community_id
    else:
        clause=(Story.community_id.is_(None)) & (Story.author_id==me.id)
    query=select(Story).where(clause,Story.expires_at<=now()).options(selectinload(Story.media)).order_by(Story.id.desc()).limit(count+1)
    if start_from is not None:
        query=query.where(Story.id<=start_from)
    items=list(await db.scalars(query));more=len(items)>count;items=items[:count]
    return StoryArchivePage(community=CommunityBrief.model_validate(community) if community else None,
        items=await outs(db,items,me,force_seen=True),next_from=items[-1].id-1 if more else None)


@router.get("/{story_id}",response_model=StoryOut)
async def get_story(story_id:int,me:CurrentUser,db:DB):
    await get_visible(db,me,story_id,archived_ok=True)
    story=await db.scalar(select(Story).where(Story.id==story_id).options(selectinload(Story.media)))
    return (await outs(db,[story],me))[0]


@router.post("/{story_id}/view",status_code=204)
async def view_story(story_id:int,me:CurrentUser,db:DB):
    story=await get_visible(db,me,story_id)
    if await can_manage(db,story,me):
        return
    db.add(StoryView(story_id=story_id,viewer_id=me.id))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()


@router.get("/{story_id}/viewers",response_model=list[StoryViewer])
async def story_viewers(story_id:int,me:CurrentUser,db:DB):
    story=await get_visible(db,me,story_id,archived_ok=True)
    if not await can_manage(db,story,me):
        raise HTTPException(403,"Это видит только автор или администрация сообщества")
    rows=(await db.execute(select(User,StoryView.created_at).join(StoryView,StoryView.viewer_id==User.id).where(StoryView.story_id==story_id).order_by(StoryView.created_at.desc()))).all()
    likers=set(await db.scalars(select(StoryLike.user_id).where(StoryLike.story_id==story_id)))
    return [StoryViewer(user=UserPublic.model_validate(u),viewed_at=aware(t),liked=u.id in likers) for u,t in rows]


@router.put("/{story_id}/like",response_model=StoryOut)
async def like_story(story_id:int,me:CurrentUser,db:DB):
    await get_visible(db,me,story_id)
    await db.execute(insert_for(db,StoryLike).values(story_id=story_id,user_id=me.id).on_conflict_do_nothing(index_elements=['story_id','user_id']))
    await db.commit()
    return await get_story(story_id,me,db)


@router.delete("/{story_id}/like",response_model=StoryOut)
async def unlike_story(story_id:int,me:CurrentUser,db:DB):
    await get_visible(db,me,story_id)
    await db.execute(delete(StoryLike).where(StoryLike.story_id==story_id,StoryLike.user_id==me.id))
    await db.commit()
    return await get_story(story_id,me,db)


def comment_out(item,me,manage=False):
    return StoryCommentOut(id=item.id,author=UserPublic.model_validate(item.author),text=item.text,created_at=aware(item.created_at),
        can_delete=manage or item.author_id==me.id or me.is_moderator)


@router.get("/{story_id}/comments",response_model=StoryCommentPage)
async def comments(story_id:int,me:CurrentUser,db:DB,before_id:int|None=None,count:Annotated[int,Query(ge=1,le=50)]=30):
    story=await get_visible(db,me,story_id,archived_ok=True)
    query=select(StoryComment).where(StoryComment.story_id==story_id,not_blocked_with(me.id,StoryComment.author_id))
    if before_id:
        query=query.where(StoryComment.id<before_id)
    items=list(await db.scalars(query.options(selectinload(StoryComment.author)).order_by(StoryComment.id.desc()).limit(count+1)))
    more=len(items)>count;items=items[:count];manage=await can_manage(db,story,me)
    return StoryCommentPage(items=[comment_out(c,me,manage) for c in items],next_before=items[-1].id if more else None)


@router.post("/{story_id}/comments",response_model=StoryCommentOut,status_code=201,dependencies=[per_user("comment")])
async def create_comment(story_id:int,data:StoryCommentCreate,me:CurrentUser,db:DB):
    story=await get_visible(db,me,story_id)
    text=data.text.strip()
    if not text:
        raise HTTPException(422,"Введите комментарий")
    await spam.check_content(db,me,'comment',text)
    item=StoryComment(story_id=story_id,author_id=me.id,text=text)
    db.add(item);await db.commit()
    item=await db.scalar(select(StoryComment).where(StoryComment.id==item.id).options(selectinload(StoryComment.author)))
    return comment_out(item,me,await can_manage(db,story,me))


@router.delete("/{story_id}/comments/{comment_id}",status_code=204)
async def delete_comment(story_id:int,comment_id:int,me:CurrentUser,db:DB):
    item=await db.get(StoryComment,comment_id)
    if not item or item.story_id!=story_id:
        raise HTTPException(404,"Комментарий не найден")
    if item.author_id!=me.id and not me.is_moderator:
        story=await get_visible(db,me,story_id,archived_ok=True)
        if not await can_manage(db,story,me):
            raise HTTPException(403,"Удалить комментарий может его автор или владелец истории")
    await db.delete(item);await db.commit()


@router.delete("/{story_id}",status_code=status.HTTP_204_NO_CONTENT)
async def delete_story(story_id:int,me:CurrentUser,db:DB):
    story=await db.scalar(select(Story).where(Story.id==story_id).options(selectinload(Story.media)))
    if story is None or not (await can_manage(db,story,me) or me.is_moderator):
        raise HTTPException(404,"История не найдена")
    media=story.media;paths=(media.path,media.poster_path)
    await db.delete(story);await db.delete(media);await db.commit()
    for path in paths:
        storage.delete_rel(path)
