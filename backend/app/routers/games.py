"""Personal casual game score; client-reported results, not a competitive leaderboard."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from app.deps import DB, CurrentUser
from app.models import GameResult
from app.services.achievements import insert_for

router=APIRouter(prefix="/games",tags=["Игры"])

class ResultIn(BaseModel):
    run_id: UUID
    game: Literal["mines","sudoku","solitaire","snake","2048","water"]
    outcome: Literal["won","lost"]
    moves: int=Field(ge=1,le=1000000)

async def summary(db,user_id):
    row=(await db.execute(select(func.coalesce(func.sum(GameResult.points),0),func.count(),func.count().filter(GameResult.outcome=="won")).where(GameResult.user_id==user_id))).one()
    return dict(score=row[0],played=row[1],wins=row[2],points_per_win=100)

@router.get('/rating')
async def rating(db: DB, me: CurrentUser):
    return await summary(db,me.id)

@router.post('/results')
async def result(data: ResultIn, db: DB, me: CurrentUser):
    run_id=str(data.run_id)
    existing=await db.get(GameResult,(me.id,run_id))
    if existing and (existing.game!=data.game or existing.outcome!=data.outcome):
        raise HTTPException(409,"Результат этой партии уже записан")
    await db.execute(insert_for(db,GameResult).values(user_id=me.id,run_id=run_id,game=data.game,
        outcome=data.outcome,points=100 if data.outcome=='won' else 0).on_conflict_do_nothing(index_elements=['user_id','run_id']))
    await db.commit()
    return await summary(db,me.id)
