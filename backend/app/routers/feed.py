from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import DB, CurrentUser
from app.recommendations.service import recommend
from app.schemas import PostPage, RecommendedPage
from app.services.posts import fetch_page, serialize_posts, subscriptions_feed_query

router = APIRouter(prefix="/feed", tags=["Лента"])


@router.get("", response_model=PostPage)
async def get_feed(
    me: CurrentUser,
    db: DB,
    start_from: int | None = None,
    count: Annotated[int, Query(ge=1, le=50)] = 20,
):
    """Лента подписок, по времени: свои посты, посты тех, на кого подписан,
    и посты сообществ, в которых состоишь.

    Первая страница: без start_from. Следующая: start_from = next_from из ответа.
    """
    return await fetch_page(db, subscriptions_feed_query(me.id), start_from, count, me)


@router.get("/recommended", response_model=RecommendedPage)
async def get_recommended(
    me: CurrentUser,
    db: DB,
    start_from: str | None = None,
    count: Annotated[int, Query(ge=1, le=50)] = 20,
):
    """Рекомендации: интересные посты от тех, на кого вы ещё не подписаны.
    Как именно они отбираются — см. app/recommendations/."""
    posts, next_from, reasons = await recommend(db, me, start_from, count)
    items = await serialize_posts(db, posts, me)
    for item in items:
        item.rec_reason = reasons.get(item.id)
    return RecommendedPage(items=items, next_from=next_from)
