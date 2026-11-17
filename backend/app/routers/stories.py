"""Истории: опубликовать, лента кружков, просмотр, кто посмотрел, удалить."""
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.deps import DB, CurrentUser
from app.models import CloseFriend, Follow, Media, Story, StoryView, User
from app.schemas import MediaOut, StoryArchivePage, StoryCreate, StoryGroup, StoryOut, StoryViewer, UserPublic
from app.services import storage
from app.services.media import claim_media
from app.services.privacy import not_blocked_with, relations
from app.services.ratelimit import per_user
from app.services.stories import LIFETIME, aware, now

router = APIRouter(prefix="/stories", tags=["Истории"])


def _out(story: Story, seen: bool, views: int | None = None) -> StoryOut:
    return StoryOut(
        id=story.id,
        media=MediaOut.model_validate(story.media),
        caption=story.caption,
        audience=story.audience,
        created_at=story.created_at,
        expires_at=story.expires_at,
        seen=seen,
        views_count=views,
    )


@router.post("", response_model=StoryOut, status_code=status.HTTP_201_CREATED, dependencies=[per_user("story")])
async def create_story(data: StoryCreate, me: CurrentUser, db: DB):
    """Новая история из загруженного фото (POST /media) или видео (POST /media/video)."""
    await claim_media(db, [data.media_id], me.id, allow_video=True)
    expires_at = now() + LIFETIME
    media = await db.get(Media, data.media_id)
    media.available_until = expires_at  # потом — в архив автора
    story = Story(
        author_id=me.id,
        media_id=data.media_id,
        caption=data.caption.strip(),
        audience=data.audience,
        expires_at=expires_at,
    )
    db.add(story)
    await db.commit()
    story = await db.scalar(select(Story).where(Story.id == story.id).options(selectinload(Story.media)))
    return _out(story, seen=True, views=0)


@router.get("/feed", response_model=list[StoryGroup])
async def stories_feed(me: CurrentUser, db: DB):
    """Кружки историй: сначала мои, потом непросмотренные, потом просмотренные.
    Показываем истории тех, на кого я подписан или кто добавил меня в «Близкие»
    (и только если автор открыл историю мне)."""
    followees = select(Follow.followee_id).where(Follow.follower_id == me.id)
    close_of = select(CloseFriend.owner_id).where(CloseFriend.friend_id == me.id)
    stories = (
        await db.scalars(
            select(Story)
            .where(
                Story.expires_at > now(),
                (Story.author_id == me.id) | Story.author_id.in_(followees) | Story.author_id.in_(close_of),
                not_blocked_with(me.id, Story.author_id),
            )
            .options(selectinload(Story.media), selectinload(Story.author))
            .order_by(Story.created_at)
        )
    ).all()
    if not stories:
        return []
    rels = await relations(db, me, {s.author_id for s in stories})
    visible = [s for s in stories if rels[s.author_id].allows(s.audience)]
    ids = [s.id for s in visible]
    seen = set(
        (await db.scalars(select(StoryView.story_id).where(StoryView.viewer_id == me.id, StoryView.story_id.in_(ids)))).all()
    ) if ids else set()
    my_views = {}
    mine = [s.id for s in visible if s.author_id == me.id]
    if mine:
        rows = await db.execute(
            select(StoryView.story_id, func.count()).where(StoryView.story_id.in_(mine)).group_by(StoryView.story_id)
        )
        my_views = dict(rows.all())

    groups: dict[int, list[Story]] = {}
    for s in visible:
        groups.setdefault(s.author_id, []).append(s)
    result = []
    for author_id, items in groups.items():
        own = author_id == me.id
        outs = [_out(s, seen=own or s.id in seen, views=my_views.get(s.id, 0) if own else None) for s in items]
        result.append(
            StoryGroup(
                author=UserPublic.model_validate(items[0].author),
                stories=outs,
                all_seen=all(o.seen for o in outs),
            )
        )
    # Мои — первыми; затем непросмотренные (свежие раньше); затем просмотренные
    result.sort(key=lambda g: (g.author.id != me.id, g.all_seen, -max(o.created_at.timestamp() for o in g.stories)))
    return result


@router.get("/archive", response_model=StoryArchivePage)
async def stories_archive(me: CurrentUser, db: DB, start_from: int | None = None, count: int = 30):
    """Мои прошедшие истории — видны только мне. Открыть историю — POST /media/{id}/restore."""
    count = max(1, min(count, 60))
    query = (
        select(Story)
        .where(Story.author_id == me.id, Story.expires_at <= now())
        .options(selectinload(Story.media))
        .order_by(Story.id.desc())
        .limit(count + 1)
    )
    if start_from is not None:
        query = query.where(Story.id <= start_from)
    stories = (await db.scalars(query)).all()
    more = len(stories) > count
    stories = stories[:count]
    views = {}
    if stories:
        rows = await db.execute(
            select(StoryView.story_id, func.count())
            .where(StoryView.story_id.in_([s.id for s in stories]))
            .group_by(StoryView.story_id)
        )
        views = dict(rows.all())
    return StoryArchivePage(
        items=[_out(s, seen=True, views=views.get(s.id, 0)) for s in stories],
        next_from=stories[-1].id - 1 if more else None,
    )


async def _get_visible(db: DB, me, story_id: int, *, archived_ok: bool = False) -> Story:
    story = await db.scalar(select(Story).where(Story.id == story_id).options(selectinload(Story.author)))
    if story is not None and archived_ok and story.author_id == me.id:
        return story  # своя история — и из архива
    if story is None or aware(story.expires_at) <= now():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "История не найдена или уже исчезла")
    if story.author_id != me.id:
        rel = (await relations(db, me, [story.author_id]))[story.author_id]
        if not rel.allows(story.audience):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "История не найдена или уже исчезла")
    return story


@router.post("/{story_id}/view", status_code=status.HTTP_204_NO_CONTENT)
async def view_story(story_id: int, me: CurrentUser, db: DB):
    story = await _get_visible(db, me, story_id)
    if story.author_id == me.id:
        return
    db.add(StoryView(story_id=story_id, viewer_id=me.id))
    try:
        await db.commit()
    except IntegrityError:  # уже смотрел
        await db.rollback()


@router.get("/{story_id}/viewers", response_model=list[StoryViewer])
async def story_viewers(story_id: int, me: CurrentUser, db: DB):
    """Кто посмотрел — видит только автор (и для историй из архива)."""
    story = await _get_visible(db, me, story_id, archived_ok=True)
    if story.author_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Это видит только автор истории")
    rows = await db.execute(
        select(User, StoryView.created_at)
        .join(StoryView, StoryView.viewer_id == User.id)
        .where(StoryView.story_id == story_id)
        .order_by(StoryView.created_at.desc())
    )
    return [StoryViewer(user=UserPublic.model_validate(u), viewed_at=t) for u, t in rows.all()]


@router.delete("/{story_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_story(story_id: int, me: CurrentUser, db: DB):
    story = await db.scalar(select(Story).where(Story.id == story_id).options(selectinload(Story.media)))
    if story is None or (story.author_id != me.id and not me.is_moderator):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "История не найдена")
    media = story.media
    paths = (media.path, media.poster_path)
    await db.delete(story)
    await db.delete(media)
    await db.commit()
    for rel in paths:
        storage.delete_rel(rel)
