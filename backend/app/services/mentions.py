import re

from fastapi import HTTPException
from sqlalchemy import select

from app.models import Community, User
from app.services import notifications
from app.services.privacy import ensure_post_visible, relations

MENTION = re.compile(r"https?://\S+|(?<![\w@./])@((?:c/)?[a-zA-Z0-9_]{3,32})(?![\w@])")
MAX_MENTIONS = 15


def usernames(text):
    return list(dict.fromkeys(match[1].lower() for match in MENTION.finditer(text) if match[1]))[:MAX_MENTIONS]


def allows_mention(recipient, relation):
    return not recipient.is_banned and not relation.blocked and (
        recipient.mentions_from == "everyone"
        or (recipient.mentions_from == "friends" and relation.follower and relation.followed_back)
    )


async def allowed_mentions(db, entries):
    """Resolve handle links using the author’s relationship to the tagged account."""
    requests = [(item_id, author, set(usernames(text))) for item_id, author, text in entries]
    names = set().union(*(names for _, _, names in requests))
    if not names:
        return {}
    users = {user.username: user for user in await db.scalars(select(User).where(User.username.in_(names)))}
    community_names = {"c/" + c.slug for c in await db.scalars(select(Community).where(Community.slug.in_([n[2:] for n in names if n.startswith("c/")])))}
    by_author = {}
    for _, author, handles in requests:
        if handles:
            entry = by_author.setdefault(author.id, (author, set()))
            entry[1].update(users[handle].id for handle in handles if handle in users)
    rules = {author_id: await relations(db, author, targets) for author_id, (author, targets) in by_author.items()}
    return {
        item_id: sorted(handle for handle in handles if handle in community_names or (handle in users
                        and allows_mention(users[handle], rules[author.id][users[handle].id])))
        for item_id, author, handles in requests
    }


async def notify_mentions(db, actor, text, *, post=None, comment_id=None, forum_id=None, message_id=None,
                          excluded=None, previous=""):
    names = set(usernames(text)) - set(usernames(previous))
    if not names:
        return []
    recipients = (await db.scalars(select(User).where(User.username.in_(names)))).all()
    rules = await relations(db, actor, (user.id for user in recipients))
    result = []
    for recipient in recipients:
        rule = rules[recipient.id]
        if recipient.id in (actor.id, excluded) or not allows_mention(recipient, rule):
            continue
        if post is not None:
            try:
                await ensure_post_visible(db, recipient, post)
            except HTTPException as error:
                if error.status_code == 404:
                    continue
                raise
        result.append(await notifications.notify(
            db, user_id=recipient.id, actor_id=actor.id, type="mention", post_id=post.id if post else None,
            comment_id=comment_id, forum_id=forum_id, message_id=message_id,
        ))
    return result
