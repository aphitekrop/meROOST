"""Чат с Roost: обращения в поддержку, напоминания и рассылка от Roost."""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.deps import DB, Admin, CurrentUser, MessengerUser, Moderator
from app.models import Conversation, ConversationMember, Message, RoostReminder, User
from app.schemas import ConversationOut, MessageOut, UserPublic
from app.services import roost as svc
from app.services import roost_assistant as assistant
from app.services.messenger import MESSAGE_LOAD, build_conversations, message_out
from app.services.ratelimit import per_user

router = APIRouter(prefix="/roost", tags=["Чат с Roost"])


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class SupportTicketOut(BaseModel):
    conversation_id: int
    user: UserPublic | None
    opened_at: datetime | None
    last_user_at: datetime | None
    snippet: str
    messages_count: int


class ReminderIn(BaseModel):
    text: str = Field(min_length=1, max_length=assistant.MAX_TEXT)
    remind_at: datetime


class ReminderOut(BaseModel):
    id: int
    text: str
    remind_at: datetime


class TimezoneIn(BaseModel):
    utc_offset_minutes: int = Field(ge=-840, le=840)


# ---------- Пользователь: поддержка ----------
@router.post("/support/open", response_model=ConversationOut, dependencies=[per_user("new_chat")])
async def open_support(me: MessengerUser, db: DB):
    """Позвать поддержку: с этого момента модераторы видят сообщения в чате с Roost."""
    cid = await svc.open_ticket(db, me.id)
    return (await build_conversations(db, me.id, [cid]))[0]


@router.post("/support/close", response_model=ConversationOut)
async def close_my_support(me: MessengerUser, db: DB):
    """Завершить обращение: модераторы больше не видят этот чат."""
    cid = await svc.ensure_roost_chat(db, me.id)
    await svc.close_ticket(db, cid, by_staff=False)
    return (await build_conversations(db, me.id, [cid]))[0]


# ---------- Пользователь: напоминания ----------
def _reminder_out(r: RoostReminder) -> ReminderOut:
    return ReminderOut(id=r.id, text=r.text, remind_at=assistant.aware(r.remind_at))


@router.put("/timezone", status_code=status.HTTP_204_NO_CONTENT)
async def set_timezone(data: TimezoneIn, me: CurrentUser, db: DB):
    """Сайт сообщает сдвиг времени человека от UTC: нужен, чтобы «завтра в 9:00» было по его времени."""
    cid = await svc.ensure_roost_chat(db, me.id)
    await db.execute(
        update(Conversation).where(Conversation.id == cid).values(roost_utc_offset=data.utc_offset_minutes)
    )
    await db.commit()


@router.get("/timezone")
async def get_timezone(me: CurrentUser, db: DB):
    """Сохранён ли ваш часовой пояс (его никто не запрашивает без вашего согласия)."""
    cid = await svc.ensure_roost_chat(db, me.id)
    offset = await db.scalar(select(Conversation.roost_utc_offset).where(Conversation.id == cid))
    return {"utc_offset_minutes": offset}


@router.delete("/timezone", status_code=status.HTTP_204_NO_CONTENT)
async def delete_timezone(me: CurrentUser, db: DB):
    """Забыть часовой пояс. Напоминания из окна «Напоминания» продолжат работать (там время точное)."""
    cid = await svc.ensure_roost_chat(db, me.id)
    await db.execute(update(Conversation).where(Conversation.id == cid).values(roost_utc_offset=None))
    await db.commit()


@router.get("/reminders", response_model=list[ReminderOut])
async def my_reminders(me: CurrentUser, db: DB):
    rows = await db.scalars(
        select(RoostReminder)
        .where(RoostReminder.user_id == me.id, RoostReminder.fired_at.is_(None))
        .order_by(RoostReminder.remind_at)
    )
    return [_reminder_out(r) for r in rows.all()]


@router.post(
    "/reminders",
    response_model=ReminderOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[per_user("message")],
)
async def add_reminder(data: ReminderIn, me: CurrentUser, db: DB):
    when = assistant.aware(data.remind_at).astimezone(timezone.utc)
    now = assistant.now_utc()
    if when <= now:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Выберите время в будущем")
    if when - now > assistant.MAX_AHEAD:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Не дальше чем на год вперёд")
    try:
        await assistant.check_limit(db, me.id)
    except assistant.ParseError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e))
    cid = await svc.ensure_roost_chat(db, me.id)
    reminder = RoostReminder(user_id=me.id, conversation_id=cid, text=data.text.strip(), remind_at=when)
    db.add(reminder)
    await db.commit()
    await db.refresh(reminder)
    return _reminder_out(reminder)


