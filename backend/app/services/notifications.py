"""Уведомления: создание, удаление и доставка в реальном времени.

Порядок работы в обработчике запроса:
    n = await notify(db, user_id=..., actor_id=me.id, type="like", post_id=...)
    await db.commit()
    await deliver(db, n)      # отправить по WebSocket — только после commit
"""
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Block, Notification, Post, User
from app.realtime import manager
from app.schemas import NotificationOut, NotificationPost, UserPublic
from app.services import push
from app.services.privacy import ensure_post_visible, is_blocked
from fastapi import HTTPException

# Какая настройка получателя включает каждый тип уведомлений
TYPE_SETTING = {
    "like": "notify_likes",
    "comment": "notify_comments",
    "reply": "notify_comments",
    "follow": "notify_follows",
    "repost": "notify_reposts",
}

NOTIFICATION_LOAD = (
    selectinload(Notification.actor),
    selectinload(Notification.comment),
    selectinload(Notification.forum),
    selectinload(Notification.post).selectinload(Post.author),
    selectinload(Notification.post).selectinload(Post.media),
    selectinload(Notification.post).selectinload(Post.repost_of).selectinload(Post.media),
)


async def notify(
    db: AsyncSession,
    *,
    user_id: int,
    actor_id: int,
    type: str,
    post_id: int | None = None,
    comment_id: int | None = None,
    forum_id: int | None = None,
    message_id: int | None = None,
) -> Notification | None:
    """Создаёт уведомление — если получатель их не отключил и не заблокировал автора.
    О своих же действиях не уведомляем."""
    if user_id == actor_id:
        return None
    recipient = await db.get(User, user_id)
    if recipient is None or not getattr(recipient, TYPE_SETTING.get(type, ""), True):
        return None
    blocked = await db.scalar(
        select(Block.blocker_id).where(Block.blocker_id == user_id, Block.blocked_id == actor_id)
    )
    if blocked is not None:
        return None
    # Лайкнул → снял → снова лайкнул: не плодим дубли, оставляем одно
    if type in ("like", "follow"):
        await withdraw(db, user_id=user_id, actor_id=actor_id, type=type, post_id=post_id)
    n = Notification(
        user_id=user_id, actor_id=actor_id, type=type, post_id=post_id, comment_id=comment_id,
        forum_id=forum_id, message_id=message_id
    )
    db.add(n)
    await db.flush()
    return n


async def withdraw(
    db: AsyncSession, *, user_id: int, actor_id: int, type: str, post_id: int | None = None
) -> None:
    """Убирает уведомление, если действие отменили (сняли лайк, отписались)."""
    stmt = delete(Notification).where(
        Notification.user_id == user_id,
        Notification.actor_id == actor_id,
        Notification.type == type,
    )
    if post_id is not None:
        stmt = stmt.where(Notification.post_id == post_id)
    await db.execute(stmt)


async def unread_count(db: AsyncSession, user_id: int) -> int:
    viewer = await db.get(User, user_id)
    staff = viewer is not None and viewer.role in ("admin", "moderator")
    count = await db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user_id, Notification.is_read.is_(False),
               True if staff else Notification.type != "support")
    )
    return count or 0


def _snippet(text: str, limit: int = 120) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


async def mention_visible(db, n, viewer) -> bool:
    if n.type == "chess":
        from app.models import ChessMatch
        game = await db.get(ChessMatch, (n.gift_payload or {}).get("id", ""))
        return game is not None and viewer is not None and viewer.id in (game.white_id, game.black_id)
    if n.type == "support":
        return viewer is not None and viewer.role in ("admin", "moderator")
    if n.type != "mention":
        return True
    if viewer is None or await is_blocked(db, viewer.id, n.actor_id):
        return False
    if n.post is not None:
        try:
            await ensure_post_visible(db, viewer, n.post)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return False
        return True
    return n.forum is not None


def anonymous_mention(n: Notification) -> bool:
    return n.type == "mention" and n.forum is not None and n.forum.anonymous and n.message_id is None


