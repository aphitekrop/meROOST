"""Жалобы и модерация.

Любой пользователь может пожаловаться на пост, комментарий, сообщение,
пользователя или сообщество. Жалобы на один объект собираются в одну
карточку очереди. Модератор решает: «нарушения нет», «удалить»,
«заблокировать автора» или «удалить и заблокировать».

Первого администратора назначают командой на сервере:
    python -m app.cli make-admin ваше_имя
"""
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import tuple_, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.deps import DB, CurrentUser, Moderator
from app.models import Comment, Community, CommunityMember, Forum, Message, ModEvent, Post, Report, User
from app.routers.posts import _change_counter
from app.models import StickerPack
from app.routers.forums import remove_forum
from app.schemas import (
    BanIn,
    CountOut,
    CaseReport,
    ModEventOut,
    ModerationAction,
    MuteIn,
    NoteIn,
    UserCase,
    ModerationItem,
    ModUser,
    ReportCreated,
    ReportIn,
    RoleIn,
    UserPublic,
)
from app.services import modlog, spam, storage
from app.services.messenger import get_member_or_404
from app.services.modnotify import notify_staff
from app.services.moderation import ban, unban
from app.services.privacy import ensure_post_visible
from app.services.ratelimit import per_user

router = APIRouter(tags=["Жалобы и модерация"])

SNAPSHOT_LIMIT = 1000


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Не найдено — возможно, уже удалено")


async def _load_target(db: DB, kind: str, target_id: int):
    """Объект жалобы или None, если его уже нет."""
    model = {"post": Post, "comment": Comment, "message": Message, "user": User,
             "community": Community, "sticker_pack": StickerPack, "forum": Forum}[kind]
    return await db.get(model, target_id)


async def _owner_and_snapshot(db: DB, kind: str, obj) -> tuple[int | None, str, str | None]:
    """(чей это контент, текст для модератора, ссылка на сайте)."""
    if kind == "post":
        return obj.author_id, obj.text, f"/post/{obj.id}"
    if kind == "comment":
        return obj.author_id, obj.text, f"/post/{obj.post_id}"
    if kind == "message":
        return obj.sender_id, obj.text, None  # переписка приватная — ссылки нет
    if kind == "user":
        return obj.id, f"{obj.display_name} (@{obj.username})\n{obj.bio}", f"/u/{obj.username}"
    if kind == "forum":
        return obj.author_id, f"{obj.title}\n{obj.description}", f"/forums/{obj.id}"
    if kind == "sticker_pack":
        return obj.owner_id, obj.name, f"/stickers/{obj.id}"
    owner_id = await db.scalar(
        select(CommunityMember.user_id).where(
            CommunityMember.community_id == obj.id, CommunityMember.role == "owner"
        )
    )
    return owner_id, f"{obj.name}\n{obj.description}", f"/c/{obj.slug}"


async def _ensure_reporter_can_see(db: DB, me: User, kind: str, obj) -> None:
    """Жаловаться можно только на то, что ты действительно видишь."""
    if kind == "post":
        await db.refresh(obj, ["author"])
        await ensure_post_visible(db, me, obj)
    elif kind == "comment":
        post = await db.get(Post, obj.post_id)
        await db.refresh(post, ["author"])
        await ensure_post_visible(db, me, post)
    elif kind == "message":
        await get_member_or_404(db, obj.conversation_id, me.id)
        if obj.secret_payload:
            raise HTTPException(
                400, "Секретное сообщение не видно даже серверу. Пожалуйтесь на пользователя — модератор проверит профиль"
            )


# ---------- Жалобы ----------


@router.post(
    "/reports",
    response_model=ReportCreated,
    status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("report")],
)
async def create_report(data: ReportIn, me: CurrentUser, db: DB):
    """Пожаловаться. Повторная жалоба на то же самое не создаёт дубль."""
    obj = await _load_target(db, data.target_type, data.target_id)
    if obj is None:
        raise _not_found()
    await _ensure_reporter_can_see(db, me, data.target_type, obj)
    owner_id, snapshot, _ = await _owner_and_snapshot(db, data.target_type, obj)
    if owner_id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя пожаловаться на себя")

    existing = await db.scalar(
        select(Report).where(
            Report.reporter_id == me.id,
            Report.target_type == data.target_type,
            Report.target_id == data.target_id,
        )
    )
    if existing is not None:
        return ReportCreated(id=existing.id)
    report = Report(
        reporter_id=me.id,
        target_type=data.target_type,
        target_id=data.target_id,
        target_user_id=owner_id,
        reason=data.reason,
        comment=data.comment.strip(),
        snapshot=(snapshot or "")[:SNAPSHOT_LIMIT],
    )
    db.add(report)
    try:
        await db.commit()
        await notify_staff(db, "Новая жалоба", "Откройте «Модерация»", "/moderation", "mod-reports")
    except IntegrityError:  # двойное нажатие
        await db.rollback()
        existing = await db.scalar(
            select(Report.id).where(
                Report.reporter_id == me.id,
                Report.target_type == data.target_type,
                Report.target_id == data.target_id,
            )
        )
        return ReportCreated(id=existing)
    return ReportCreated(id=report.id)


