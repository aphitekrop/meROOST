import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.deps import DB, CurrentUser, OptionalUser
from app.models import Comment, CommentReaction, Community, Like, Media, Post, PostTag, PostDislike, PostView, RecFeedback, Sticker, User, post_media
from app.schemas import CommentCreate, CommentOut, CommentPage, CommentReactionIn, GifOut, PostPermissions, PostCreate, PostOut, PostPage, ViewsIn
from app.services import gifs, mentions, notifications
from app.services.communities import can_post, get_role, is_admin
from app.services.privacy import comment_permission, ensure_post_visible, is_blocked, not_blocked_with, visible_authors, post_audience_sql
from app.services.media import claim_media
from app.services.posts import get_post, serialize_posts, fetch_page
from app.services.hashtags import HASHTAG, extract_hashtags
from app.services import spam
from app.services.ratelimit import per_user

router = APIRouter(prefix="/posts", tags=["Посты"])


async def _get_post_or_404(db: DB, post_id: int) -> Post:
    post = await get_post(db, post_id)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пост не найден")
    return post


async def _change_counter(db: DB, post_id: int, column, delta: int) -> None:
    """Атомарно меняем счётчик прямо в SQL: UPDATE posts SET x = x + 1.

    Если читать значение в Python, прибавлять и сохранять, то при двух
    одновременных лайках один из них потеряется.
    """
    await db.execute(update(Post).where(Post.id == post_id).values({column: column + delta}))


async def _remove_dislike(db: DB, user_id: int, post_id: int) -> None:
    """Снимает дизлайк и связанный с ним минус в рекомендациях."""
    result = await db.execute(
        delete(PostDislike).where(PostDislike.user_id == user_id, PostDislike.post_id == post_id)
    )
    if result.rowcount:
        await _change_counter(db, post_id, Post.dislikes_count, -1)
        await db.execute(delete(RecFeedback).where(RecFeedback.user_id == user_id, RecFeedback.post_id == post_id))


# ---------- Посты ----------

@router.get("/search/suggestions", response_model=list[str])
async def search_suggestions(db: DB, me: CurrentUser):
    # Suggestions come from public posts, never from other people's search history.
    public_authors = select(User.id).where(User.profile_visibility == "everyone", User.posts_visibility == "everyone")
    public = Post.community_id.is_not(None) | Post.author_id.in_(public_authors)
    stmt = (select(PostTag.tag).join(Post, Post.id == PostTag.post_id)
        .where(public, Post.audience.is_(None), not_blocked_with(me.id, Post.author_id),
               Post.created_at >= datetime.now(timezone.utc) - timedelta(days=30))
        .group_by(PostTag.tag)
        .order_by(func.count().desc(), func.max(Post.created_at).desc(), PostTag.tag)
        .limit(12))
    return [f"#{tag}" for tag in (await db.scalars(stmt)).all()]


@router.get("/search", response_model=PostPage)
async def search_posts(
    db: DB, me: CurrentUser,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    start_from: Annotated[int | None, Query(ge=1)] = None,
    count: Annotated[int, Query(ge=1, le=50)] = 20,
):
    """Search visible posts; a single #tag means an exact, case-insensitive tag search."""
    query = q.strip()
    if not query:
        raise HTTPException(422, "Введите поисковый запрос")
    visibility = (Post.community_id.is_not(None)) | Post.author_id.in_(visible_authors(me.id))
    stmt = select(Post).where(visibility, not_blocked_with(me.id, Post.author_id), post_audience_sql(me.id))
    if query.startswith("#"):
        query = unicodedata.normalize("NFKC", query)
        tags = extract_hashtags(query)
        if not HASHTAG.fullmatch(query):
            raise HTTPException(422, "Хэштег: от 1 до 64 букв, цифр или подчёркиваний после #")
        stmt = stmt.where(Post.id.in_(select(PostTag.post_id).where(PostTag.tag == tags[0])))
    else:
        lower = func.roost_lower if db.bind.dialect.name == "sqlite" else func.lower
        stmt = stmt.where(lower(Post.title).contains(query.lower(), autoescape=True) | lower(Post.text).contains(query.lower(), autoescape=True))
    return await fetch_page(db, stmt, start_from, count, me)


@router.post(
    "", response_model=PostOut, status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("post")],
)
async def create_post(data: PostCreate, me: CurrentUser, db: DB):
    return await publish_post(data, me, db)