@router.delete("/reminders/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_reminder(reminder_id: int, me: CurrentUser, db: DB):
    reminder = await db.get(RoostReminder, reminder_id)
    if reminder is None or reminder.user_id != me.id or reminder.fired_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Напоминание не найдено")
    await db.delete(reminder)
    await db.commit()


# ---------- Модераторы ----------
async def _open_ticket_or_404(db: DB, conversation_id: int) -> Conversation:
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.kind != "roost" or conv.support_status != "open":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Обращение не найдено или уже закрыто")
    return conv


@router.get("/support/queue", response_model=list[SupportTicketOut])
async def support_queue(_: Moderator, db: DB):
    roost_id = (await svc.roost_user(db)).id
    convs = (
        await db.scalars(
            select(Conversation)
            .where(Conversation.kind == "roost", Conversation.support_status == "open")
            .order_by(Conversation.support_opened_at)
        )
    ).all()
    out = []
    for conv in convs:
        user_id = await db.scalar(
            select(ConversationMember.user_id).where(
                ConversationMember.conversation_id == conv.id,
                ConversationMember.user_id != roost_id,
            )
        )
        user = await db.get(User, user_id) if user_id else None
        mine = (
            Message.conversation_id == conv.id,
            Message.sender_id != roost_id,
            Message.id > conv.support_from_message_id,
        )
        last = await db.scalar(select(Message).where(*mine).order_by(Message.id.desc()).limit(1))
        count = await db.scalar(select(func.count()).select_from(Message).where(*mine)) or 0
        out.append(
            SupportTicketOut(
                conversation_id=conv.id,
                user=UserPublic.model_validate(user) if user else None,
                opened_at=conv.support_opened_at,
                last_user_at=last.created_at if last else None,
                snippet=(last.text or "")[:200] if last else "",
                messages_count=count,
            )
        )
    return out


@router.get("/support/{conversation_id}/messages", response_model=list[MessageOut])
async def support_messages(conversation_id: int, _: Moderator, db: DB):
    """Только сообщения открытого обращения: всё, что было в чате раньше, модератору не показывается."""
    conv = await _open_ticket_or_404(db, conversation_id)
    rows = (
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id, Message.id > conv.support_from_message_id)
            .options(*MESSAGE_LOAD)
            .order_by(Message.id)
        )
    ).all()
    output = [message_out(m) for m in rows]
    for item in output:
        if item.reply_to and item.reply_to.id <= conv.support_from_message_id:
            item.reply_to = None
    return output


@router.post("/support/{conversation_id}/reply", response_model=MessageOut)
async def support_reply(conversation_id: int, data: TextIn, _: Moderator, db: DB):
    """Ответ уходит в чат от имени Roost (человек видит «Roost», а не имя модератора)."""
    conv = await _open_ticket_or_404(db, conversation_id)
    message = await svc.send_roost_message(db, conv.id, data.text.strip())
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Собеседник не найден")
    return message_out(message)


@router.post("/support/{conversation_id}/close", status_code=status.HTTP_204_NO_CONTENT)
async def support_close(conversation_id: int, _: Moderator, db: DB):
    await _open_ticket_or_404(db, conversation_id)
    await svc.close_ticket(db, conversation_id, by_staff=True)


# ---------- Рассылка (только администратор) ----------
@router.post("/broadcast")
async def broadcast(data: TextIn, _: Admin, db: DB):
    """Сообщение от Roost во все чаты. Отменить нельзя."""
    return {"sent": await svc.broadcast(db, data.text.strip())}


# ---------- ИИ-ответы (часть 4) ----------
from app.services import roost_ai  # noqa: E402


class AiIn(BaseModel):
    enabled: bool
    consent: bool = False  # человек подтвердил согласие в этом запросе


@router.get("/ai")
async def ai_status(me: CurrentUser, db: DB):
    cid = await svc.ensure_roost_chat(db, me.id)
    return roost_ai.status(await db.get(Conversation, cid), await roost_ai.get_settings(db))


@router.put("/ai")
async def ai_set(data: AiIn, me: CurrentUser, db: DB):
    """Включить или выключить ИИ-ответы. Для первого включения нужно согласие."""
    cid = await svc.ensure_roost_chat(db, me.id)
    conv = await db.get(Conversation, cid)
    if data.enabled:
        if not roost_ai.configured():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "ИИ сейчас не подключён")
        values = {"ai_enabled": 1}
        if conv.ai_consent_at is None or (conv.ai_consent_v or 0) < roost_ai.CONSENT_VERSION:
            if not data.consent:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Нужно ваше согласие")
            values["ai_consent_at"] = assistant.now_utc()
            values["ai_consent_v"] = roost_ai.CONSENT_VERSION
    else:
        values = {"ai_enabled": 0}
    await db.execute(update(Conversation).where(Conversation.id == cid).values(**values))
    await db.commit()
    await db.refresh(conv)
    return roost_ai.status(conv, await roost_ai.get_settings(db))


# ---------- Настройки ИИ (только администратор, часть 4б) ----------
class AiAdminIn(BaseModel):
    enabled: bool | None = None
    ai_model: str | None = Field(None, max_length=200)
    user_requests: int | None = Field(None, ge=0, le=1_000_000)
    user_tokens: int | None = Field(None, ge=0, le=1_000_000_000)
    user_usd: float | None = Field(None, ge=0, le=100_000)
    global_requests: int | None = Field(None, ge=0, le=10_000_000)
    global_tokens: int | None = Field(None, ge=0, le=10_000_000_000)
    global_usd: float | None = Field(None, ge=0, le=1_000_000)
    max_answer_tokens: int | None = Field(None, ge=50, le=4000)
    knowledge: str | None = Field(None, max_length=4000)


class AiTestIn(BaseModel):
    ai_model: str = Field("", max_length=200)


@router.get("/ai/admin")
async def ai_admin_get(_: Admin, db: DB):
    return {
        "settings": await roost_ai.get_settings(db),
        "usage": await roost_ai.usage_today(db),
        "key_hint": roost_ai.key_hint(),
    }


@router.put("/ai/admin")
async def ai_admin_put(data: AiAdminIn, _: Admin, db: DB):
    await roost_ai.save_settings(db, data.model_dump(exclude_none=True))
    return await ai_admin_get(_, db)


@router.get("/ai/admin/models")
async def ai_admin_models(_: Admin):
    try:
        return await roost_ai.list_models()
    except Exception:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Не удалось получить список моделей у OpenRouter")


@router.post("/ai/admin/test")
async def ai_admin_test(data: AiTestIn, _: Admin, db: DB):
    s = await roost_ai.get_settings(db)
    return await roost_ai.test_model(data.ai_model.strip() or s["ai_model"], s)