# ---------- Очередь модерации ----------


@router.get("/moderation/count", response_model=CountOut)
async def open_count(_: Moderator, db: DB):
    """Сколько объектов ждут проверки — для значка в меню."""
    n = await db.scalar(
        select(func.count()).select_from(
            select(Report.target_type, Report.target_id)
            .where(Report.status == "open")
            .group_by(Report.target_type, Report.target_id)
            .subquery()
        )
    )
    events = await db.scalar(select(func.count()).select_from(ModEvent).where(ModEvent.needs_review.is_(True)))
    from app.models import Conversation
    support = await db.scalar(select(func.count()).select_from(Conversation).where(Conversation.kind == "roost", Conversation.support_status == "open"))
    return CountOut(count=(n or 0) + (events or 0) + (support or 0))


@router.get("/moderation/reports", response_model=list[ModerationItem])
async def moderation_queue(
    _: Moderator,
    db: DB,
    status_filter: str = Query("open", alias="status", pattern="^(open|resolved|dismissed|done)$"),
):
    """Очередь: жалобы, сгруппированные по объекту, сначала с большим числом жалоб.
    status=done — рассмотренные (и решённые, и «нарушения нет»), сначала самые свежие."""
    wanted = ("resolved", "dismissed") if status_filter == "done" else (status_filter,)
    rows = (
        await db.scalars(
            select(Report)
            .where(Report.status.in_(wanted))
            .order_by(Report.id.desc())
            .limit(2000)
        )
    ).all()
    groups: dict[tuple[str, int], list[Report]] = {}
    for r in rows:
        groups.setdefault((r.target_type, r.target_id), []).append(r)

    user_ids = {r.target_user_id for r in rows if r.target_user_id}
    user_ids |= {r.resolved_by_id for r in rows if r.resolved_by_id}
    users = {}
    if user_ids:
        users = {u.id: u for u in (await db.scalars(select(User).where(User.id.in_(user_ids)))).all()}

    owner_totals = dict((await db.execute(
        select(Report.target_user_id, func.count()).where(
            Report.target_user_id.in_(user_ids), Report.reason != "review"
        ).group_by(Report.target_user_id)
    )).all())
    target_totals = {
        (kind, target_id): count for kind, target_id, count in (await db.execute(
            select(Report.target_type, Report.target_id, func.count()).where(
                tuple_(Report.target_type, Report.target_id).in_(list(groups)), Report.reason != "review"
            ).group_by(Report.target_type, Report.target_id)
        )).all()
    }
    items = []
    for (kind, target_id), reports in groups.items():
        first = min(reports, key=lambda r: r.id)
        obj = await _load_target(db, kind, target_id)
        link = None
        if obj is not None:
            _, _, link = await _owner_and_snapshot(db, kind, obj)
        owner = users.get(first.target_user_id)
        latest = max(reports, key=lambda r: r.resolved_at or r.created_at)
        resolver = users.get(latest.resolved_by_id) if latest.resolved_by_id else None
        items.append(
            ModerationItem(
                target_type=kind,
                target_id=target_id,
                reports_count=len(reports),
                reports_total=target_totals.get((kind, target_id), 0),
                owner_reports_total=owner_totals.get(first.target_user_id, 0),
                reasons=dict(Counter(r.reason for r in reports)),
                comments=[r.comment for r in reports if r.comment][:20],
                snapshot=first.snapshot,
                exists=obj is not None,
                link=link,
                target_user=UserPublic.model_validate(owner) if owner else None,
                target_user_banned=bool(owner and owner.is_banned),
                first_at=first.created_at,
                last_at=max(r.created_at for r in reports),
                status=latest.status,
                resolved_at=latest.resolved_at,
                resolved_by=UserPublic.model_validate(resolver) if resolver else None,
            )
        )
    if status_filter == "open":
        items.sort(key=lambda i: (i.reports_count, i.last_at), reverse=True)
    else:  # рассмотренные: свежие решения сверху
        items.sort(key=lambda i: i.resolved_at or i.last_at, reverse=True)
    return items[:200]