async def publish_post(data, me, db, *, scheduled_id=None):
    """Новая запись. Фото сначала загружают через POST /media, затем передают их id в media_ids.
    community_id — опубликовать на стене сообщества (в канале — только администраторам)."""
    await spam.check_content(db, me, "post", data.text)
    if scheduled_id is not None:
        from app.models import ScheduledPost, scheduled_media
        await db.execute(delete(scheduled_media).where(scheduled_media.c.schedule_id == scheduled_id))
        await db.execute(delete(ScheduledPost).where(ScheduledPost.id == scheduled_id))
    community = None
    if data.community_id is not None:
        community = await db.get(Community, data.community_id)
        if community is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Сообщество не найдено")
        if not can_post(community, await get_role(db, community.id, me.id)):
            detail = (
                "В канале публикуют только администраторы"
                if community.kind == "channel"
                else "Вступите в сообщество, чтобы писать на его стене"
            )
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail)

    if community is None and (data.as_community or data.comments_members_only or data.reposts_members_only):
        raise HTTPException(400, "Эти настройки доступны только для записи группы")
    if community and data.as_community and not is_admin(await get_role(db, community.id, me.id)):
        raise HTTPException(403, "Публиковать от имени группы могут только её администраторы")

    media_ids = await claim_media(
        db, data.media_ids, me.id, allow_video=True
    )
    has_video = bool(media_ids) and bool(
        await db.scalar(select(func.count()).select_from(Media).where(Media.id.in_(media_ids), Media.kind == "video"))
    )
    audience = data.audience
    if audience is not None and data.community_id is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ограничить видимость можно только для записи на своей стене")
    if has_video and audience is None and data.community_id is None:
        audience = "followers"  # личное видео — только для своих, без рекомендаций

    original = None
    repost_of_id = None
    if data.repost_of_id is not None:
        original = await _get_post_or_404(db, data.repost_of_id)
        await ensure_post_visible(db, me, original)
        if original.reposts_members_only and await get_role(db, original.community_id, me.id) is None:
            raise HTTPException(403, "Репостить эту запись могут только участники группы")
        # Репост репоста указывает на самый первый оригинал (как в ВК).
        if original.repost_of_id:
            original = await _get_post_or_404(db, original.repost_of_id)
            await ensure_post_visible(db, me, original)
        if original.reposts_members_only and await get_role(db, original.community_id, me.id) is None:
            raise HTTPException(403, "Репостить эту запись могут только участники группы")
        if original.audience is not None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "Эту запись нельзя репостить — автор показывает её не всем"
            )
        repost_of_id = original.id
        await _change_counter(db, repost_of_id, Post.reposts_count, +1)
    elif not data.text.strip() and not media_ids and data.poll is None:
        raise HTTPException(422, "Пост не может быть пустым")

    from app.services.profile_clock import publication_clock
    post = Post(
        **publication_clock(me),
        author_id=me.id,
        text=data.text.strip(),
        title=data.title.strip(),
        repost_of_id=repost_of_id,
        is_repost=repost_of_id is not None,
        community_id=data.community_id,
        as_community=bool(community and (community.kind == "channel" or data.as_community)),
        comments_members_only=data.comments_members_only,
        reposts_members_only=data.reposts_members_only,
        audience=audience,
    )
    db.add(post)
    await db.flush()  # получаем post.id, не завершая транзакцию
    if data.poll is not None:
        from app.models import PostPoll
        db.add(PostPoll(post_id=post.id,question=data.poll.question,options=data.poll.options,multiple=data.poll.multiple))
    db.add_all(PostTag(post_id=post.id, tag=tag) for tag in extract_hashtags(f"{post.title}\n{post.text}"))
    if media_ids:
        await db.execute(
            insert(post_media),
            [{"post_id": post.id, "media_id": m, "position": i} for i, m in enumerate(media_ids)],
        )
    n = None
    if original is not None:
        n = await notifications.notify(
            db, user_id=original.author_id, actor_id=me.id, type="repost", post_id=original.id
        )
    post = await get_post(db, post.id)
    tagged = await mentions.notify_mentions(db, me, f"{post.title}\n{post.text}", post=post)
    await db.commit()
    await notifications.deliver(db, n, *tagged)
    post = await get_post(db, post.id)
    return (await serialize_posts(db, [post], me))[0]


