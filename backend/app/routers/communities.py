from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, UploadFile, status
from sqlalchemy import case, delete, func, select, update
from starlette.concurrency import run_in_threadpool

from app.deps import DB, CurrentUser, OptionalUser
from app.models import Community, CommunityMember, Post, User
from app.routers.media import save_avatar, read_upload, process_image
from app.services import images
from app.schemas import (
    CommunityCreate,
    CommunityMemberSettings,
    CommunityMemberOut,
    CommunityOut,
    CommunityOwnerTransfer,
    CommunityUpdate,
    PostPage,
    RoleUpdate,
    UserPublic,
)
from app.services import storage
from app.services.communities import (
    communities_out,
    get_community_or_404,
    get_role,
    require_admin,
)
from app.services.posts import fetch_page
from app.services.ratelimit import per_user

router = APIRouter(prefix="/communities", tags=["Сообщества"])

ROLE_ORDER = {"owner": 0, "admin": 1, "member": 2}


async def _one(db: DB, community: Community, viewer_id: int | None) -> CommunityOut:
    return (await communities_out(db, [community], viewer_id))[0]


async def _lock_members(db: DB, community_id: int) -> None:
    # Serialize membership/role changes, including repeated joins from two tabs.
    await db.execute(update(Community).where(Community.id == community_id).values(id=Community.id))


async def _change_members(db: DB, community_id: int, delta: int) -> None:
    await db.execute(
        update(Community)
        .where(Community.id == community_id)
        .values(members_count=Community.members_count + delta)
    )


@router.get("", response_model=list[CommunityOut])
async def list_communities(
    db: DB,
    viewer: OptionalUser,
    q: Annotated[str | None, Query(max_length=64)] = None,
    kind: Annotated[str | None, Query(pattern="^(group|channel|forum)$")] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    count: Annotated[int, Query(ge=1, le=50)] = 30,
):
    """Поиск по названию и адресу. Без q — самые большие сообщества."""
    stmt = select(Community)
    if kind is None:
        stmt = stmt.where(Community.kind != "forum")
    if kind is not None:
        stmt = stmt.where(Community.kind == kind)
    if q and q.strip():
        query = q.strip().lower()
        lower = func.roost_lower if db.bind.dialect.name == "sqlite" else func.lower
        stmt = stmt.where(
            Community.slug.contains(query, autoescape=True)
            | lower(Community.name).contains(query, autoescape=True)
        )
    stmt = stmt.order_by(Community.members_count.desc(), Community.id.desc()).offset(offset).limit(count)
    communities = list((await db.scalars(stmt)).all())
    return await communities_out(db, communities, viewer.id if viewer else None)


@router.get("/mine", response_model=list[CommunityOut])
async def my_communities(me: CurrentUser, db: DB):
    rows = await db.scalars(
        select(Community)
        .join(CommunityMember, CommunityMember.community_id == Community.id)
        .where(CommunityMember.user_id == me.id, Community.kind != "forum")
        .order_by(CommunityMember.joined_at.desc())
    )
    return await communities_out(db, list(rows.all()), me.id)


