"""Выгрузка данных пользователя (право на доступ и переносимость: GDPR ст. 15 и 20,
152-ФЗ ст. 14).

scope="all"    — всё, что сервис хранит о человеке: аккаунт, настройки, анкета, записи,
                 комментарии, свои сообщения, подписки, чёрный список, заметки,
                 напоминания и журнал модерации по его аккаунту;
scope="public" — только то, что видно всем (открытая часть профиля и открытые записи).

Чужие данные не выгружаются: в сообщениях — только написанные самим человеком,
в подписках — только имена пользователей, внутренние заметки модераторов — не включаются.
"""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ActivityDay,
    PostPoll,
    PollVote,
    PollChoice,
    GameVisibility,
    Notification,
    AchievementGrant,
    GameResult,
    ChessMatch,
    GameLoadout,
    AdminTestSession,
    ScheduledPost,
    GameAchievementGrant,
    ContestEntry,
    ContestResult,
    AchievementState,
    RewardGrant,
    AndroidPushSubscription,
    Block,
    Comment,
    Follow,
    Like,
    Message,
    Media,
    ModEvent,
    Post,
    ProfileField,
    PrivacyRequest,
    PrivacyRequestEvent,
    Report,
    RoostReminder,
    Story,
    StoryLike,
    StoryComment,
    User,
    UserNote,
)
from app.services.privacy import privacy_mode
from app.services.profile_fields import BY_KEY

