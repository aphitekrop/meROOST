"""One invitation contest. Integer half-points avoid float ties."""
import asyncio
import logging
from datetime import datetime, timezone
from sqlalchemy import select, func, or_, update
from sqlalchemy.orm import aliased
from app.models import User, ContestEntry, ContestState, ContestResult

DEADLINE = datetime(2026,12,6,21,0,tzinfo=timezone.utc)  # 07.12 00:00 Moscow

def now():
    return datetime.now(timezone.utc)

def ranked(at=None):
    at=at or now()
    cutoff=min(at,DEADLINE)
    child=aliased(User)
    parent=aliased(User)
    valid=(child.created_at<DEADLINE,child.created_at<=cutoff,or_(child.banned_until.is_(None),child.banned_until<=at))
    direct=select(child.inviter_id.label('uid'),func.count().label('n'),func.min(child.created_at).label('first')).where(child.inviter_id.is_not(None),*valid).group_by(child.inviter_id).subquery()
    second=select(parent.inviter_id.label('uid'),func.count().label('n')).select_from(child).join(parent,child.inviter_id==parent.id).where(parent.inviter_id.is_not(None),*valid,or_(parent.banned_until.is_(None),parent.banned_until<=at)).group_by(parent.inviter_id).subquery()
    d=func.coalesce(direct.c.n,0)
    s=func.coalesce(second.c.n,0)
    units=d*2+s
    stmt=select(User.id.label('uid'),d.label('direct'),s.label('second'),units.label('units'),func.row_number().over(order_by=(units.desc(),d.desc(),direct.c.first.asc(),User.created_at.asc(),User.id.asc())).label('place')).outerjoin(direct,direct.c.uid==User.id).outerjoin(second,second.c.uid==User.id).outerjoin(ContestEntry,ContestEntry.user_id==User.id).where(units>0,func.coalesce(ContestEntry.opted_out,False).is_(False),func.coalesce(ContestEntry.excluded,False).is_(False),or_(User.banned_until.is_(None),User.banned_until<=at))
    return stmt.subquery()

async def finalize(db):
    if now()<DEADLINE:
        return False
    # Serialize freeze, opt-out and admin changes on the same row.
    await db.execute(update(ContestState).where(ContestState.id==1).values(id=1))
    state=await db.get(ContestState,1,populate_existing=True)
    if state and not state.finalized:
        table=ranked(DEADLINE)
        rows=(await db.execute(select(table))).mappings().all()
        for r in rows:
            db.add(ContestResult(user_id=r['uid'],place=r['place'],units=r['units'],direct=r['direct'],second=r['second']))
        state.finalized=True
        await db.commit()
    return True

async def freeze_loop():
    from app.db import SessionLocal
    while True:
        try:
            async with SessionLocal() as db:
                if await finalize(db):
                    return
        except Exception:
            logging.getLogger('uvicorn.error').exception('Не удалось зафиксировать итоги конкурса')
        await asyncio.sleep(15)

def contestant(user):
    return dict(id=user.id,username=user.username,display_name=user.display_name,avatar_url=user.avatar_url,cosmetics=user.public_cosmetics or {})