@router.post(
    "", response_model=CommunityOut, status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("community")],
)
async def create_community(data: CommunityCreate, me: CurrentUser, db: DB):
    # Serialize creations by the same owner, including on SQLite.
    await db.execute(update(User).where(User.id == me.id).values(id=User.id))
    owned = await db.scalar(select(func.count()).select_from(CommunityMember).where(
        CommunityMember.user_id == me.id, CommunityMember.role == "owner"
    ))
    if owned >= 10:
        raise HTTPException(409, "Можно создать не более 10 сообществ")
    slug = data.slug.lower()
    if await db.scalar(select(Community.id).where(Community.slug == slug)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Такой адрес сообщества уже занят")
    community = Community(
        slug=slug,
        name=data.name.strip(),
        description=data.description.strip(),
        kind=data.kind,
        members_count=1,
    )
    db.add(community)
    await db.flush()
    db.add(CommunityMember(community_id=community.id, user_id=me.id, role="owner"))
    await db.commit()
    await db.refresh(community)
    return await _one(db, community, me.id)


@router.get("/{slug}", response_model=CommunityOut)
async def get_community(slug: str, db: DB, viewer: OptionalUser):
    community = await get_community_or_404(db, slug)
    return await _one(db, community, viewer.id if viewer else None)


@router.patch("/{slug}", response_model=CommunityOut)
async def update_community(slug: str, data: CommunityUpdate, me: CurrentUser, db: DB):
    community = await get_community_or_404(db, slug)
    await require_admin(db, community, me.id)
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(community, field, value.strip())
    # Правила комментариев меняет только владелец и админы — проверено выше
    await db.commit()
    await db.refresh(community)
    return await _one(db, community, me.id)


@router.post("/{slug}/avatar", response_model=CommunityOut)
async def upload_community_avatar(slug: str, file: UploadFile, me: CurrentUser, db: DB):
    community = await get_community_or_404(db, slug)
    await require_admin(db, community, me.id)
    old_url = community.avatar_url
    community.avatar_url = await save_avatar(file)
    await db.commit()
    await db.refresh(community)
    await run_in_threadpool(storage.delete_by_url, old_url)
    return await _one(db, community, me.id)


@router.post("/{slug}/cover", response_model=CommunityOut)
async def upload_cover(slug: str, file: UploadFile, me: CurrentUser, db: DB):
    community = await get_community_or_404(db, slug)
    await require_admin(db, community, me.id)
    data = await read_upload(file)
    webp = await process_image(images.process_cover, data)
    old = community.cover_url
    path = await run_in_threadpool(storage.save_file, webp)
    community.cover_url = storage.PUBLIC_PREFIX + path
    await db.commit()
    await run_in_threadpool(storage.delete_by_url, old)
    return await _one(db, community, me.id)


@router.delete("/{slug}/cover", response_model=CommunityOut)
async def delete_cover(slug: str, me: CurrentUser, db: DB):
    community = await get_community_or_404(db, slug)
    await require_admin(db, community, me.id)
    old = community.cover_url
    community.cover_url = None
    await db.commit()
    await run_in_threadpool(storage.delete_by_url, old)
    return await _one(db, community, me.id)


@router.post("/{slug}/join", response_model=CommunityOut)
async def join(slug: str, me: CurrentUser, db: DB):
    community = await get_community_or_404(db, slug)
    await _lock_members(db, community.id)
    if await get_role(db, community.id, me.id) is None:
        db.add(CommunityMember(community_id=community.id, user_id=me.id, role="member"))
        await _change_members(db, community.id, +1)
        await db.commit()
        await db.refresh(community)
    return await _one(db, community, me.id)


@router.delete("/{slug}/join", response_model=CommunityOut)
async def leave(slug: str, me: CurrentUser, db: DB):
    community = await get_community_or_404(db, slug)
    await _lock_members(db, community.id)
    role = await get_role(db, community.id, me.id)
    if role == "owner":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Владелец не может покинуть своё сообщество"
        )
    if role is not None:
        await db.execute(
            delete(CommunityMember).where(
                CommunityMember.community_id == community.id, CommunityMember.user_id == me.id
            )
        )
        await _change_members(db, community.id, -1)
        await db.commit()
        await db.refresh(community)
    return await _one(db, community, me.id)


@router.get("/{slug}/posts", response_model=PostPage)
async def community_posts(
    slug: str,
    db: DB,
    viewer: OptionalUser,
    start_from: int | None = None,
    count: Annotated[int, Query(ge=1, le=50)] = 20,
):
    """Стена сообщества. Написать пост: POST /posts с community_id."""
    community = await get_community_or_404(db, slug)
    stmt = select(Post).where(Post.community_id == community.id)
    return await fetch_page(db, stmt, start_from, count, viewer)


@router.get("/{slug}/members", response_model=list[CommunityMemberOut])
async def list_members(
    slug: str, db: DB,
    offset: Annotated[int, Query(ge=0)] = 0,
    count: Annotated[int, Query(ge=1, le=500)] = 500,
):
    """Участники: сначала владелец и администраторы."""
    community = await get_community_or_404(db, slug)
    rows = await db.execute(
        select(CommunityMember.role, User)
        .join(User, User.id == CommunityMember.user_id)
        .where(CommunityMember.community_id == community.id)
        .order_by(
            case(ROLE_ORDER, value=CommunityMember.role, else_=9),
            CommunityMember.joined_at, CommunityMember.user_id,
        )
        .offset(offset).limit(count)
    )
    members = [
        CommunityMemberOut(user=UserPublic.model_validate(user), role=role)
        for role, user in rows.all()
    ]
    return members


async def _member_or_404(db: DB, community: Community, username: str) -> CommunityMember:
    user = await db.scalar(select(User).where(User.username == username.lower()))
    member = await db.get(CommunityMember, (community.id, user.id)) if user else None
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Участник не найден")
    return member


