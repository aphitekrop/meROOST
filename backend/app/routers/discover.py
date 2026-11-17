"""Подсказки «Возможно знакомы» (друзья друзей, разрешившие показ)."""
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.deps import DB, CurrentUser
from app.schemas import UserPublic
from app.services.discover import friends_of_friends

router = APIRouter(prefix="/discover", tags=["Возможно знакомы"])


class SuggestionOut(BaseModel):
    user: UserPublic
    mutual_count: int


@router.get("/suggestions", response_model=list[SuggestionOut])
async def suggestions(me: CurrentUser, db: DB, count: Annotated[int, Query(ge=1, le=30)] = 12):
    """Кого вы, возможно, знаете. Показываем только тех, кто сам разрешил это в настройках."""
    return [
        SuggestionOut(user=UserPublic.model_validate(user), mutual_count=mutual)
        for user, mutual in await friends_of_friends(db, me.id, count)
    ]
