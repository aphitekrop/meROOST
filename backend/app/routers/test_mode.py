from fastapi import APIRouter
from app.deps import DB, Admin
from app.services import test_mode

router = APIRouter(prefix="/admin/test-mode", tags=["Тестовый режим"])


@router.get("")
async def status(db: DB, me: Admin):
    row = test_mode.active(me)
    return dict(
        active=bool(row), expires_at=row.expires_at.isoformat() if row else None
    )


@router.post("")
async def start(db: DB, me: Admin):
    return await test_mode.create(db, me)


@router.delete("")
async def stop(db: DB, me: Admin):
    row = test_mode.active(me)
    if row:
        await db.delete(row)
        await db.commit()
    return {"active": False}
