"""Casual game results and opt-in social leaderboards. Client-reported scores."""

from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, func
from app.deps import DB, CurrentUser
from app.models import GameResult
from app.services.achievements import insert_for

router = APIRouter(prefix="/games", tags=["Игры"])


class RoundDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: (
        Literal["classic", "snake_wrap", "2048_4096", "mahjong_dragon", "hexa_sprint"]
        | None
    ) = None
    level: Literal["easy", "medium", "hard"] | None = None
    draw: Literal[1, 3] | None = None
    speed: Literal[115, 170, 230] | None = None
    hints: int | None = Field(default=None, ge=0, le=1000000)
    shuffles: int | None = Field(default=None, ge=0, le=1000000)
    hammers: int | None = Field(default=None, ge=0, le=3)
    rerolls: int | None = Field(default=None, ge=0, le=3)


class ResultIn(BaseModel):
    details: RoundDetails | None = None
    run_id: UUID
    game: Literal[
        "mines", "sudoku", "solitaire", "snake", "2048", "water", "mahjong", "hexa"
    ]
    outcome: Literal["won", "lost"]
    moves: int = Field(ge=1, le=1000000)


async def summary(db, user_id):
    row = (
        await db.execute(
            select(
                func.coalesce(func.sum(GameResult.points), 0),
                func.count(),
                func.count().filter(GameResult.outcome == "won"),
            ).where(GameResult.user_id == user_id)
        )
    ).one()
    return dict(score=row[0], played=row[1], wins=row[2], points_per_win=100)


@router.get("/rating")
async def rating(db: DB, me: CurrentUser):
    return await summary(db, me.id)


@router.post("/results")
async def result(data: ResultIn, db: DB, me: CurrentUser):
    from app.services.game_rewards import check_mode

    await check_mode(db, me, data.game, data.details.mode if data.details else None)
    from app.services.test_mode import active
    if active(me):return {**await summary(db,me.id),"test_mode":True}
    run_id = str(data.run_id)
    from app.models import ChessMatch
    if await db.get(ChessMatch, run_id) is not None:
        raise HTTPException(409, "Результаты шахмат сохраняются только сервером")
    existing = await db.get(GameResult, (me.id, run_id))
    if existing and (existing.game != data.game or existing.outcome != data.outcome):
        raise HTTPException(409, "Результат этой партии уже записан")
    await db.execute(
        insert_for(db, GameResult)
        .values(
            user_id=me.id,
            run_id=run_id,
            game=data.game,
            outcome=data.outcome,
            points=100 if data.outcome == "won" else 0,
            details=data.details.model_dump(exclude_none=True)
            if data.details
            else None,
        )
        .on_conflict_do_nothing(index_elements=["user_id", "run_id"])
    )
    await db.commit()
    from app.services.game_achievements import evaluate

    await evaluate(db, me)
    return await summary(db, me.id)


# Visibility is independent for the two audiences; absence means no decision yet.
from datetime import datetime, timezone
from typing import Annotated
from fastapi import Query
from sqlalchemy import or_
from app.models import GameVisibility, User, Follow
from app.services.privacy import not_blocked_with
from app.services.contest import contestant


class VisibilityIn(BaseModel):
    audience: Literal["global", "friends"]
    visible: bool


@router.get("/visibility")
async def visibility(db: DB, me: CurrentUser):
    row = await db.get(GameVisibility, me.id)
    return {k: getattr(row, k, None) for k in ("global_visible", "friends_visible")}


@router.put("/visibility")
async def change_visibility(data: VisibilityIn, db: DB, me: CurrentUser):
    key = f"{data.audience}_visible"
    await db.execute(
        insert_for(db, GameVisibility)
        .values(user_id=me.id, **{key: data.visible})
        .on_conflict_do_update(index_elements=["user_id"], set_={key: data.visible})
    )
    await db.commit()
    return await visibility(db, me)