@router.post("/views", status_code=status.HTTP_204_NO_CONTENT)
async def record_views(data: ViewsIn, me: CurrentUser, db: DB):
    """Клиент сообщает, какие посты побывали на экране. Это сигнал для рекомендаций:
    уже увиденное показываем реже, а позже на этих данных можно обучать модель."""
    ids = set(data.post_ids)
    existing = await db.scalars(
        select(PostView.post_id).where(PostView.user_id == me.id, PostView.post_id.in_(ids))
    )
    new_ids = ids - set(existing.all())
    if not new_ids:
        return
    valid = await db.scalars(select(Post.id).where(Post.id.in_(new_ids)))
    rows = [{"user_id": me.id, "post_id": pid, "source": data.source} for pid in valid.all()]
    if not rows:
        return
    try:
        await db.execute(insert(PostView), rows)
        await db.commit()
    except IntegrityError:
        await db.rollback()  # параллельный запрос успел записать то же самое — не страшно


@router.post("/{post_id}/not-interested", status_code=status.HTTP_204_NO_CONTENT)
async def not_interested(post_id: int, me: CurrentUser, db: DB):
    """«Не интересно»: пост больше не появится в рекомендациях, а его автор
    и похожие записи получат минус в ранжировании."""
    await _get_post_or_404(db, post_id)
    if await db.get(RecFeedback, (me.id, post_id)) is None:
        db.add(RecFeedback(user_id=me.id, post_id=post_id))
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()


@router.get("/{post_id}", response_model=PostOut)
async def read_post(post_id: int, db: DB, viewer: OptionalUser):
    post = await _get_post_or_404(db, post_id)
    await ensure_post_visible(db, viewer, post)
    return (await serialize_posts(db, [post], viewer))[0]


@router.patch("/{post_id}/permissions", response_model=PostOut)
async def set_post_permissions(post_id: int, data: PostPermissions, me: CurrentUser, db: DB):
    post = await _get_post_or_404(db, post_id)
    if post.community_id is None:
        raise HTTPException(400, "Эти настройки доступны только для записи группы")
    if not (post.author_id == me.id or me.is_moderator or is_admin(await get_role(db, post.community_id, me.id))):
        raise HTTPException(403, "Нет прав изменять эту запись")
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(post, field, value)
    await db.commit()
    return (await serialize_posts(db, [post], me))[0]


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(post_id: int, me: CurrentUser, db: DB):
    post = await _get_post_or_404(db, post_id)
    allowed = post.author_id == me.id or me.is_moderator or (
        post.community_id is not None and is_admin(await get_role(db, post.community_id, me.id))
    )
    if not allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет прав на удаление этой записи")
    if post.repost_of_id is not None:
        await _change_counter(db, post.repost_of_id, Post.reposts_count, -1)
    await db.delete(post)
    await db.commit()


# ---------- Лайки ----------

async def _reaction_target(db: DB, viewer, post: Post) -> Post:
    await ensure_post_visible(db, viewer, post)
    if post.repost_of_id and post.community_id is None and not (post.text or post.title or post.media or post.poll):
        original = await _get_post_or_404(db, post.repost_of_id)
        await ensure_post_visible(db, viewer, original)
        return original
    return post


