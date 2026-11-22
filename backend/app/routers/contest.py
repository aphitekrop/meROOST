from typing import Annotated
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, update
from app.deps import DB, CurrentUser, Admin
from app.models import User, ContestEntry, ContestState, ContestResult, RewardGrant
from app.services import contest
from app.services.achievements import insert_for, invalidate
from app.services.rewards import CATALOG, BY_CODE

router=APIRouter(prefix='/contest',tags=['Конкурс'])

class Participation(BaseModel):
    participate: bool

class Choice(BaseModel):
    codes: list[str]=Field(min_length=2,max_length=5)

class Exclusion(BaseModel):
    username: str=Field(min_length=3,max_length=32)
    exclude: bool
    reason: str=Field(min_length=3,max_length=500)

def prize_sets():
    groups={}
    for item in CATALOG:
        if item.get('set_id') and not item.get('limited') and not item.get('manual'):
            groups.setdefault(item['set_id'],[]).append(item)
    result=[]
    for key,core in groups.items():
        if {p['kind'] for p in core}!={'frame','profile','name'}:
            continue
        parts=[BY_CODE[code] for code in core[0]['set_parts']]
        if any(p.get('limited') for p in parts):
            continue
        result.append(dict(id=key,name=core[0]['set_name'],parts=[dict(code=p['code'],kind=p['kind'],name=p['name'],**({'hue':p['hue']} if p['kind']=='palette' else {})) for p in parts]))
    return result

@router.get('')
async def board(db: DB, me: CurrentUser, offset: Annotated[int,Query(ge=0)]=0, limit: Annotated[int,Query(ge=1,le=100)]=50):
    ended=await contest.finalize(db)
    entry=await db.get(ContestEntry,me.id)
    if ended:
        table=select(ContestResult.user_id.label('uid'),ContestResult.place,ContestResult.units,ContestResult.direct,ContestResult.second).subquery()
        visible=select(table).outerjoin(ContestEntry,ContestEntry.user_id==table.c.uid).where(func.coalesce(ContestEntry.opted_out,False).is_(False)).subquery()
    else:
        table=contest.ranked()
        visible=table
    total=await db.scalar(select(func.count()).select_from(visible))
    rows=(await db.execute(select(User,visible.c.place,visible.c.units,visible.c.direct,visible.c.second).join(visible,User.id==visible.c.uid).order_by(visible.c.place).offset(offset).limit(limit))).all()
    own=(await db.execute(select(visible).where(visible.c.uid==me.id))).mappings().first()
    result=await db.get(ContestResult,me.id) if ended else None
    return dict(deadline=contest.DEADLINE.isoformat(),server_now=contest.now().isoformat(),ended=ended,total=total,
        items=[dict(user=contest.contestant(u),place=p,score=units/2,direct=d,second=s) for u,p,units,d,s in rows],
        next_offset=offset+len(rows) if offset+len(rows)<total else None,
        me=dict(participating=not bool(entry and entry.opted_out),excluded=bool(entry and entry.excluded),reason=entry.reason if entry and entry.excluded else '',place=own['place'] if own else None,score=own['units']/2 if own else 0,choice=result.choice if result else None),
        sets=prize_sets(),prizes=[dict(code=i['code'],kind=i['kind'],name=i['name'],set_id=i.get('set_id')) for i in CATALOG if i['kind'] in ('frame','profile','name') and not i.get('limited') and not i.get('manual')],can_admin=me.role=='admin')

@router.put('/participation')
async def participation(data: Participation, db: DB, me: CurrentUser):
    ended=await contest.finalize(db)
    await db.execute(update(ContestState).where(ContestState.id==1).values(id=1))
    if data.participate and (ended or contest.now()>=contest.DEADLINE):
        raise HTTPException(409,'Конкурс завершён: вернуться в рейтинг уже нельзя')
    await db.execute(insert_for(db,ContestEntry).values(user_id=me.id,opted_out=not data.participate,excluded=False,reason='').on_conflict_do_update(index_elements=['user_id'],set_={'opted_out':not data.participate}))
    await db.commit()
    return {'ok':True}

@router.put('/admin/exclusion')
async def exclusion(data: Exclusion, db: DB, admin: Admin):
    if await contest.finalize(db):
        raise HTTPException(409,'Итоги уже зафиксированы')
    await db.execute(update(ContestState).where(ContestState.id==1).values(id=1))
    if contest.now()>=contest.DEADLINE:
        raise HTTPException(409,'Конкурс завершён')
    user=await db.scalar(select(User).where(User.username==data.username.lower().lstrip('@')))
    if not user:
        raise HTTPException(404,'Пользователь не найден')
    await db.execute(insert_for(db,ContestEntry).values(user_id=user.id,opted_out=False,excluded=data.exclude,reason=data.reason.strip()).on_conflict_do_update(index_elements=['user_id'],set_={'excluded':data.exclude,'reason':data.reason.strip()}))
    await db.commit()
    return {'ok':True}

@router.post('/prize')
async def claim(data: Choice, db: DB, me: CurrentUser):
    if not await contest.finalize(db):
        raise HTTPException(409,'Выбор приза откроется после завершения конкурса')
    await db.execute(update(ContestResult).where(ContestResult.user_id==me.id).values(user_id=me.id))
    winner=await db.get(ContestResult,me.id,populate_existing=True)
    entry=await db.get(ContestEntry,me.id)
    if not winner or winner.place>3 or entry and (entry.opted_out or entry.excluded):
        raise HTTPException(403,'Этот приз доступен только призёру конкурса')
    if winner.choice:
        if sorted(winner.choice)==sorted(data.codes):
            return {'ok':True,'codes':winner.choice}
        raise HTTPException(409,'Приз уже выбран')
    parts=[BY_CODE.get(code) for code in data.codes]
    kinds={'frame','profile','name','badge','palette'} if winner.place==1 else {'frame','name'} if winner.place==3 else {'frame','profile','name'}
    if len(set(data.codes))!=len(data.codes) or len(parts)!=len(kinds) or any(not p or p.get('limited') or p.get('manual') for p in parts) or {p['kind'] for p in parts}!=kinds:
        raise HTTPException(422,'Выберите по одному допустимому предмету каждого типа; limited исключены')
    same_set=len({p.get('set_id') for p in parts})==1 and bool(parts[0].get('set_id'))
    if winner.place==1 and not any(set(data.codes)=={p['code'] for p in s['parts']} for s in prize_sets()):
        raise HTTPException(422,'Первое место: выберите полный набор из пяти предметов')
    if winner.place==2 and same_set:
        raise HTTPException(422,'Второе место: выберите отдельные предметы, не один полный набор')
    winner.choice=data.codes
    for p in parts:
        await db.execute(insert_for(db,RewardGrant).values(user_id=me.id,code=p['code'],granted_by=None,reason=f'Конкурс приглашений: место {winner.place}').on_conflict_do_nothing(index_elements=['user_id','code']))
    await db.commit()
    invalidate(me.id)
    return {'ok':True,'codes':data.codes}