@router.get("/leaderboard")
async def leaderboard(
    db: DB,
    me: CurrentUser,
    audience: Literal["global", "friends"] = "global",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
):
    totals = (
        select(
            GameResult.user_id.label("uid"),
            func.sum(GameResult.points).label("score"),
            func.count().label("played"),
            func.count().filter(GameResult.outcome == "won").label("wins"),
        )
        .group_by(GameResult.user_id)
        .subquery()
    )
    score = func.coalesce(totals.c.score, 0)
    wins = func.coalesce(totals.c.wins, 0)
    stmt = (
        select(
            User.id.label("uid"),
            score.label("score"),
            wins.label("wins"),
            func.coalesce(totals.c.played, 0).label("played"),
        )
        .join(GameVisibility, GameVisibility.user_id == User.id)
        .outerjoin(totals, totals.c.uid == User.id)
        .where(
            getattr(GameVisibility, f"{audience}_visible").is_(True),
            or_(
                User.banned_until.is_(None),
                User.banned_until <= datetime.now(timezone.utc),
            ),
            not_blocked_with(me.id, User.id),
        )
    )
    if audience == "friends":
        follows = select(Follow.followee_id).where(Follow.follower_id == me.id)
        followers = select(Follow.follower_id).where(Follow.followee_id == me.id)
        stmt = stmt.where(
            or_(User.id == me.id, User.id.in_(follows) & User.id.in_(followers))
        )
    eligible = stmt.subquery()
    ranked = select(
        eligible,
        func.row_number()
        .over(
            order_by=(
                eligible.c.score.desc(),
                eligible.c.wins.desc(),
                eligible.c.uid.asc(),
            )
        )
        .label("place"),
    ).subquery()
    total = await db.scalar(select(func.count()).select_from(ranked))
    rows = (
        await db.execute(
            select(User, ranked.c.place, ranked.c.score, ranked.c.wins, ranked.c.played)
            .join(ranked, ranked.c.uid == User.id)
            .order_by(ranked.c.place)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    own = (
        (await db.execute(select(ranked).where(ranked.c.uid == me.id)))
        .mappings()
        .first()
    )
    from app.models import GameLoadout, GameAchievementGrant
    from app.services.game_achievements import CATALOG

    reward_titles = {
        i["reward"]["code"]: (i["code"], i["reward"]["name"])
        for i in CATALOG
        if i["reward"]["kind"] == "title"
    }
    ids = [u.id for u, *_ in rows]
    loadouts = {
        r.user_id: r.choices
        for r in (
            await db.scalars(select(GameLoadout).where(GameLoadout.user_id.in_(ids)))
        ).all()
    }
    grants = set(
        (
            await db.execute(
                select(GameAchievementGrant.user_id, GameAchievementGrant.code).where(
                    GameAchievementGrant.user_id.in_(ids)
                )
            )
        ).all()
    )

    def player(u):
        choice = loadouts.get(u.id, {}).get("title")
        title = reward_titles.get(choice)
        return {
            **contestant(u),
            "game_title": title[1] if title and (u.id, title[0]) in grants else None,
        }

    return dict(
        items=[
            dict(
                user=player(u),
                place=p,
                score=s,
                wins=w,
                played=n,
                is_me=u.id == me.id,
            )
            for u, p, s, w, n in rows
        ],
        total=total,
        next_offset=offset + len(rows) if offset + len(rows) < total else None,
        me=dict(own) if own else None,
        other_count=total - (1 if own else 0),
    )


@router.get("/achievements")
async def game_journal(db: DB, me: CurrentUser):
    from app.services.game_achievements import journal

    return await journal(db, me)


class GameRewardChoice(BaseModel):
    slot: str = Field(min_length=1, max_length=64)
    code: str | None = Field(default=None, max_length=64)


@router.get("/rewards")
async def game_rewards(db: DB, me: CurrentUser):
    from app.services.game_achievements import evaluate
    from app.services.game_rewards import collection

    await evaluate(db, me)
    return await collection(db, me)


@router.put("/rewards")
async def select_game_reward(data: GameRewardChoice, db: DB, me: CurrentUser):
    from app.services.game_rewards import choose

    return await choose(db, me, data.slot, data.code)