@router.put("/{slug}/members/{username}/role", status_code=status.HTTP_204_NO_CONTENT)
async def set_role(slug: str, username: str, data: RoleUpdate, me: CurrentUser, db: DB):
    """Назначить или снять администратора — только владелец."""
    community = await get_community_or_404(db, slug)
    await _lock_members(db, community.id)
    if await get_role(db, community.id, me.id) != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Это может только владелец")
    member = await _member_or_404(db, community, username)
    if member.role == "owner":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя изменить роль владельца")
    member.role = data.role
    await db.commit()


@router.post("/{slug}/owner", response_model=CommunityOut)
async def transfer_owner(slug: str, data: CommunityOwnerTransfer, me: CurrentUser, db: DB):
    """Передача сообщества действующему администратору. Прежний владелец остаётся админом."""
    community = await get_community_or_404(db, slug)
    await _lock_members(db, community.id)
    if await get_role(db, community.id, me.id) != "owner":
        raise HTTPException(403, "Передать сообщество может только владелец")
    member = await _member_or_404(db, community, data.username)
    if member.role != "admin":
        raise HTTPException(400, "Сначала назначьте участника администратором")
    await db.execute(update(User).where(User.id == member.user_id).values(id=User.id))
    owned = await db.scalar(select(func.count()).select_from(CommunityMember).where(
        CommunityMember.user_id == member.user_id, CommunityMember.role == "owner"
    ))
    if owned >= 10:
        raise HTTPException(409, "У этого пользователя уже 10 сообществ")
    previous = await db.get(CommunityMember, (community.id, me.id))
    previous.role = "admin"
    member.role = "owner"
    await db.commit()
    return await _one(db, community, me.id)


@router.delete("/{slug}/members/{username}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(slug: str, username: str, me: CurrentUser, db: DB):
    """Исключить участника. Админ исключает участников, владелец — и админов."""
    community = await get_community_or_404(db, slug)
    await _lock_members(db, community.id)
    my_role = await require_admin(db, community, me.id)
    member = await _member_or_404(db, community, username)
    if member.role == "owner" or (member.role == "admin" and my_role != "owner"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостаточно прав")
    await db.delete(member)
    await _change_members(db, community.id, -1)
    await db.commit()


@router.put("/{slug}/settings", response_model=CommunityOut)
async def member_settings(slug: str, data: CommunityMemberSettings, me: CurrentUser, db: DB):
    """Мои настройки сообщества: показывать ли его записи в моей ленте."""
    community = await get_community_or_404(db, slug)
    member = await db.get(CommunityMember, (community.id, me.id))
    if member is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Вы не состоите в сообществе")
    member.show_in_feed = data.show_in_feed
    await db.commit()
    return await _one(db, community, me.id)


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_community(slug: str, me: CurrentUser, db: DB):
    """Удалить сообщество. Для форума прежнего формата доступ есть и у модератора."""
    community = await get_community_or_404(db, slug)
    await _lock_members(db, community.id)
    owner = await get_role(db, community.id, me.id) == "owner"
    if not owner and not (community.kind == "forum" and me.is_moderator):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Удалить сообщество может только владелец")
    old_avatar = community.avatar_url
    old_cover = community.cover_url
    await db.delete(community)
    await db.commit()
    await run_in_threadpool(storage.delete_by_url, old_avatar)
    await run_in_threadpool(storage.delete_by_url, old_cover)


@router.get("/{slug}/development")
async def development(slug: str, me: CurrentUser, db: DB):
    """Community overview for its management team."""
    from datetime import datetime, timedelta, timezone
    community = await get_community_or_404(db, slug)
    await require_admin(db, community, me.id)
    since = datetime.now(timezone.utc) - timedelta(days=7)
    totals = (await db.execute(select(func.count(Post.id), func.coalesce(func.sum(Post.likes_count), 0),
        func.coalesce(func.sum(Post.comments_count), 0)).where(Post.community_id == community.id))).one()
    new_members = await db.scalar(select(func.count()).select_from(CommunityMember).where(
        CommunityMember.community_id == community.id, CommunityMember.joined_at >= since))
    weekly_posts = await db.scalar(select(func.count()).select_from(Post).where(
        Post.community_id == community.id, Post.created_at >= since))
    return dict(members=community.members_count, posts=totals[0], likes=totals[1], comments=totals[2],
                joined_last_7_days=new_members, posts_last_7_days=weekly_posts)
