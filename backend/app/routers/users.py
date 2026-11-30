from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import delete, func, select
from pydantic import BaseModel, Field

from app.deps import DB, CurrentUser, MessengerUser, OptionalUser
from app.models import Block, Follow, Post, ProfileField, ProfilePin, User, UserNote, utcnow
from app.schemas import (
    AboutItem,
    ConnectionCounts,
    ConnectionItem,
    ConnectionPage,
    PostPage,
    Profile,
    UserMe,
    UserPublic,
    UserUpdate,
)
from app.services import notifications
from app.services.messenger import peer_out
from app.services.posts import POST_LOAD, fetch_page, serialize_posts
from app.services.privacy import (
    block_status,
    can_view_posts,
    is_blocked,
    message_permission,
    not_blocked_with,
    post_audience_sql,
    posts_allowed,
    presence_of,
    relation,
)
from app.services.profile_fields import BY_KEY, ORDER
from app.services.ratelimit import per_user

router = APIRouter(prefix="/users", tags=["Пользователи"])


async def _get_user_or_404(db: DB, username: str) -> User:
    user = await db.scalar(select(User).where(User.username == username.lower()))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    return user


@router.get("/me", response_model=UserMe)
async def get_me(me: MessengerUser):
    from app.services.test_mode import active
    if active(me):
        result=UserMe.model_validate(me);result.cosmetics=active(me).state.get("social",{});return result
    return me


@router.patch("/me", response_model=UserMe)
async def update_me(data: UserUpdate, me: CurrentUser, db: DB):
    if "avatar_url" in data.model_fields_set:
        raise HTTPException(422, "Измените аватар через загрузку изображения, а не прямой адрес файла")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(me, field, value)
    await db.commit()
    await db.refresh(me)
    return me


# ---------- Мои друзья, подписчики и подписки (видны только мне) ----------

CONNECTION_TABS = ("friends", "followers", "following")


@router.get("/me/connections/counts", response_model=ConnectionCounts)
async def my_connection_counts(me: CurrentUser, db: DB):
    followers = select(Follow.follower_id).where(Follow.followee_id == me.id)
    return ConnectionCounts(
        friends=await db.scalar(
            select(func.count()).select_from(Follow).where(Follow.follower_id == me.id, Follow.followee_id.in_(followers))
        ) or 0,
        followers=await db.scalar(select(func.count()).select_from(Follow).where(Follow.followee_id == me.id)) or 0,
        following=await db.scalar(select(func.count()).select_from(Follow).where(Follow.follower_id == me.id)) or 0,
    )


@router.get("/me/connections", response_model=ConnectionPage)
async def my_connections(
    me: CurrentUser,
    db: DB,
    tab: str = "friends",
    q: str = "",
    offset: Annotated[int, Query(ge=0)] = 0,
    count: Annotated[int, Query(ge=1, le=100)] = 50,
):
    """friends — взаимные подписки, followers — подписаны на меня, following — я подписан.
    Новые связи — сверху."""
    if tab not in CONNECTION_TABS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неизвестная вкладка")
    i_follow = select(Follow.followee_id).where(Follow.follower_id == me.id)
    follow_me = select(Follow.follower_id).where(Follow.followee_id == me.id)
    if tab == "followers":
        stmt = select(User, Follow.created_at).join(Follow, Follow.follower_id == User.id).where(Follow.followee_id == me.id)
    else:
        stmt = select(User, Follow.created_at).join(Follow, Follow.followee_id == User.id).where(Follow.follower_id == me.id)
        if tab == "friends":
            stmt = stmt.where(User.id.in_(follow_me))
    q = q.strip().lstrip("@").lower()
    if q:
        like = f"%{q}%"
        stmt = stmt.where(func.lower(User.username).like(like) | func.lower(User.display_name).like(like))
    rows = (await db.execute(stmt.order_by(Follow.created_at.desc()).offset(offset).limit(count + 1))).all()
    more = len(rows) > count
    rows = rows[:count]
    ids = [u.id for u, _ in rows]
    mine = set((await db.scalars(i_follow.where(Follow.followee_id.in_(ids)))).all()) if ids else set()
    theirs = set((await db.scalars(follow_me.where(Follow.follower_id.in_(ids)))).all()) if ids else set()
    return ConnectionPage(
        items=[
            ConnectionItem(user=peer_out(u), since=since, i_follow=u.id in mine, follows_me=u.id in theirs)
            for u, since in rows
        ],
        next_offset=offset + count if more else None,
    )


