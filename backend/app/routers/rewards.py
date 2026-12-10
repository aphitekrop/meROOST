"""Карточки наград, приглашения и ручная выдача владельцем сайта."""

import secrets
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from app.deps import DB, CurrentUser, Admin, OptionalUser
from app.models import RewardControl, RewardGrant, User
from app.services.rewards import (
    ACTIVITY_START,
    BETA_CODES,
    BADGE_COLORS,
    BY_CODE,
    inventory,
    progress,
)

router = APIRouter(prefix="/rewards", tags=["Награды"])


class Selection(BaseModel):
    kind: Literal[
        "frame",
        "profile",
        "name",
        "badge",
        "badge_color",
        "moderator",
        "palette",
        "profile_base",
    ]
    code: str | None = Field(default=None, max_length=40)


class Visibility(BaseModel):
    show: bool


class GrantIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    code: str = Field(max_length=40)
    reason: str = Field(default="", max_length=500)


@router.get("")
async def mine(db: DB, me: CurrentUser):
    numbers, items = await inventory(db, me, force=True)
    from app.services.achievement_catalog import CATALOG as ACHIEVEMENTS

    for item in items:
        source = next(
            (
                a
                for a in ACHIEVEMENTS
                if not a["secret"] and item["code"] in a["rewards"]
            ),
            None,
        )
        if source:
            item["achievement"] = {
                key: source[key] for key in ("code", "name", "description")
            }
    # One stable code per account, generated atomically; never rotate during concurrent tabs.
    from app.services.test_mode import active

    sandbox = active(me)
    if not me.invite_code and not sandbox:
        await db.execute(
            update(User)
            .where(User.id == me.id, User.invite_code.is_(None))
            .values(invite_code=secrets.token_urlsafe(18))
        )
        await db.commit()
        await db.refresh(me)
    control = await db.get(RewardControl, 1)
    from app.services.palettes import selected_palette

    return dict(
        palette=next(
            (
                p["code"]
                for p in items
                if p["kind"] == "palette"
                and p.get("hue")
                == sandbox.state.get("appearance", {}).get("options", {}).get("hue")
            ),
            None,
        )
        if sandbox
        else selected_palette(me),
        items=items,
        equipped=sandbox.state.get("social", {})
        if sandbox
        else me.public_cosmetics or {},
        progress=numbers,
        badge_colors=BADGE_COLORS,
        can_moderator_badge=me.role in ("moderator", "admin"),
        activity_start=ACTIVITY_START.isoformat(),
        invite_code=me.invite_code,
        show_invite_score=me.show_invite_score,
        beta_closed=bool(control and control.beta_closed),
    )


@router.put("/selection")
async def choose(data: Selection, db: DB, me: CurrentUser):
    item = None
    owned = True
    if data.code is not None:
        if data.kind == "profile_base":
            if data.code not in ("sky", "lavender", "mint", "peach", "slate", "rose"):
                raise HTTPException(422, "Неизвестная базовая заливка")
        elif data.kind == "moderator":
            if data.code != "shield" or me.role not in ("moderator", "admin"):
                raise HTTPException(403, "Этот знак доступен только модератору")
        elif data.kind == "badge_color":
            _, items = await inventory(db, me, force=True)
            star = next(i for i in items if i["code"] == "invite_badge")
            if data.code not in BADGE_COLORS or not (
                star["unlocked"] or me.role == "admin"
            ):
                raise HTTPException(403, "Сначала получите звезду")
            owned = star["unlocked"]
        else:
            _, items = await inventory(db, me, force=True)
            item = next((i for i in items if i["code"] == data.code), None)
            if not item or item["kind"] != data.kind:
                raise HTTPException(403, "Эта награда пока недоступна")
            owned = item["unlocked"]
            if not owned and me.role != "admin":
                raise HTTPException(403, "Эта награда пока недоступна")
    from app.services.test_mode import active, set_value

    sandbox = active(me)
    if sandbox:
        selected = dict(sandbox.state.get("social", {}))
        if data.kind == "palette":
            appearance = dict(sandbox.state.get("appearance", me.appearance or {}))
            options = dict(appearance.get("options") or {})
            options["hue"] = item["hue"] if item else 211
            appearance["options"] = options
            await set_value(db, me, "appearance", appearance)
            return dict(equipped=selected, appearance=appearance, test_mode=True)
        if data.code is None:
            selected.pop(data.kind, None)
        else:
            selected[data.kind] = data.code
        await set_value(db, me, "social", selected)
        return {"equipped": selected, "test_mode": True}
    if data.kind == "palette":
        await db.execute(update(User).where(User.id == me.id).values(id=me.id))
        await db.refresh(me)
        appearance = dict(me.appearance or {})
        options = dict(appearance.get("options") or {})
        options["hue"] = item["hue"] if item else 211
        appearance["options"] = options
        me.appearance = appearance
        await db.commit()
        from app.realtime import manager

        await manager.send_to_user(
            me.id,
            dict(type="appearance_updated", theme=me.theme, appearance=appearance),
        )
        return dict(equipped=me.public_cosmetics or {}, appearance=appearance)
    # Preserve selections from another tab; serialize changes before reading JSON.
    await db.execute(update(User).where(User.id == me.id).values(id=me.id))
    await db.refresh(me)
    selected = dict(me.cosmetics or {})
    preview = set(selected.pop("_admin_preview", []))
    preview.discard(data.kind)
    if data.code is None:
        selected.pop(data.kind, None)
    else:
        selected[data.kind] = data.code
        if not owned:
            preview.add(data.kind)
    if preview:
        selected["_admin_preview"] = sorted(preview)
    me.cosmetics = selected or None
    await db.commit()
    return {"equipped": me.public_cosmetics or {}}


