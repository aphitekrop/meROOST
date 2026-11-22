"""Карточки наград, приглашения и ручная выдача владельцем сайта."""
import secrets
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from app.deps import DB, CurrentUser, Admin, OptionalUser
from app.models import RewardControl, RewardGrant, User
from app.services.rewards import BY_CODE, inventory, progress

router = APIRouter(prefix="/rewards", tags=["Награды"])


class Selection(BaseModel):
    kind: Literal["frame", "profile", "name", "badge"]
    code: str | None = Field(default=None, max_length=40)


class Visibility(BaseModel):
    show: bool


class GrantIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    code: str = Field(max_length=40)
    reason: str = Field(default="", max_length=500)


@router.get("")
async def mine(db: DB, me: CurrentUser):
    numbers, items = await inventory(db, me)
    # One stable code per account, generated atomically; never rotate during concurrent tabs.
    if not me.invite_code:
        await db.execute(update(User).where(User.id == me.id, User.invite_code.is_(None)).values(invite_code=secrets.token_urlsafe(18)))
        await db.commit()
        await db.refresh(me)
    control = await db.get(RewardControl, 1)
    return dict(items=items, equipped=me.cosmetics or {}, progress=numbers,
                invite_code=me.invite_code, show_invite_score=me.show_invite_score,
                beta_closed=bool(control and control.beta_closed))


@router.put("/selection")
async def choose(data: Selection, db: DB, me: CurrentUser):
    if data.code is not None:
        _, items = await inventory(db, me)
        item = next((i for i in items if i["code"] == data.code), None)
        if not item or item["kind"] != data.kind or not item["unlocked"]:
            raise HTTPException(403, "Эта награда пока недоступна")
    selected = dict(me.cosmetics or {})
    if data.code is None:
        selected.pop(data.kind, None)
    else:
        selected[data.kind] = data.code
    me.cosmetics = selected or None
    await db.commit()
    return {"equipped": selected}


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
    if not item or not item.get("manual"):
        raise HTTPException(400, "Эта награда выдаётся автоматически")
    if not data.reason.strip() and not item.get("limited"):
        raise HTTPException(422, "Укажите, за какую помощь выдаётся награда")
    # Both issuance and closure lock the same row, preventing a grant after closure.
    await db.execute(update(RewardControl).where(RewardControl.id == 1).values(id=1))
    control = await db.get(RewardControl, 1)
    if control is None:
        raise HTTPException(503, "Настройки выдачи ещё не готовы")
    if item.get("limited") and control.beta_closed:
        raise HTTPException(409, "Выдача бета-рамки закрыта навсегда")
    user = await db.scalar(select(User).where(User.username == data.username.lower().lstrip("@")))
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    existing = await db.scalar(select(RewardGrant.id).where(RewardGrant.user_id == user.id, RewardGrant.code == data.code))
    if not existing:
        db.add(RewardGrant(user_id=user.id, code=data.code, granted_by=admin.id, reason=data.reason.strip()))
        await db.commit()
    return {"ok": True}


@router.post("/admin/close-beta")
async def close_beta(db: DB, admin: Admin):
    await db.execute(update(RewardControl).where(RewardControl.id == 1).values(beta_closed=True))
    await db.commit()
    return {"beta_closed": True}