async def _remove(db: DB, kind: str, obj) -> str | None:
    """Удалить объект жалобы. Возвращает адрес аватара, который нужно стереть с диска."""
    if kind == "post":
        if obj.repost_of_id is not None:
            await _change_counter(db, obj.repost_of_id, Post.reposts_count, -1)
        await db.delete(obj)
    elif kind == "comment":
        await _change_counter(db, obj.post_id, Post.comments_count, -1)
        await db.delete(obj)
    elif kind == "message":
        await db.delete(obj)
    elif kind == "forum":
        await remove_forum(db, obj)
    elif kind == "sticker_pack":
        await db.delete(obj)
    elif kind == "community":
        avatar = obj.avatar_url
        await db.delete(obj)
        return avatar
    return None  # пользователя не удаляем — его блокируют


def _check_can_ban(me: User, target: User) -> None:
    if target.id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя заблокировать себя")
    if target.is_moderator and me.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Модератора может заблокировать только администратор")


@router.post("/moderation/resolve", status_code=status.HTTP_204_NO_CONTENT)
async def resolve(data: ModerationAction, me: Moderator, db: DB):
    """Решение по всем открытым жалобам на объект."""
    if not data.reason.strip():
        raise HTTPException(422, "Укажите конкретное основание решения и применённое правило")
    reporters = (await db.scalars(select(Report.reporter_id).where(
        Report.target_type == data.target_type, Report.target_id == data.target_id,
        Report.status == "open"))).all()
    obj = await _load_target(db, data.target_type, data.target_id)
    owner_id = None
    if obj is not None:
        owner_id, _, _ = await _owner_and_snapshot(db, data.target_type, obj)
    else:
        owner_id = await db.scalar(
            select(Report.target_user_id).where(
                Report.target_type == data.target_type, Report.target_id == data.target_id
            ).limit(1)
        )
    owner = await db.get(User, owner_id) if owner_id else None
    wants_ban = data.action in ("ban", "remove_ban") or (
        data.action == "remove" and data.target_type == "user"
    )
    if wants_ban:
        if owner is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Не удалось определить автора")
        _check_can_ban(me, owner)

    old_avatar = None
    if data.action in ("remove", "remove_ban") and obj is not None:
        old_avatar = await _remove(db, data.target_type, obj)

    await db.execute(
        update(Report)
        .where(
            Report.target_type == data.target_type,
            Report.target_id == data.target_id,
            Report.status == "open",
        )
        .values(
            status="dismissed" if data.action == "dismiss" else "resolved",
            resolved_by_id=me.id,
            resolved_at=datetime.now(timezone.utc),
        )
    )
    await db.commit()
    if wants_ban:
        await ban(db, owner, data.ban_days, data.reason or "нарушение правил", me.id)
    decision = {"dismiss": "жалоба отклонена", "remove": "материал удалён",
                "ban": "аккаунт ограничен", "remove_ban": "материал удалён, аккаунт ограничен"}[data.action]
    duration = ""
    if wants_ban:
        duration = f"Срок ограничения: {data.ban_days} дней. " if data.ban_days else "Срок ограничения: бессрочно. "
    message = (f"Решение модерации: {decision}. Объект: {data.target_type} #{data.target_id}. "
               f"Основание: {data.reason.strip()}. Решение принято модератором вручную. "
               f"{duration}"
               "Запросить пересмотр: Aphitekrop@gmail.com, укажите объект и причины несогласия. "
               "Другие предусмотренные законом способы защиты сохраняются.")
    recipients = set(reporters)
    if owner_id and data.action != "dismiss":
        recipients.add(owner_id)
    for user_id in recipients:
        recipient = await db.get(User, user_id)
        if recipient:
            await _notify_user(db, recipient, message)
    if old_avatar:
        storage.delete_by_url(old_avatar)


# ---------- Пользователи ----------


