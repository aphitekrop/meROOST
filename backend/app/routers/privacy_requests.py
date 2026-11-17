"""Запросы о персональных данных: свой кабинет и отдельный доступ администратора."""
import calendar
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, update

from app.deps import Admin, DB, MessengerUser
from app.models import ErasureReceipt, FileDeletion, PrivacyRequest, PrivacyRequestEvent, utcnow
from app.services import erasure

router = APIRouter(prefix="/privacy", tags=["Запросы о данных"])
Kind = Literal["access", "rectification", "erasure", "restriction", "portability", "objection", "withdrawal", "other"]
State = Literal["new", "in_review", "waiting_user", "completed", "rejected"]
CLOSED = ("completed", "rejected")


def aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def add_months(dt: datetime, months: int) -> datetime:
    year, month0 = divmod(dt.year * 12 + dt.month - 1 + months, 12)
    month = month0 + 1
    return dt.replace(year=year, month=month, day=min(dt.day, calendar.monthrange(year, month)[1]))


class CreateRequest(BaseModel):
    kind: Kind
    details: str = Field(min_length=1, max_length=4000)
    contact: EmailStr | None = None


class RequestReply(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    expected_updated_at: datetime


class UpdateRequest(BaseModel):
    status: State
    response: str = Field(min_length=1, max_length=4000)
    extend_months: Literal[1, 2] | None = None
    extension_reason: str = Field(default="", max_length=2000)
    expected_updated_at: datetime  # защита от перезаписи решения другого администратора


async def output(db, row):
    events = (await db.scalars(select(PrivacyRequestEvent).where(
        PrivacyRequestEvent.request_id == row.id).order_by(PrivacyRequestEvent.id))).all()
    return {"id": row.id, "user_id": row.user_id, "kind": row.kind, "details": row.details,
            "contact": row.contact, "status": row.status, "response": row.response,
            "created_at": aware(row.created_at), "updated_at": aware(row.updated_at),
            "due_at": aware(row.due_at), "extended_at": aware(row.extended_at),
            "extension_reason": row.extension_reason, "closed_at": aware(row.closed_at),
            "overdue": row.status not in CLOSED and aware(row.due_at) < utcnow(),
            "history": [{"status": e.status, "message": e.message, "created_at": aware(e.created_at)} for e in events]}


@router.post("/requests", status_code=201)
async def create(data: CreateRequest, me: MessengerUser, db: DB, response: Response):
    if not data.details.strip():
        raise HTTPException(422, "Опишите запрос")
    # Не ограничиваем число прав: только разумная частота подачи, email-канал остаётся доступным.
    recent = await db.scalar(select(func.count()).select_from(PrivacyRequest).where(
        PrivacyRequest.user_id == me.id, PrivacyRequest.created_at > utcnow().replace(hour=0, minute=0, second=0, microsecond=0)))
    if recent >= 10:
        raise HTTPException(429, "Сегодня уже подано 10 запросов. Дополнения можно направить на Aphitekrop@gmail.com", headers={"Retry-After": "3600"})
    now = utcnow()
    row = PrivacyRequest(id=uuid4().hex, user_id=me.id, kind=data.kind, details=data.details.strip(),
                         contact=str(data.contact or ""), created_at=now, updated_at=now, due_at=add_months(now, 1))
    db.add(row)
    await db.flush()
    db.add(PrivacyRequestEvent(request_id=row.id, status="new", message="Запрос зарегистрирован. Сохраните номер обращения."))
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return await output(db, row)


@router.get("/requests")
async def mine(me: MessengerUser, db: DB, response: Response):
    response.headers["Cache-Control"] = "no-store"
    rows = (await db.scalars(select(PrivacyRequest).where(PrivacyRequest.user_id == me.id)
                            .order_by(PrivacyRequest.created_at.desc()).limit(50))).all()
    return [await output(db, row) for row in rows]


@router.post("/requests/{request_id}/reply")
async def add_information(request_id: str, data: RequestReply, me: MessengerUser, db: DB, response: Response):
    row = await db.scalar(select(PrivacyRequest).where(PrivacyRequest.id == request_id, PrivacyRequest.user_id == me.id))
    if row is None:
        raise HTTPException(404, "Запрос не найден")
    if row.status != "waiting_user" or aware(row.updated_at) != aware(data.expected_updated_at):
        raise HTTPException(409, "Состояние запроса изменилось; обновите список")
    if not data.message.strip():
        raise HTTPException(422, "Введите уточнение")
    changed = await db.execute(update(PrivacyRequest).where(PrivacyRequest.id == row.id,
        PrivacyRequest.updated_at == row.updated_at).values(status="in_review", updated_at=utcnow())
        .execution_options(synchronize_session=False))
    if changed.rowcount != 1:
        await db.rollback()
        raise HTTPException(409, "Запрос уже изменён; обновите список")
    db.add(PrivacyRequestEvent(request_id=row.id, status="in_review", message="Уточнение пользователя: " + data.message.strip()))
    await db.commit()
    await db.refresh(row)
    response.headers["Cache-Control"] = "no-store"
    return await output(db, row)


@router.get("/admin/requests")
async def queue(_: Admin, db: DB, response: Response):
    response.headers["Cache-Control"] = "no-store"
    rows = (await db.scalars(select(PrivacyRequest).order_by(
        PrivacyRequest.closed_at.is_not(None), PrivacyRequest.due_at).limit(100))).all()
    return [await output(db, row) for row in rows]


@router.patch("/admin/requests/{request_id}")
async def update_request(request_id: str, data: UpdateRequest, _: Admin, db: DB, response: Response):
    row = await db.scalar(select(PrivacyRequest).where(PrivacyRequest.id == request_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Запрос не найден")
    if aware(row.updated_at) != aware(data.expected_updated_at):
        raise HTTPException(409, "Запрос уже изменён. Обновите список и проверьте новое состояние")
    if row.status in CLOSED:
        raise HTTPException(409, "Запрос уже завершён; для нового вопроса создаётся новое обращение")
    if data.status == "new" or not data.response.strip():
        raise HTTPException(422, "Укажите новый статус и содержательный ответ")
    now = utcnow()
    values = {"status": data.status, "response": data.response.strip(), "updated_at": now,
              "closed_at": now if data.status in CLOSED else None}
    message = data.response.strip()
    if data.extend_months:
        if data.status in CLOSED or row.extended_at or now > add_months(aware(row.created_at), 1) or not data.extension_reason.strip():
            raise HTTPException(422, "Продление с обоснованием возможно один раз в первый месяц, для незавершённого запроса")
        values.update(extended_at=now, extension_reason=data.extension_reason.strip(),
                      due_at=add_months(aware(row.due_at), data.extend_months))
        message += "\nПродление: " + data.extension_reason.strip()
    changed = await db.execute(update(PrivacyRequest).where(
        PrivacyRequest.id == row.id, PrivacyRequest.updated_at == row.updated_at)
        .values(**values).execution_options(synchronize_session=False))
    if changed.rowcount != 1:
        await db.rollback()
        raise HTTPException(409, "Запрос уже изменён; обновите список")
    db.add(PrivacyRequestEvent(request_id=row.id, status=data.status, message=message))
    await db.commit()
    await db.refresh(row)
    response.headers["Cache-Control"] = "no-store"
    return await output(db, row)


@router.get("/admin/cleanup")
async def cleanup_status(_: Admin, db: DB, response: Response):
    response.headers["Cache-Control"] = "no-store"
    pending = await db.scalar(select(func.count()).select_from(FileDeletion))
    failed = await db.scalar(select(func.count()).select_from(FileDeletion).where(FileDeletion.attempts > 0))
    receipts = (await db.scalars(select(ErasureReceipt).order_by(ErasureReceipt.created_at.desc()).limit(30))).all()
    result = []
    for item in receipts:
        count = await db.scalar(select(func.count()).select_from(FileDeletion).where(FileDeletion.receipt_id == item.id))
        result.append({"id": item.id, "created_at": aware(item.created_at), "pending_files": count})
    return {"pending_files": pending, "failed_files": failed, "receipts": result}


@router.post("/admin/cleanup/retry", status_code=204)
async def retry(_: Admin, db: DB):
    await erasure.drain(db, retry_now=True)