@router.put("/visibility")
async def visibility(data: Visibility, db: DB, me: CurrentUser):
    me.show_invite_score = data.show
    await db.commit()
    return {"show": data.show}


@router.get("/profile/{username}")
async def public_score(username: str, db: DB, viewer: OptionalUser):
    user = await db.scalar(select(User).where(User.username == username.lower()))
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    # Never expose names, code or referral chain, even if the total is public.
    if not user.show_invite_score or user.profile_visibility != "everyone":
        return {"score": None}
    return {"score": (await progress(db, user))["score"]}


@router.post("/admin/grant")
async def grant(data: GrantIn, db: DB, admin: Admin):
    item = BY_CODE.get(data.code)
    if not item or item.get("kind") not in {"frame", "profile", "name", "badge", "palette"}:
        raise HTTPException(400, "Неизвестный предмет оформления")
    if not data.reason.strip() and data.code == "helper_3":
        raise HTTPException(422, "Укажите, за какую помощь выдаётся награда")
    # Both issuance and closure lock the same row, preventing a grant after closure.
    await db.execute(update(RewardControl).where(RewardControl.id == 1).values(id=1))
    control = await db.get(RewardControl, 1)
    if control is None:
        raise HTTPException(503, "Настройки выдачи ещё не готовы")
    if data.code in BETA_CODES and control.beta_closed:
        raise HTTPException(409, "Выдача коллекции beta закрыта навсегда")
    user = await db.scalar(
        select(User).where(User.username == data.username.lower().lstrip("@"))
    )
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    from app.services.achievements import insert_for
    from app.services.notifications import cosmetic_gift, deliver

    inserted = await db.execute(
        insert_for(db, RewardGrant)
        .values(
            user_id=user.id,
            code=data.code,
            granted_by=admin.id,
            reason=data.reason.strip(),
        )
        .on_conflict_do_nothing(index_elements=["user_id", "code"])
        .returning(RewardGrant.id)
    )
    notice = (
        await cosmetic_gift(db, recipient=user, admin=admin, codes=[data.code])
        if inserted.scalar_one_or_none() is not None
        else None
    )
    await db.commit()
    await deliver(db, notice)
    from app.services.achievements import invalidate

    invalidate(user.id)
    return {"ok": True}


@router.post("/admin/close-beta")
async def close_beta(db: DB, admin: Admin):
    await db.execute(
        update(RewardControl).where(RewardControl.id == 1).values(beta_closed=True)
    )
    await db.commit()
    return {"beta_closed": True}


class GrantSetIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    set_id: Literal["artist"] = "artist"
    reason: str = Field(default="", max_length=500)


@router.post("/admin/grant-set")
async def grant_set(data: GrantSetIn, db: DB, admin: Admin):
    from app.services.reward_extras import ARTIST_CODES
    from app.services.achievements import insert_for, invalidate

    user = await db.scalar(
        select(User).where(User.username == data.username.lower().lstrip("@"))
    )
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    changed = False
    for code in ARTIST_CODES:
        inserted = await db.execute(
            insert_for(db, RewardGrant)
            .values(
                user_id=user.id,
                code=code,
                granted_by=admin.id,
                reason=data.reason.strip(),
            )
            .on_conflict_do_nothing(index_elements=["user_id", "code"])
            .returning(RewardGrant.id)
        )
        changed = inserted.scalar_one_or_none() is not None or changed
    from app.services.notifications import cosmetic_gift, deliver

    notice = (
        await cosmetic_gift(
            db, recipient=user, admin=admin, codes=list(ARTIST_CODES), set_id="artist"
        )
        if changed
        else None
    )
    await db.commit()
    await deliver(db, notice)
    invalidate(user.id)
    return {"ok": True, "codes": list(ARTIST_CODES)}
