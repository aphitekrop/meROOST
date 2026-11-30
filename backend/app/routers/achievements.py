"""Private journal and an explicitly selected public showcase."""

from typing import Annotated
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from app.deps import DB, CurrentUser, OptionalUser
from app.models import AchievementGrant, GameAchievementGrant, RewardGrant, User
from app.services.achievement_catalog import BY_CODE, CATEGORIES, RARITIES
from app.services.achievements import evaluate, personal_catalog, serialize
from app.services.privacy import can_view_profile, is_blocked, relation

router = APIRouter(prefix="/achievements", tags=["Достижения"])


AchievementCode = Annotated[str, Field(min_length=1, max_length=48)]


class Codes(BaseModel):
    codes: list[AchievementCode] = Field(default_factory=list, max_length=100)


class Showcase(BaseModel):
    codes: list[AchievementCode] = Field(default_factory=list, max_length=3)


@router.get("")
async def journal(db: DB, me: CurrentUser):
    values, grants = await evaluate(db, me, force=True)
    items = personal_catalog(values, grants, reveal=me.role == "admin")
    owned = set(
        (
            await db.scalars(
                select(RewardGrant.code).where(RewardGrant.user_id == me.id)
            )
        ).all()
    )
    from app.services.test_mode import active

    sandbox = active(me)
    if sandbox:
        from app.services.rewards import CATALOG as ALL_REWARDS

        owned = {i["code"] for i in ALL_REWARDS}
    for item in items:
        item["owned_rewards"] = [code for code in item["rewards"] if code in owned]
        item["reward_pending"] = bool(
            item["unlocked"] and any(code not in owned for code in item["rewards"])
        )
        if item["reward_pending"]:
            source = BY_CODE[item["code"]]
            item["current"] = min(values.get(source["metric"], 0), source["target"])
    return dict(
        items=items,
        categories=CATEGORIES,
        rarities=RARITIES,
        showcase=sandbox.state.get("showcase", [])
        if sandbox
        else me.achievement_showcase or [],
        test_mode=bool(sandbox),
        main_total=30,
        main_earned=sum(i["unlocked"] for i in items if not i["secret"]),
        secret_total=sum(i["secret"] for i in items),
        secret_earned=sum(i["unlocked"] for i in items if i["secret"]),
    )


@router.get("/updates")
async def updates(db: DB, me: CurrentUser):
    from app.services.test_mode import active

    if active(me):
        return {"items": []}
    _, grants = await evaluate(db, me)
    return {
        "items": [
            dict(code=code, name=BY_CODE[code]["name"], rarity=BY_CODE[code]["rarity"])
            for code, g in grants.items()
            if not g.seen and code in BY_CODE
        ]
    }


@router.post("/seen")
async def seen(data: Codes, db: DB, me: CurrentUser):
    from app.services.test_mode import active

    if active(me):
        return {"ok": True}
    await db.execute(
        update(AchievementGrant)
        .where(AchievementGrant.user_id == me.id, AchievementGrant.code.in_(data.codes))
        .values(seen=True)
    )
    await db.commit()
    return {"ok": True}


@router.put("/showcase")
async def showcase(data: Showcase, db: DB, me: CurrentUser):
    if len(set(data.codes)) != len(data.codes):
        raise HTTPException(422, "Витрина не должна содержать повторов")
    _, grants = await evaluate(db, me, force=True)
    from app.services import game_achievements

    _, game_grants = await game_achievements.evaluate(db, me)
    if any(
        not (
            (code in grants and code in BY_CODE)
            or (code in game_grants and code in game_achievements.BY_CODE)
        )
        for code in data.codes
    ):
        raise HTTPException(
            403, "В витрину можно добавить только полученные достижения"
        )
    from app.services.test_mode import active, set_value

    if active(me):
        await set_value(db, me, "showcase", data.codes)
        return {"codes": data.codes, "test_mode": True}
    me.achievement_showcase = data.codes or None
    await db.commit()
    return {"codes": data.codes}


@router.get("/profile/{username}")
async def public_showcase(username: str, db: DB, viewer: OptionalUser):
    user = await db.scalar(select(User).where(User.username == username.lower()))
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    if not await can_view_profile(db, viewer, user) or (
        viewer and viewer.id != user.id and await is_blocked(db, viewer.id, user.id)
    ):
        return {"items": []}
    if not (await relation(db, viewer, user)).allows(user.achievements_visibility):
        return {"items": [], "hidden": True}
    from app.services import test_mode

    if viewer and viewer.id == user.id and test_mode.active(viewer):
        from app.services import game_achievements

        selected = test_mode.active(viewer).state.get("showcase", [])
        social = test_mode.grants(list(BY_CODE.values()), viewer)
        games = test_mode.grants(game_achievements.CATALOG, viewer)
        return {
            "items": [
                {**serialize(BY_CODE[c], social[c]), "kind": "activity"}
                if c in BY_CODE
                else game_achievements.item_out(game_achievements.BY_CODE[c], games[c])
                for c in selected
                if c in BY_CODE or c in game_achievements.BY_CODE
            ],
            "test_mode": True,
        }
    codes = user.achievement_showcase or []
    grants = {
        g.code: g
        for g in (
            await db.scalars(
                select(AchievementGrant).where(
                    AchievementGrant.user_id == user.id,
                    AchievementGrant.code.in_(codes),
                )
            )
        ).all()
    }
    from app.services import game_achievements

    game_grants = {
        g.code: g
        for g in (
            await db.scalars(
                select(GameAchievementGrant).where(
                    GameAchievementGrant.user_id == user.id,
                    GameAchievementGrant.code.in_(codes),
                )
            )
        ).all()
    }
    items = []
    for code in codes:
        if code in grants and code in BY_CODE:
            items.append({**serialize(BY_CODE[code], grants[code]), "kind": "activity"})
        elif code in game_grants and code in game_achievements.BY_CODE:
            items.append(
                game_achievements.item_out(
                    game_achievements.BY_CODE[code], game_grants[code]
                )
            )
    return {"items": items}
