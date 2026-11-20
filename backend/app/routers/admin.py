"""Статистика сайта для владельца (роль admin): только общие цифры, без личных данных."""
import os
import shutil
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.deps import DB, Admin
from app.models import (
    ActivityDay,
    Comment,
    Community,
    Conversation,
    Like,
    Media,
    Message,
    Post,
    PushSubscription,
    Report,
    StickerPack,
    Story,
    User,
)
from app.realtime import manager
from app.schemas import AdminStats, DayCount
from app.services import storage
from app.services.roost import ROOST_USERNAME

router = APIRouter(prefix="/admin", tags=["Статистика"])

STARTED_AT = time.time()
CHART_DAYS = 30
ABANDONED_DAYS = 7


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def _db_size() -> int:
    url = settings.database_url
    if not url.startswith("sqlite"):
        return 0
    file = Path(url.split("///", 1)[-1])
    return sum(p.stat().st_size for p in (file, Path(f"{file}-wal")) if p.exists())


def _memory() -> tuple[int, int]:
    """(всего, доступно) байт — из /proc/meminfo (Linux)."""
    try:
        info = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        kb = lambda key: int(info[key].strip().split()[0]) * 1024  # noqa: E731
        return kb("MemTotal"), kb("MemAvailable")
    except Exception:
        return 0, 0


def _disk() -> dict:
    root = storage.media_root()
    usage = shutil.disk_usage(root)
    mem_total, mem_free = _memory()
    return {
        "uploads_bytes": _dir_size(root),
        "archive_bytes": _dir_size(storage.archive_root()),
        "db_bytes": _db_size(),
        "disk_total_bytes": usage.total,
        "disk_free_bytes": usage.free,
        "memory_total_bytes": mem_total,
        "memory_free_bytes": mem_free,
    }


def _series(rows, days: list[date]) -> list[DayCount]:
    counts = {}
    for d, n in rows:
        if isinstance(d, str):
            d = date.fromisoformat(d[:10])
        counts[d] = n
    return [DayCount(day=d, count=counts.get(d, 0)) for d in days]


@router.get("/stats", response_model=AdminStats)
async def stats(_: Admin, db: DB):
    now = datetime.now(timezone.utc)
    today = now.date()
    days = [today - timedelta(days=i) for i in range(CHART_DAYS - 1, -1, -1)]
    since = now - timedelta(days=CHART_DAYS)
    chat_msgs = Message.conversation_id.not_in(select(Conversation.id).where(Conversation.kind == "roost"))

    async def count(model, *where):
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    async def active_since(d: date):
        return await db.scalar(select(func.count(func.distinct(ActivityDay.user_id))).where(ActivityDay.day >= d)) or 0

    # Последний визит каждого: самый поздний из «дня активности», «был(а) в сети» и регистрации
    last_day = dict(
        (await db.execute(select(ActivityDay.user_id, func.max(ActivityDay.day)).group_by(ActivityDay.user_id))).all()
    )
    users = (await db.execute(select(User.id, User.created_at, User.last_seen_at).where(User.username != ROOST_USERNAME))).all()
    week_ago = now - timedelta(days=ABANDONED_DAYS)
    abandoned = one_day = 0
    for uid, created, seen in users:
        created = _aware(created)
        candidates = [created, _aware(seen)]
        d = last_day.get(uid)
        if d:
            d = date.fromisoformat(d) if isinstance(d, str) else d
            candidates.append(datetime(d.year, d.month, d.day, 23, 59, tzinfo=timezone.utc))
        last = max(c for c in candidates if c)
        if created < week_ago and last < week_ago:
            abandoned += 1
            if last - created < timedelta(days=1):
                one_day += 1  # зарегистрировался и больше не возвращался

    reg_rows = (
        await db.execute(
            select(func.date(User.created_at), func.count()).where(User.created_at >= since, User.username != ROOST_USERNAME).group_by(func.date(User.created_at))
        )
    ).all()
    act_rows = (
        await db.execute(
            select(ActivityDay.day, func.count()).where(ActivityDay.day >= days[0]).group_by(ActivityDay.day)
        )
    ).all()
    msg_rows = (
        await db.execute(
            select(func.date(Message.created_at), func.count())
            .where(Message.created_at >= since, chat_msgs)
            .group_by(func.date(Message.created_at))
        )
    ).all()

    start_today = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
    return AdminStats(
        generated_at=now,
        users_total=len(users),
        users_today=await count(User, User.created_at >= start_today, User.username != ROOST_USERNAME),
        users_7d=await count(User, User.created_at >= now - timedelta(days=7), User.username != ROOST_USERNAME),
        users_30d=await count(User, User.created_at >= since, User.username != ROOST_USERNAME),
        users_google=await count(User, User.google_sub.is_not(None)),
        users_banned=await count(User, User.banned_until.is_not(None), User.banned_until > now),
        online_now=len(manager._connections),
        **manager.client_counts(),
        today_android=await count(ActivityDay, ActivityDay.day == today, ActivityDay.used_android.is_(True)),
        today_web=await count(ActivityDay, ActivityDay.day == today, ActivityDay.used_web.is_(True)),
        today_both=await count(ActivityDay, ActivityDay.day == today, ActivityDay.used_android.is_(True), ActivityDay.used_web.is_(True)),
        today_unknown=await count(ActivityDay, ActivityDay.day == today, ActivityDay.used_android.is_(False), ActivityDay.used_web.is_(False)),
        active_today=await active_since(today),
        active_7d=await active_since(today - timedelta(days=6)),
        active_30d=await active_since(today - timedelta(days=29)),
        abandoned=abandoned,
        never_returned=one_day,
        push_devices=await count(PushSubscription),
        posts_total=await count(Post),
        posts_today=await count(Post, Post.created_at >= start_today),
        comments_total=await count(Comment),
        likes_total=await count(Like),
        messages_total=await count(Message, chat_msgs),
        messages_today=await count(Message, Message.created_at >= start_today, chat_msgs),
        secret_chats=await count(Conversation, Conversation.kind == "secret"),
        group_chats=await count(Conversation, Conversation.kind == "group"),
        communities=await count(Community),
        stories_active=await count(Story, Story.expires_at > now),
        videos=await count(Media, Media.kind.in_(("video", "circle"))),
        voices=await count(Media, Media.kind == "voice"),
        sticker_packs_total=await count(StickerPack),
        reports_open=await count(Report, Report.status == "open"),
        registrations=_series(reg_rows, days),
        active_users=_series(act_rows, days),
        messages=_series(msg_rows, days),
        uptime_seconds=int(time.time() - STARTED_AT),
        **await run_in_threadpool(_disk),
    )