async def _mod_user(db: DB, user: User) -> ModUser:
    open_reports = await db.scalar(
        select(func.count()).select_from(Report).where(
            Report.target_user_id == user.id, Report.status == "open"
        )
    )
    return ModUser(
        **UserPublic.model_validate(user).model_dump(),
        role=user.role,
        banned_until=user.banned_until if user.is_banned else None,
        ban_reason=user.ban_reason if user.is_banned else "",
        open_reports=open_reports or 0,
        muted_until=user.muted_until if spam.is_muted(user) else None,
        spam_strikes=user.spam_strikes,
        ban_auto=user.ban_auto and user.is_banned,
    )


async def _user_or_404(db: DB, username: str) -> User:
    user = await db.scalar(select(User).where(User.username == username.lower()))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    return user


@router.get("/moderation/users", response_model=list[ModUser])
async def moderation_users(
    _: Moderator, db: DB, q: str = "", banned: bool = False, staff: bool = False
):
    """Поиск пользователей для модератора (видны и скрытые из поиска)."""
    stmt = select(User)
    query = q.strip().lower().lstrip("@")
    if query:
        pattern = f"%{query}%"
        stmt = stmt.where(User.username.like(pattern) | func.lower(User.display_name).like(pattern)
                          | (User.email == query))
    if banned:
        stmt = stmt.where(User.banned_until > datetime.now(timezone.utc))
    if staff:
        stmt = stmt.where(User.role.in_(("moderator", "admin")))
    users = (await db.scalars(stmt.order_by(User.id.desc()).limit(50))).all()
    return [await _mod_user(db, u) for u in users]


@router.post("/moderation/users/{username}/ban", response_model=ModUser)
async def ban_user(username: str, data: BanIn, me: Moderator, db: DB):
    """Заблокировать на days дней (не указано — навсегда)."""
    user = await _user_or_404(db, username)
    _check_can_ban(me, user)
    await ban(db, user, data.days, data.reason or "нарушение правил", me.id)
    return await _mod_user(db, user)


@router.delete("/moderation/users/{username}/ban", response_model=ModUser)
async def unban_user(username: str, me: Moderator, db: DB):
    user = await _user_or_404(db, username)
    await unban(db, user, me.id)
    return await _mod_user(db, user)


@router.put("/moderation/users/{username}/role", response_model=ModUser)
async def set_role(username: str, data: RoleIn, me: Moderator, db: DB):
    """Назначить модератора или администратора — только администратор."""
    if me.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Роли назначает только администратор")
    user = await _user_or_404(db, username)
    if user.id == me.id and data.role != "admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя снять роль администратора с себя")
    user.role = data.role
    await db.commit()
    await db.refresh(user)
    return await _mod_user(db, user)


# ---------- «Дело» аккаунта: история и инструменты ----------


async def _notify_user(db: DB, user: User, text: str) -> None:
    """Официальное сообщение пользователю в его чат с Roost (доходит и до забаненного)."""
    from app.services.roost import ensure_roost_chat, send_roost_message

    cid = await ensure_roost_chat(db, user.id)
    await send_roost_message(db, cid, text)


@router.get("/moderation/users/{username}/case", response_model=UserCase)
async def user_case(username: str, _: Moderator, db: DB):
    """История аккаунта: журнал действий, все жалобы на него (в том числе закрытые),
    сколько жалоб подавал он сам."""
    user = await _user_or_404(db, username)
    events = (
        await db.scalars(
            select(ModEvent).where(ModEvent.user_id == user.id).order_by(ModEvent.id.desc()).limit(200)
            .options(selectinload(ModEvent.actor))
        )
    ).all()
    reports = (
        await db.scalars(
            select(Report).where(Report.target_user_id == user.id).order_by(Report.id.desc()).limit(100)
            .options(selectinload(Report.reporter))
        )
    ).all()
    total_against = await db.scalar(
        select(func.count()).select_from(Report).where(Report.target_user_id == user.id)
    )
    by_total = await db.scalar(select(func.count()).select_from(Report).where(Report.reporter_id == user.id))
    by_dismissed = await db.scalar(
        select(func.count()).select_from(Report).where(
            Report.reporter_id == user.id, Report.status == "dismissed"
        )
    )
    return UserCase(
        user=await _mod_user(db, user),
        created_at=user.created_at,
        muted_until=user.muted_until if user.muted_until and spam.is_muted(user) else None,
        spam_strikes=user.spam_strikes,
        events=[ModEventOut.model_validate(e) for e in events],
        reports_against=[
            CaseReport(
                id=r.id, target_type=r.target_type, target_id=r.target_id, reason=r.reason,
                comment=r.comment, snapshot=r.snapshot, status=r.status, created_at=r.created_at,
                reporter=UserPublic.model_validate(r.reporter) if r.reporter else None,
            )
            for r in reports
        ],
        reports_against_total=total_against or 0,
        reports_by_total=by_total or 0,
        reports_by_dismissed=by_dismissed or 0,
    )