@router.get("/me/mention-friends", response_model=list[UserPublic])
async def mention_friends(me: MessengerUser, db: DB, q: Annotated[str, Query(max_length=32)] = ""):
    following = select(Follow.followee_id).where(Follow.follower_id == me.id)
    followers = select(Follow.follower_id).where(Follow.followee_id == me.id)
    stmt = select(User).where(
        User.id.in_(following), User.id.in_(followers),
        User.mentions_from != "nobody", not_blocked_with(me.id, User.id),
    )
    if q:
        stmt = stmt.where(User.username.startswith(q.lower(), autoescape=True))
    return list(await db.scalars(stmt.order_by(User.username).limit(8)))


@router.delete("/me/followers/{username}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_follower(username: str, me: CurrentUser, db: DB):
    """Убрать человека из своих подписчиков (он не узнает об этом сам)."""
    target = await _get_user_or_404(db, username)
    await db.execute(delete(Follow).where(Follow.follower_id == target.id, Follow.followee_id == me.id))
    await notifications.withdraw(db, user_id=me.id, actor_id=target.id, type="follow")
    await db.commit()


# ---------- Личные заметки о людях: видит и меняет только автор ----------

MAX_NOTES = 2000


class NoteIn(BaseModel):
    alias: str = Field("", max_length=64)
    note: str = Field("", max_length=500)


class NoteOut(BaseModel):
    user_id: int
    alias: str
    note: str


class NoteBrief(BaseModel):
    user_id: int
    alias: str
    has_note: bool


async def _my_note(db, owner_id: int, target_id: int):
    # Всегда фильтруем по владельцу: чужие заметки отсюда получить нельзя
    return await db.scalar(select(UserNote).where(UserNote.owner_id == owner_id, UserNote.target_id == target_id))


@router.get("/me/notes", response_model=list[NoteBrief])
async def my_notes(me: CurrentUser, db: DB):
    """Краткий список моих пометок (имена и «есть ли заметка»): чтобы показывать людей так, как я их записал."""
    rows = (await db.scalars(select(UserNote).where(UserNote.owner_id == me.id))).all()
    return [NoteBrief(user_id=r.target_id, alias=r.alias or "", has_note=bool(r.note)) for r in rows]


@router.get("/{username}/note", response_model=NoteOut)
async def get_note(username: str, me: CurrentUser, db: DB):
    target = await _get_user_or_404(db, username)
    row = await _my_note(db, me.id, target.id)
    return NoteOut(user_id=target.id, alias=(row.alias if row else "") or "", note=(row.note if row else "") or "")


@router.put("/{username}/note", response_model=NoteOut)
async def put_note(username: str, data: NoteIn, me: CurrentUser, db: DB):
    """Сохранить личное название и заметку. Если оба поля пустые, пометка стирается."""
    target = await _get_user_or_404(db, username)
    if target.id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Заметка о себе не нужна")
    alias, note = data.alias.strip(), data.note.strip()
    row = await _my_note(db, me.id, target.id)
    if not alias and not note:
        if row is not None:
            await db.delete(row)
            await db.commit()
        return NoteOut(user_id=target.id, alias="", note="")
    if row is None:
        count = await db.scalar(select(func.count()).select_from(UserNote).where(UserNote.owner_id == me.id)) or 0
        if count >= MAX_NOTES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Можно сделать не больше {MAX_NOTES} заметок")
        row = UserNote(owner_id=me.id, target_id=target.id)
        db.add(row)
    row.alias, row.note, row.updated_at = alias, note, utcnow()
    await db.commit()
    return NoteOut(user_id=target.id, alias=alias, note=note)


@router.delete("/{username}/note", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(username: str, me: CurrentUser, db: DB):
    target = await _get_user_or_404(db, username)
    await db.execute(delete(UserNote).where(UserNote.owner_id == me.id, UserNote.target_id == target.id))
    await db.commit()


@router.get("/search", response_model=list[UserPublic])
async def search_users(
    db: DB, viewer: OptionalUser, q: Annotated[str, Query(min_length=2, max_length=64)]
):
    """Поиск людей. Скрывшие себя из поиска находятся только по точному @username."""
    query = q.strip().lower().lstrip("@")
    pattern = f"%{query}%"
    stmt = select(User).where(
        (User.username.like(pattern)) | (func.lower(User.display_name).like(pattern)),
        User.searchable.is_(True) | (User.username == query),
    )
    if viewer is not None:
        stmt = stmt.where(not_blocked_with(viewer.id, User.id))
    rows = await db.scalars(stmt.order_by(User.id).limit(20))
    return rows.all()


@router.get("/{username}", response_model=Profile)
async def get_profile(username: str, db: DB, viewer: OptionalUser):
    """Профиль. Если владелец закрыл его от смотрящего (настройка «Кто видит мой
    профиль»), отдаём только имя, аватар и кнопки — без «О себе» и счётчиков."""
    user = await _get_user_or_404(db, username)
    rel = await relation(db, viewer, user)
    closed = not rel.allows(user.profile_visibility)

    followers = following = posts = None
    if not closed:
        count = select(func.count())
        followers = await db.scalar(count.select_from(Follow).where(Follow.followee_id == user.id))
        following = await db.scalar(count.select_from(Follow).where(Follow.follower_id == user.id))
        posts = await db.scalar(
            count.select_from(Post).where(
                Post.author_id == user.id, Post.community_id.is_(None),
                Post.is_repost.is_(False), Post.repost_of_id.is_(None),
            )
        )
    i_blocked = blocked_me = False
    can_message = viewer is not None and viewer.id != user.id
    if viewer is not None and viewer.id != user.id:
        i_blocked, blocked_me = await block_status(db, viewer.id, user.id)
        can_message = await message_permission(db, viewer, user) is None
    online, last_seen = presence_of(user)
    if blocked_me:
        online, last_seen = False, None
    public = UserPublic.model_validate(user).model_dump()
    from app.services.test_mode import active
    if viewer and viewer.id==user.id and active(viewer):public["cosmetics"]=active(viewer).state.get("social",{})
    if closed:
        public["bio"] = ""
        public["cover_url"] = None  # шапка закрытого профиля тоже скрыта
    return Profile(
        **public,
        closed=closed,
        followers_count=followers,
        following_count=following,
        posts_count=posts,
        is_following=rel.follower,
        online=online,
        last_seen_at=last_seen,
        posts_visible=posts_allowed(rel, user),
        can_message=can_message,
        i_blocked=i_blocked,
        blocked_me=blocked_me,
    )


@router.get("/{username}/about", response_model=list[AboutItem])
async def get_about(username: str, db: DB, viewer: OptionalUser):
    """Анкета: только те пункты, которые владелец открыл смотрящему."""
    user = await _get_user_or_404(db, username)
    rel = await relation(db, viewer, user)
    if not rel.allows(user.profile_visibility):
        return []
    rows = (await db.scalars(select(ProfileField).where(ProfileField.user_id == user.id))).all()
    visible = sorted(
        (r for r in rows if r.key in BY_KEY and rel.allows(r.visibility)), key=lambda r: ORDER[r.key]
    )
    return [AboutItem(key=r.key, label=BY_KEY[r.key].label, value=r.value) for r in visible]


@router.put("/me/pinned-post/{post_id}", status_code=204)
async def pin_profile_post(post_id: int, me: CurrentUser, db: DB):
    post = await db.get(Post, post_id)
    if post is None or post.author_id != me.id or post.community_id is not None:
        raise HTTPException(404, "Можно закрепить только свою запись в профиле")
    if db.get_bind().dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    stmt = insert(ProfilePin).values(user_id=me.id, post_id=post_id)
    await db.execute(stmt.on_conflict_do_update(index_elements=["user_id"], set_={"post_id": post_id}))
    await db.commit()


@router.delete("/me/pinned-post/{post_id}", status_code=204)
async def unpin_profile_post(post_id: int, me: CurrentUser, db: DB):
    await db.execute(delete(ProfilePin).where(ProfilePin.user_id == me.id, ProfilePin.post_id == post_id))
    await db.commit()


@router.get("/{username}/posts", response_model=PostPage)
async def get_user_posts(
    username: str,
    db: DB,
    viewer: OptionalUser,
    start_from: int | None = None,
    count: Annotated[int, Query(ge=1, le=50)] = 20,
    section: Literal["posts", "reposts"] | None = None,
):
    """Записи профиля с учётом приватности и выбранного раздела."""
    user = await _get_user_or_404(db, username)
    if not await can_view_posts(db, viewer, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Пользователь ограничил доступ к записям")
    # can_view_posts уже проверил блокировки и уровни доступа
    # Посты, написанные в сообществах, живут на стене сообщества, а не на личной
    stmt = select(Post).where(
        Post.author_id == user.id,
        Post.community_id.is_(None),
        post_audience_sql(viewer.id if viewer else None),  # записи «только друзьям» и т. п.
    )
    if section == "posts":
        stmt = stmt.where(Post.is_repost.is_(False), Post.repost_of_id.is_(None))
    elif section == "reposts":
        stmt = stmt.where(Post.is_repost.is_(True) | Post.repost_of_id.is_not(None))
    pin_id = await db.scalar(select(ProfilePin.post_id).where(ProfilePin.user_id == user.id))
    pinned = None
    if pin_id is not None and start_from is None:
        pinned = await db.scalar(stmt.where(Post.id == pin_id).options(*POST_LOAD))
    page = await fetch_page(db, stmt.where(Post.id != pin_id) if pin_id is not None else stmt, start_from, count, viewer)
    if pinned is not None:
        (item,) = await serialize_posts(db, [pinned], viewer)
        item.pinned_in_profile = True
        page.items.insert(0, item)
    return page


@router.post(
    "/{username}/follow", status_code=status.HTTP_204_NO_CONTENT, dependencies=[per_user("follow")]
)
async def follow(username: str, me: CurrentUser, db: DB):
    target = await _get_user_or_404(db, username)
    if target.id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя подписаться на себя")
    if await is_blocked(db, me.id, target.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нельзя подписаться на этого пользователя")
    if await db.get(Follow, (me.id, target.id)) is None:
        db.add(Follow(follower_id=me.id, followee_id=target.id))
        n = await notifications.notify(db, user_id=target.id, actor_id=me.id, type="follow")
        await db.commit()
        await notifications.deliver(db, n)


@router.delete("/{username}/follow", status_code=status.HTTP_204_NO_CONTENT)
async def unfollow(username: str, me: CurrentUser, db: DB):
    target = await _get_user_or_404(db, username)
    await db.execute(
        delete(Follow).where(Follow.follower_id == me.id, Follow.followee_id == target.id)
    )
    await notifications.withdraw(db, user_id=target.id, actor_id=me.id, type="follow")
    await db.commit()


# ---------- Чёрный список ----------


@router.post("/{username}/block", status_code=status.HTTP_204_NO_CONTENT)
async def block_user(username: str, me: CurrentUser, db: DB):
    """Заблокировать: взаимные подписки удаляются, писать и комментировать он не сможет."""
    target = await _get_user_or_404(db, username)
    if target.id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя заблокировать себя")
    if await db.get(Block, (me.id, target.id)) is None:
        db.add(Block(blocker_id=me.id, blocked_id=target.id))
        await db.execute(
            delete(Follow).where(
                ((Follow.follower_id == me.id) & (Follow.followee_id == target.id))
                | ((Follow.follower_id == target.id) & (Follow.followee_id == me.id))
            )
        )
        await db.commit()


@router.delete("/{username}/block", status_code=status.HTTP_204_NO_CONTENT)
async def unblock_user(username: str, me: CurrentUser, db: DB):
    target = await _get_user_or_404(db, username)
    await db.execute(delete(Block).where(Block.blocker_id == me.id, Block.blocked_id == target.id))
    await db.commit()
