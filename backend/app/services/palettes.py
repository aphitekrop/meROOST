from fastapi import HTTPException
from sqlalchemy import select
from app.models import RewardGrant
from app.services.reward_extras import PALETTES


def selected_palette(user):
    hue=(user.appearance or {}).get('options',{}).get('hue',211)
    return next((p['code'] for p in PALETTES if p['hue']==hue),None)


async def validate_hue(db,user,appearance):
    if not appearance or 'hue' not in appearance.get('options',{}):
        return
    hue=appearance['options']['hue']
    if isinstance(hue,bool) or not isinstance(hue,(int,float)):
        raise HTTPException(422,'Некорректный оттенок')
    if 180<=hue<=245:
        return
    palette=next((p for p in PALETTES if p['hue']==hue),None)
    if palette is None:
        raise HTTPException(422,'Этот оттенок не входит в палитру')
    if user.role=='admin':
        return
    owned=await db.scalar(select(RewardGrant.id).where(RewardGrant.user_id==user.id,RewardGrant.code==palette['code']))
    if not owned:
        from app.services.achievements import evaluate
        await evaluate(db,user,force=True)
        owned=await db.scalar(select(RewardGrant.id).where(RewardGrant.user_id==user.id,RewardGrant.code==palette['code']))
    if not owned:
        raise HTTPException(403,'Этот цвет ещё не открыт. Посмотрите достижения')