@router.post("/{post_id}/like", response_model=PostOut)
async def like_post(post_id: int, me: CurrentUser, db: DB):
    post = await _reaction_target(db, me, await _get_post_or_404(db, post_id))
    requested_id, post_id = post_id, post.id
    if await is_blocked(db, me.id, post.author_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Вы не можете оценивать записи этого автора")
    await _remove_dislike(db, me.id, post_id)  # лайк снимает дизлайк
    if await db.get(Like, (me.id, post_id)) is None:
        db.add(Like(user_id=me.id, post_id=post_id))
        await _change_counter(db, post_id, Post.likes_count, +1)
        n = await notifications.notify(
            db, user_id=post.author_id, actor_id=me.id, type="like", post_id=post_id
        )
        await db.commit()
        await notifications.deliver(db, n)
    post = await get_post(db, requested_id)
    return (await serialize_posts(db, [post], me))[0]


@router.delete("/{post_id}/like", response_model=PostOut)
async def unlike_post(post_id: int, me: CurrentUser, db: DB):
    post = await _reaction_target(db, me, await _get_post_or_404(db, post_id))
    requested_id, post_id = post_id, post.id
    result = await db.execute(
        delete(Like).where(Like.user_id == me.id, Like.post_id == post_id)
    )
    if result.rowcount:
        await _change_counter(db, post_id, Post.likes_count, -1)
        await notifications.withdraw(
            db, user_id=post.author_id, actor_id=me.id, type="like", post_id=post_id
        )
    await db.commit()
    post = await get_post(db, requested_id)
    return (await serialize_posts(db, [post], me))[0]


# ---------- Дизлайки ----------
# Количество видят только модераторы (PostOut.dislikes_count). Дизлайк работает как «Не интересно»:
# запись пропадает из рекомендаций, автор и похожие записи получают минус.

@router.post("/{post_id}/dislike", response_model=PostOut)
async def dislike_post(post_id: int, me: CurrentUser, db: DB):
    post = await _reaction_target(db, me, await _get_post_or_404(db, post_id))
    requested_id, post_id = post_id, post.id
    if post.author_id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Свою запись нельзя дизлайкнуть")
    if await is_blocked(db, me.id, post.author_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Вы не можете оценивать записи этого автора")
    if await db.get(PostDislike, (me.id, post_id)) is None:
        db.add(PostDislike(user_id=me.id, post_id=post_id))
        await _change_counter(db, post_id, Post.dislikes_count, +1)
        liked = await db.execute(delete(Like).where(Like.user_id == me.id, Like.post_id == post_id))
        if liked.rowcount:  # дизлайк снимает лайк
            await _change_counter(db, post_id, Post.likes_count, -1)
            await notifications.withdraw(db, user_id=post.author_id, actor_id=me.id, type="like", post_id=post_id)
        if await db.get(RecFeedback, (me.id, post_id)) is None:
            db.add(RecFeedback(user_id=me.id, post_id=post_id))
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
    post = await get_post(db, requested_id)
    return (await serialize_posts(db, [post], me))[0]


@router.delete("/{post_id}/dislike", response_model=PostOut)
async def undislike_post(post_id: int, me: CurrentUser, db: DB):
    post = await _reaction_target(db, me, await _get_post_or_404(db, post_id))
    requested_id, post_id = post_id, post.id
    await _remove_dislike(db, me.id, post_id)
    await db.commit()
    post = await get_post(db, requested_id)
    return (await serialize_posts(db, [post], me))[0]


# ---------- Комментарии ----------

async def _comments_out(
    db: DB, comments: list[Comment], viewer_id: int | None, *, sticker_images: bool = True
) -> list[CommentOut]:
    if not comments:
        return []
    reaction = CommentReaction
    rows = await db.execute(
        select(reaction.comment_id, reaction.value, func.count(), func.count().filter(reaction.user_id == viewer_id))
        .where(reaction.comment_id.in_([comment.id for comment in comments]))
        .group_by(reaction.comment_id, reaction.value)
    )
    items = {comment.id: CommentOut.model_validate(comment) for comment in comments}
    if not sticker_images:
        # Старый интерфейс умеет показывать изображение из поля gif, но не знает о sticker_id.
        for item in items.values():
            if item.sticker_id is not None and item.gif is None:
                item.gif = GifOut(url=f"/api/stickers/images/{item.sticker_id}", width=512, height=512)
                item.sticker_id = None
                item.sticker_pack_id = None
    mention_links = await mentions.allowed_mentions(db, ((c.id, c.author, c.text) for c in comments))
    for item_id, handles in mention_links.items():
        items[item_id].allowed_mentions = handles
    parent_ids = {comment.parent_id for comment in comments if comment.parent_id is not None}
    if parent_ids:
        parents = dict((await db.execute(
            select(Comment.id, User.username).join(User, User.id == Comment.author_id)
            .where(Comment.id.in_(parent_ids))
        )).all())
        for item in items.values():
            item.reply_to_username = parents.get(item.parent_id)
    for comment_id, value, count, mine in rows:
        item = items[comment_id]
        if value == 1:
            item.likes_count = count
        else:
            item.dislikes_count = count
        if mine:
            item.my_reaction = value
    return list(items.values())


@router.put("/{post_id}/comments/{comment_id}/reaction", response_model=CommentOut)
async def react_to_comment(
    post_id: int, comment_id: int, data: CommentReactionIn, me: CurrentUser, db: DB,
    sticker_images: bool = False,
):
    post = await _get_post_or_404(db, post_id)
    await ensure_post_visible(db, me, post)
    comment = await db.scalar(
        select(Comment).where(Comment.id == comment_id, Comment.post_id == post_id)
        .options(selectinload(Comment.author))
    )
    if comment is None:
        raise HTTPException(404, "Комментарий не найден")
    if await is_blocked(db, me.id, comment.author_id):
        raise HTTPException(403, "Вы не можете оценить этот комментарий")
    if data.value:
        dialect = db.get_bind().dialect.name
        if dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as upsert
        else:
            from sqlalchemy.dialects.postgresql import insert as upsert
        stmt = upsert(CommentReaction).values(comment_id=comment_id, user_id=me.id, value=data.value)
        await db.execute(stmt.on_conflict_do_update(
            index_elements=["comment_id", "user_id"], set_={"value": data.value}
        ))
    else:
        await db.execute(delete(CommentReaction).where(
            CommentReaction.comment_id == comment_id, CommentReaction.user_id == me.id
        ))
    await db.commit()
    return (await _comments_out(db, [comment], me.id, sticker_images=sticker_images))[0]


@router.get("/{post_id}/comments", response_model=CommentPage)
async def list_comments(
    post_id: int,
    db: DB,
    viewer: OptionalUser,
    start_from: int | None = None,
    count: Annotated[int, Query(ge=1, le=100)] = 50,
    sticker_images: bool = False,
):
    """Комментарии от старых к новым, курсор — id последнего полученного."""
    post = await _get_post_or_404(db, post_id)
    await ensure_post_visible(db, viewer, post)
    stmt = select(Comment).where(Comment.post_id == post_id)
    if start_from is not None:
        stmt = stmt.where(Comment.id > start_from)
    stmt = stmt.options(selectinload(Comment.author)).order_by(Comment.id).limit(count + 1)
    comments = list((await db.scalars(stmt)).all())
    next_from = comments[count - 1].id if len(comments) > count else None
    return CommentPage(
        items=await _comments_out(
            db, comments[:count], viewer.id if viewer else None, sticker_images=sticker_images
        ),
        next_from=next_from,
    )


@router.post(
    "/{post_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("comment")],
)
async def add_comment(post_id: int, data: CommentCreate, me: CurrentUser, db: DB):
    post = await _get_post_or_404(db, post_id)
    await ensure_post_visible(db, me, post)
    reason = await comment_permission(db, me, post)
    if reason:
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    text = data.text.strip()
    if not text and data.gif is None and data.sticker_id is None:
        raise HTTPException(422, "Комментарий не может быть пустым")
    if data.sticker_id is not None and (text or data.gif is not None):
        raise HTTPException(422, "Стикер отправляется отдельным комментарием")
    await spam.check_content(db, me, "comment", text)
    parent = None
    if data.parent_id is not None:
        parent = await db.get(Comment, data.parent_id)
        if parent is None or parent.post_id != post_id:
            raise HTTPException(404, "Комментарий не найден")
        if await is_blocked(db, me.id, parent.author_id):
            raise HTTPException(403, "Вы не можете ответить на этот комментарий")
    comment = Comment(post_id=post_id, author_id=me.id, text=text, parent_id=data.parent_id)
    if data.sticker_id is not None:
        sticker = await db.get(Sticker, data.sticker_id)
        if sticker is None:
            raise HTTPException(404, "Стикер удалён")
        comment.sticker_id = sticker.id
        comment.sticker_pack_id = sticker.pack_id
    if data.gif is not None:
        comment.gif_url, comment.gif_width, comment.gif_height = gifs.validate(
            data.gif.url, data.gif.width, data.gif.height
        )
    db.add(comment)
    await _change_counter(db, post_id, Post.comments_count, +1)
    await db.flush()
    n = await notifications.notify(
        db,
        user_id=parent.author_id if parent is not None else post.author_id,
        actor_id=me.id,
        type="reply" if parent is not None else "comment",
        post_id=post_id,
        comment_id=comment.id,
    )
    tagged = await mentions.notify_mentions(
        db, me, text, post=post, comment_id=comment.id, excluded=n.user_id if n else None
    )
    await db.commit()
    await notifications.deliver(db, n, *tagged)
    loaded = await db.scalar(
        select(Comment).where(Comment.id == comment.id).options(selectinload(Comment.author))
    )
    return (await _comments_out(db, [loaded], me.id))[0]


@router.delete("/{post_id}/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(post_id: int, comment_id: int, me: CurrentUser, db: DB):
    post = await _get_post_or_404(db, post_id)
    comment = await db.get(Comment, comment_id)
    if comment is None or comment.post_id != post_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Комментарий не найден")
    # Удалить может автор комментария, автор поста или администратор сообщества.
    allowed = me.id in (comment.author_id, post.author_id) or me.is_moderator or (
        post.community_id is not None and is_admin(await get_role(db, post.community_id, me.id))
    )
    if not allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет прав на удаление")
    await db.delete(comment)
    await _change_counter(db, post_id, Post.comments_count, -1)
    await db.commit()