def serialize(n: Notification) -> NotificationOut:
    post = None
    if n.post is not None:
        # Для репоста без своего текста показываем оригинал
        source = n.post.repost_of if (n.type != "mention" and n.post.repost_of and not n.post.text) else n.post
        image = source.media[0].url if source.media else None
        post = NotificationPost(id=n.post.id, text=_snippet(source.text), image_url=image)
    achievement = None
    if n.type == "achievement":
        from app.services.achievement_catalog import BY_CODE
        from app.services.game_achievements import BY_CODE as GAME_CODES
        item = BY_CODE.get(n.achievement_code) or GAME_CODES.get(n.achievement_code)
        if item:
            achievement = {k:item[k] for k in ("code","name","category","description","rarity","rewards","secret")}
            achievement["unlocked"] = True
            achievement["kind"] = "game" if n.achievement_code in GAME_CODES else "activity"
    return NotificationOut(
        achievement=achievement,
        chess=n.gift_payload if n.type == "chess" else None,
        gift=n.gift_payload if n.type=="gift" else None,
        id=n.id,
        type=n.type,
        actor=None if anonymous_mention(n) else UserPublic.model_validate(n.actor),
        post=post,
        forum_id=n.forum_id,
        message_id=n.message_id,
        comment_text=_snippet(n.comment.text or ("Стикер" if n.comment.sticker_id else "")) if n.comment else None,
        is_read=n.is_read,
        created_at=n.created_at,
    )


PUSH_TEXT = {
    "mention": "отметил(а) вас",
    "like": "оценил(а) вашу запись",
    "comment": "прокомментировал(а) вашу запись",
    "reply": "ответил(а) на ваш комментарий",
    "follow": "подписался(-ась) на вас",
    "repost": "поделился(-ась) вашей записью",
}


def _push_payload(n: Notification, recipient: User | None) -> dict:
    if n.type == "support":
        return {"title":"Поддержка Roost", "body":"Новое обращение или сообщение. Откройте модерацию.", "url":"/moderation/support", "tag":"support", "event":"support", "preview":False}
    body = PUSH_TEXT.get(n.type, "новое уведомление")
    show_text = bool(recipient and recipient.push_preview)
    if show_text and n.type in ("comment", "reply", "mention") and n.comment is not None:
        body = f"{body}: {push.snippet(n.comment.text or ('Стикер' if n.comment.sticker_id else ''), 100)}"
    elif show_text and n.type in ("like", "repost", "mention") and n.post is not None:
        context = push.snippet(n.post.title or n.post.text, 100)
        if context:
            body = f"{body}: {context}"
    elif show_text and n.forum is not None:
        body = f"{body} в форуме «{push.snippet(n.forum.title, 60)}»"
    url = f"/post/{n.post_id}" if n.post_id else f"/u/{n.actor.username}"
    if n.forum_id:
        url = f"/forums/{n.forum_id}"
    title = "Аноним" if anonymous_mention(n) else n.actor.display_name
    return {"title": title, "body": body, "url": url, "tag": f"n-{n.type}-{n.forum_id or n.post_id or n.actor_id}",
            "event": n.type, "preview": bool(recipient and recipient.push_preview),
            "avatar": None if anonymous_mention(n) else n.actor.avatar_url}


async def deliver(db: AsyncSession, *notifications: Notification | None) -> None:
    """Отправляет уведомления получателям по WebSocket (вызывать после commit)."""
    for n in notifications:
        if n is None:
            continue
        loaded = await db.scalar(
            select(Notification)
            .where(Notification.id == n.id)
            .options(*NOTIFICATION_LOAD)
            .execution_options(populate_existing=True)
        )
        if loaded is None:
            continue
        recipient = await db.get(User, loaded.user_id)
        if not await mention_visible(db, loaded, recipient):
            continue
        await manager.send_to_user(
            loaded.user_id,
            {
                "type": "notification",
                "notification": serialize(loaded).model_dump(mode="json"),
                "unread": await unread_count(db, loaded.user_id),
            },
        )
        # Сайт закрыт — push на телефон
        if loaded.type not in ("gift", "chess"):
            push.send([loaded.user_id], _push_payload(loaded, recipient))


async def cosmetic_gift(db, *, recipient, admin, codes, set_id=None):
    from app.services.rewards import BY_CODE
    labels={'frame':'Рамка','profile':'Фон','name':'Никнейм','badge':'Символ','palette':'Палитра'}
    title=f'Набор «{BY_CODE[codes[0]]["set_name"]}»' if set_id else f'{labels[BY_CODE[codes[0]]["kind"]]} «{BY_CODE[codes[0]]["name"]}»'
    n=Notification(user_id=recipient.id,actor_id=admin.id,type='gift',gift_payload=dict(codes=codes,set_id=set_id,name=title))
    db.add(n)
    await db.flush()
    return n