@router.post("/moderation/users/{username}/note", response_model=ModEventOut)
async def add_note(username: str, data: NoteIn, me: Moderator, db: DB):
    """Внутренняя заметка о пользователе (видят только модераторы)."""
    user = await _user_or_404(db, username)
    event = modlog.log(db, user.id, "note", data.text.strip(), actor_id=me.id)
    await db.commit()
    await db.refresh(event, ["actor"])
    return ModEventOut.model_validate(event)


@router.post("/moderation/users/{username}/warn", response_model=ModEventOut)
async def warn_user(username: str, data: NoteIn, me: Moderator, db: DB):
    """Официальное предупреждение: приходит пользователю в чат Roost и записывается в дело."""
    user = await _user_or_404(db, username)
    _check_can_ban(me, user)
    event = modlog.log(db, user.id, "warn", data.text.strip(), actor_id=me.id)
    await db.commit()
    await _notify_user(db, user, f"⚠ Предупреждение от модерации: {data.text.strip()}")
    await db.refresh(event, ["actor"])
    return ModEventOut.model_validate(event)


@router.post("/moderation/users/{username}/mute", response_model=ModUser)
async def mute_user(username: str, data: MuteIn, me: Moderator, db: DB):
    """Таймаут: нельзя публиковать и писать, но можно читать и входить."""
    user = await _user_or_404(db, username)
    _check_can_ban(me, user)
    user.muted_until = datetime.now(timezone.utc) + timedelta(minutes=data.minutes)
    reason = data.reason.strip()
    modlog.log(db, user.id, "mute", f"{data.minutes} мин. {reason}".strip(), actor_id=me.id)
    await db.commit()
    await _notify_user(
        db, user, f"Вам ограничены публикации и сообщения на {data.minutes} мин."
        + (f" Причина: {reason}" if reason else "")
    )
    return await _mod_user(db, user)


@router.delete("/moderation/users/{username}/mute", response_model=ModUser)
async def unmute_user(username: str, me: Moderator, db: DB):
    user = await _user_or_404(db, username)
    user.muted_until = None
    modlog.log(db, user.id, "unmute", "", actor_id=me.id)
    await db.commit()
    return await _mod_user(db, user)


@router.post("/moderation/users/{username}/strikes/reset", response_model=ModUser)
async def reset_strikes(username: str, me: Moderator, db: DB):
    """Обнулить лесенку антиспама (если сработала по ошибке)."""
    user = await _user_or_404(db, username)
    user.spam_strikes = 0
    user.muted_until = None
    modlog.log(db, user.id, "strikes_reset", "", actor_id=me.id)
    await db.commit()
    return await _mod_user(db, user)


@router.get("/moderation/events", response_model=list[ModEventOut])
async def moderation_events(
    _: Moderator,
    db: DB,
    pending: bool = True,
    kind: str = Query("", max_length=24),
):
    """Лента событий: по умолчанию — ждущие проверки (автоматические таймауты и баны за спам)."""
    stmt = select(ModEvent).options(selectinload(ModEvent.actor)).order_by(ModEvent.id.desc()).limit(200)
    if pending:
        stmt = stmt.where(ModEvent.needs_review.is_(True))
    if kind:
        stmt = stmt.where(ModEvent.kind == kind)
    events = (await db.scalars(stmt)).all()
    user_ids = {e.user_id for e in events}
    names = dict((await db.execute(select(User.id, User.username).where(User.id.in_(user_ids)))).all()) if user_ids else {}
    out = []
    for e in events:
        item = ModEventOut.model_validate(e)
        item.username = names.get(e.user_id)
        out.append(item)
    return out


@router.post("/moderation/events/{event_id}/review", status_code=status.HTTP_204_NO_CONTENT)
async def review_event(event_id: int, _: Moderator, db: DB):
    """Отметить событие просмотренным."""
    await db.execute(update(ModEvent).where(ModEvent.id == event_id).values(needs_review=False))
    await db.commit()
