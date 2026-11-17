"""Экспорт и применение доверенного журнала удаления после восстановления копии.

Файл содержит только номер квитанции, внутренний id и время создания аккаунта.
Совпадение id без совпадения времени создания недостаточно для удаления.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.db import SessionLocal
from app.models import ErasureReceipt, User
from app.services import erasure, storage


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    account_id: int = Field(gt=0)
    account_created_at: datetime
    created_at: datetime


def aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


async def export_ledger(filename):
    target = Path(filename).resolve()
    repo = Path(__file__).resolve().parents[3]
    public_roots = (storage.media_root().resolve(), repo / "frontend/public", repo / "frontend/dist")
    if any(target.is_relative_to(root.resolve()) for root in public_roots):
        raise ValueError("Журнал нельзя сохранять в публичное хранилище")
    async with SessionLocal() as db:
        rows = (await db.scalars(select(ErasureReceipt).order_by(ErasureReceipt.created_at))).all()
        records = [Record(id=r.id, account_id=r.account_id,
                          account_created_at=aware(r.account_created_at), created_at=aware(r.created_at)).model_dump(mode="json") for r in rows]
    # Новый файл: существующий журнал не перезаписывается случайно. На Unix — права 600.
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    return len(records)


async def replay_ledger(filename, *, apply=False):
    path = Path(filename)
    if path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("Журнал превышает 10 МиБ; разделите его на доверенные части")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Ожидается список записей")
    rows = [Record.model_validate(item) for item in raw]
    matched = skipped = conflicts = 0
    for item in rows:
        async with SessionLocal() as db:
            user = await db.get(User, item.account_id)
            if user is None:
                skipped += 1
                continue
            if aware(user.created_at) != aware(item.account_created_at):
                conflicts += 1
                continue
            matched += 1
            if apply:
                receipt = await db.get(ErasureReceipt, item.id)
                if receipt and (receipt.account_id != item.account_id or aware(receipt.account_created_at) != aware(item.account_created_at)):
                    raise ValueError("Конфликт квитанции; применение остановлено")
                if receipt is None:
                    receipt = ErasureReceipt(**item.model_dump())
                    db.add(receipt)
                await erasure.erase_user(db, user, receipt)
                await erasure.drain(db)
    return {"matched": matched, "already_absent": skipped, "identity_mismatch": conflicts, "applied": apply}