MAX_ROWS = 20000  # предохранитель для очень старых аккаунтов


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def _usernames(db: AsyncSession, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = await db.execute(select(User.id, User.username).where(User.id.in_(set(ids))))
    return dict(rows.all())


async def _poll_export(db, ids):
    if not ids:
        return []
    polls = (await db.scalars(select(PostPoll).where(PostPoll.post_id.in_(ids)))).all()
    counts = {
        (pid, option): n
        for pid, option, n in (
            await db.execute(
                select(PollChoice.post_id, PollChoice.option_index, func.count())
                .where(PollChoice.post_id.in_(ids))
                .group_by(PollChoice.post_id, PollChoice.option_index)
            )
        ).all()
    }
    return [
        dict(
            post_id=p.post_id,
            question=p.question,
            closed=p.closed,
            multiple=p.multiple,
            options=[
                dict(text=text, votes=counts.get((p.post_id, i), 0))
                for i, text in enumerate(p.options)
            ],
        )
        for p in polls
    ]


async def build_export(db: AsyncSession, user: User, scope: str) -> dict:
    for model, owner in (
        (Post, Post.author_id),
        (Comment, Comment.author_id),
        (Message, Message.sender_id),
        (Like, Like.user_id),
        (PollVote, PollVote.user_id),
    ):
        if (
            await db.scalar(
                select(func.count()).select_from(model).where(owner == user.id)
            )
            > MAX_ROWS
        ):
            raise HTTPException(
                409,
                "Объём данных превышает лимит самостоятельной выгрузки. Для полной копии напишите на Aphitekrop@gmail.com; данные не обрезаны",
            )
    fields = (
        await db.scalars(select(ProfileField).where(ProfileField.user_id == user.id))
    ).all()
    fields = [f for f in fields if f.key in BY_KEY and f.value]
    profile_open = user.profile_visibility == "everyone"
    posts_open = profile_open and user.posts_visibility == "everyone"

    if scope == "public":
        posts = []
        if posts_open:
            rows = (
                await db.scalars(
                    select(Post)
                    .where(
                        Post.author_id == user.id,
                        Post.audience.is_(None),
                        Post.community_id.is_(None),
                    )
                    .order_by(Post.id)
                    .limit(MAX_ROWS)
                )
            ).all()
            posts = [
                {
                    "id": p.id,
                    "title": p.title,
                    "text": p.text,
                    "created_at": _iso(p.created_at),
                }
                for p in rows
            ]
        return {
            "post_polls": await _poll_export(db, [p["id"] for p in posts]),
            "scope": "public",
            "note": "Только то, что видно всем пользователям сервиса.",
            "exported_at": _iso(datetime.now(timezone.utc)),
            "profile": {
                "username": user.username,
                "display_name": user.display_name,
                "bio": user.bio if profile_open else None,
                "avatar_url": user.avatar_url,
                "fields": (
                    {
                        BY_KEY[f.key].label: f.value
                        for f in fields
                        if f.visibility == "everyone"
                    }
                    if profile_open
                    else {}
                ),
            },
            "posts": posts,
        }

    posts = (
        await db.scalars(
            select(Post)
            .where(Post.author_id == user.id)
            .order_by(Post.id)
            .limit(MAX_ROWS)
        )
    ).all()
    comments = (
        await db.scalars(
            select(Comment)
            .where(Comment.author_id == user.id)
            .order_by(Comment.id)
            .limit(MAX_ROWS)
        )
    ).all()
    likes = (
        await db.scalars(
            select(Like.post_id).where(Like.user_id == user.id).limit(MAX_ROWS)
        )
    ).all()
    messages = (
        await db.scalars(
            select(Message)
            .where(Message.sender_id == user.id)
            .order_by(Message.id)
            .limit(MAX_ROWS)
        )
    ).all()
    stories = (
        await db.scalars(
            select(Story).where(Story.author_id == user.id).order_by(Story.id)
        )
    ).all()
    reminders = (
        await db.scalars(select(RoostReminder).where(RoostReminder.user_id == user.id))
    ).all()
    notes = (
        await db.scalars(select(UserNote).where(UserNote.owner_id == user.id))
    ).all()
    following = (
        await db.scalars(
            select(Follow.followee_id).where(Follow.follower_id == user.id)
        )
    ).all()
    followers = (
        await db.scalars(
            select(Follow.follower_id).where(Follow.followee_id == user.id)
        )
    ).all()
    blocked = (
        await db.scalars(select(Block.blocked_id).where(Block.blocker_id == user.id))
    ).all()
    events = (
        await db.scalars(
            select(ModEvent)
            .where(ModEvent.user_id == user.id, ModEvent.kind != "note")
            .order_by(ModEvent.id)
        )
    ).all()
    media = (await db.scalars(select(Media).where(Media.owner_id == user.id))).all()
    android_devices = (
        await db.scalars(
            select(AndroidPushSubscription).where(
                AndroidPushSubscription.user_id == user.id
            )
        )
    ).all()
    privacy_requests = (
        await db.scalars(
            select(PrivacyRequest).where(PrivacyRequest.user_id == user.id)
        )
    ).all()
    privacy_events = (
        await db.scalars(
            select(PrivacyRequestEvent)
            .where(PrivacyRequestEvent.request_id.in_([r.id for r in privacy_requests]))
            .order_by(PrivacyRequestEvent.id)
        )
    ).all()
    reports_filed = (
        await db.scalars(select(Report).where(Report.reporter_id == user.id))
    ).all()
    names = await _usernames(
        db, [*following, *followers, *blocked, *(n.target_id for n in notes)]
    )

    return {
        "post_polls": await _poll_export(db, [p.id for p in posts]),
        "game_visibility": {
            k: getattr(await db.get(GameVisibility, user.id), k, None)
            for k in ("global_visible", "friends_visible")
        },
        "poll_choices": [
            dict(post_id=c.post_id, option_index=c.option_index)
            for c in (
                await db.scalars(
                    select(PollChoice).where(PollChoice.user_id == user.id)
                )
            ).all()
        ],
        "poll_votes": [
            dict(
                post_id=v.post_id,
                option_index=v.option_index,
                voted_at=_iso(v.voted_at),
            )
            for v in (
                await db.scalars(select(PollVote).where(PollVote.user_id == user.id))
            ).all()
        ],
        "scope": "all",
        "note": "Самостоятельная копия основных данных аккаунта. Файлы перечислены отдельно; для дополнительных данных и копий файлов обратитесь к оператору. Это не исчерпывающий ответ на запрос по статье 15 GDPR.",
        "exported_at": _iso(datetime.now(timezone.utc)),
        "account": {
            "profile_timezone": user.profile_timezone,
            "username": user.username,
            "display_name": user.display_name,
            "bio": user.bio,
            "email": user.email,
            "email_verified": user.email_verified,
            "avatar_url": user.avatar_url,
            "cover_url": user.cover_url,
            "created_at": _iso(user.created_at),
            "last_seen_at": _iso(user.last_seen_at),
            "role": user.role,
            "has_password": user.has_password,
            "has_recovery_code": bool(user.recovery_hash),
            "restricted_until": _iso(user.banned_until) if user.is_banned else None,
            "restriction_reason": user.ban_reason if user.is_banned else None,
        },
        "activity_days": [
            {
                "day": row.day.isoformat(),
                "android": row.used_android,
                "web": row.used_web,
            }
            for row in (
                await db.scalars(
                    select(ActivityDay)
                    .where(ActivityDay.user_id == user.id)
                    .order_by(ActivityDay.day)
                )
            ).all()
        ],
        "contest": {
            "participation": {
                "opted_out": entry.opted_out,
                "excluded": entry.excluded,
                "reason": entry.reason,
            }
            if (entry := await db.get(ContestEntry, user.id))
            else {"opted_out": False, "excluded": False, "reason": ""},
            "result": {
                "place": result.place,
                "score": result.units / 2,
                "direct": result.direct,
                "second": result.second,
                "choice": result.choice,
            }
            if (result := await db.get(ContestResult, user.id))
            else None,
        },
        "scheduled_posts": [dict(id=s.id, community_id=s.community_id, publish_at=_iso(s.publish_at),
            post=s.payload, error=s.error) for s in await db.scalars(select(ScheduledPost).where(ScheduledPost.author_id == user.id))],
        "admin_test_sessions": [
            dict(
                created_at=_iso(s.created_at),
                expires_at=_iso(s.expires_at),
                state=s.state,
            )
            for s in (
                await db.scalars(
                    select(AdminTestSession).where(AdminTestSession.user_id == user.id)
                )
            ).all()
        ],
        "chess_matches": [dict(id=g.id,white_id=g.white_id,black_id=g.black_id,status=g.status,moves=g.moves,result=g.result) for g in await db.scalars(select(ChessMatch).where((ChessMatch.white_id==user.id)|(ChessMatch.black_id==user.id)))],
        "game_loadout": (await db.get(GameLoadout, user.id)).choices
        if await db.get(GameLoadout, user.id)
        else {},
        "game_achievements": [
            dict(code=g.code, earned_at=_iso(g.earned_at))
            for g in (
                await db.scalars(
                    select(GameAchievementGrant).where(
                        GameAchievementGrant.user_id == user.id
                    )
                )
            ).all()
        ],
        "game_results": [
            {
                "run_id": r.run_id,
                "game": r.game,
                "details": r.details,
                "outcome": r.outcome,
                "points": r.points,
                "created_at": _iso(r.created_at),
            }
            for r in (
                await db.scalars(
                    select(GameResult).where(GameResult.user_id == user.id)
                )
            ).all()
        ],
        "gift_notifications": [
            {
                "id": n.id,
                "gift": n.gift_payload,
                "is_read": n.is_read,
                "created_at": _iso(n.created_at),
            }
            for n in (
                await db.scalars(
                    select(Notification).where(
                        Notification.user_id == user.id, Notification.type == "gift"
                    )
                )
            ).all()
        ],
        "achievements": {
            "showcase": user.achievement_showcase or [],
            "earned": [
                {"code": a.code, "earned_at": _iso(a.earned_at), "seen": a.seen}
                for a in (
                    await db.scalars(
                        select(AchievementGrant).where(
                            AchievementGrant.user_id == user.id
                        )
                    )
                ).all()
            ],
            "progress": (await db.get(AchievementState, user.id)).metrics
            if await db.get(AchievementState, user.id)
            else {},
        },
        "customization": {
            "equipped": user.cosmetics or {},
            "rewards": [
                {"code": g.code, "granted_at": _iso(g.granted_at), "reason": g.reason}
                for g in (
                    await db.scalars(
                        select(RewardGrant).where(RewardGrant.user_id == user.id)
                    )
                ).all()
            ],
            "invite_code": user.invite_code,
            "show_invite_score": user.show_invite_score,
            "has_inviter": user.inviter_id is not None,
        },
        "registration": {
            "rules_version": user.rules_version,
            "rules_accepted_at": _iso(user.rules_accepted_at),
            "age_confirmed_at": _iso(user.age_confirmed_at),
        },
        "media": [
            {
                "id": m.id,
                "path": m.path,
                "poster_path": m.poster_path,
                "kind": m.kind,
                "archived": m.archived,
                "created_at": _iso(m.created_at),
            }
            for m in media
        ],
        "privacy_settings": {
            "mode": privacy_mode(user),
            "profile_visibility": user.profile_visibility,
            "posts_visibility": user.posts_visibility,
            "achievements_visibility": user.achievements_visibility,
            "messages_from": user.messages_from,
            "comments_from": user.comments_from,
            "show_online": user.show_online,
            "read_receipts": user.read_receipts,
            "searchable": user.searchable,
            "discoverable": user.discoverable,
        },
        "profile_fields": [
            {
                "key": f.key,
                "label": BY_KEY[f.key].label,
                "value": f.value,
                "visibility": f.visibility,
            }
            for f in fields
        ],
        "posts": [
            {
                "id": p.id,
                "title": p.title,
                "text": p.text,
                "audience": p.audience,
                "community_id": p.community_id,
                "as_community": p.as_community,
                "comments_members_only": p.comments_members_only,
                "reposts_members_only": p.reposts_members_only,
                "repost_of_id": p.repost_of_id,
                "created_at": _iso(p.created_at),
                "local_hour": p.local_hour,
                "local_weekday": p.local_weekday,
            }
            for p in posts
        ],
        "comments": [
            {
                "id": c.id,
                "post_id": c.post_id,
                "text": c.text,
                "created_at": _iso(c.created_at),
            }
            for c in comments
        ],
        "liked_post_ids": list(likes),
        "story_likes": [dict(story_id=i.story_id,created_at=_iso(i.created_at)) for i in await db.scalars(select(StoryLike).where(StoryLike.user_id==user.id))],
        "story_comments": [dict(id=i.id,story_id=i.story_id,text=i.text,created_at=_iso(i.created_at)) for i in await db.scalars(select(StoryComment).where(StoryComment.author_id==user.id))],
        "stories": [
            {
                "id": s.id,
                "caption": s.caption,
                "community_id": s.community_id,
                "audience": s.audience,
                "created_at": _iso(s.created_at),
            }
            for s in stories
        ],
        "messages_sent": [
            {
                "id": m.id,
                "conversation_id": m.conversation_id,
                # секретные чаты: сервер хранит только шифротекст, прочитать его он не может
                "text": m.text if not m.secret_payload else None,
                "end_to_end_encrypted": bool(m.secret_payload),
                "encrypted_payload": m.secret_payload,
                "created_at": _iso(m.created_at),
            }
            for m in messages
        ],
        "following": sorted(names.get(i, "") for i in following),
        "followers": sorted(names.get(i, "") for i in followers),
        "blocked": sorted(names.get(i, "") for i in blocked),
        "personal_notes": [
            {"about": names.get(n.target_id), "alias": n.alias, "note": n.note}
            for n in notes
        ],
        "reminders": [
            {
                "text": r.text,
                "remind_at": _iso(r.remind_at),
                "fired_at": _iso(r.fired_at),
            }
            for r in reminders
        ],
        "moderation_record": [
            {"kind": e.kind, "text": e.text, "created_at": _iso(e.created_at)}
            for e in events
        ],
        "android_push_devices": [
            {
                "id": d.id,
                "provider": "Google FCM",
                "created_at": _iso(d.created_at),
                "updated_at": _iso(d.updated_at),
            }
            for d in android_devices
        ],
        "privacy_requests": [
            {
                "id": r.id,
                "kind": r.kind,
                "details": r.details,
                "contact": r.contact,
                "status": r.status,
                "response": r.response,
                "due_at": _iso(r.due_at),
                "created_at": _iso(r.created_at),
                "extension_reason": r.extension_reason,
            }
            for r in privacy_requests
        ],
        "privacy_request_history": [
            {
                "request_id": e.request_id,
                "status": e.status,
                "message": e.message,
                "created_at": _iso(e.created_at),
            }
            for e in privacy_events
        ],
        "reports_filed_count": len(reports_filed),
        "reports_filed": [
            {
                "id": x.id,
                "target_type": x.target_type,
                "target_id": x.target_id,
                "reason": x.reason,
                "comment": x.comment,
            }
            for x in reports_filed
        ],
    }
