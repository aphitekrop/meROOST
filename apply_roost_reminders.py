#!/usr/bin/env python3
"""Roost, часть 3: писать в чат можно всегда + напоминания (без ИИ).

Запуск из корня проекта (папка, где лежат backend и frontend):
    python apply_roost_reminders.py

Сначала скрипт проверяет ВСЕ правки в памяти. Если хоть одно место не нашлось
или получился неверный Python-код, ничего не записывается. Повторный запуск
безопасен: уже сделанное пропускается.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "backend" / "app").is_dir() or not (ROOT / "frontend" / "src").is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
texts: dict[Path, str] = {}
crlf: dict[Path, bool] = {}
new_files: dict[Path, str] = {}
report: list[str] = []


# ---------------------------------------------------------------- помощники
def load(rel: str) -> Path:
    p = ROOT / rel
    if p not in texts:
        if not p.exists():
            errors.append(f"нет файла {rel}")
            texts[p], crlf[p] = "", False
        else:
            raw = p.read_bytes().decode("utf-8")
            crlf[p] = "\r\n" in raw
            texts[p] = raw.replace("\r\n", "\n")
    return p


def patch_lines(rel, key, new_lines, *, mode, marker, how="eq"):
    """Находит РОВНО одну строку (по тексту без отступа) и вставляет блок после / до неё или вместо неё."""
    p = load(rel)
    text = texts[p]
    if marker in text:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    lines = text.split("\n")
    if how == "eq":
        hits = [i for i, l in enumerate(lines) if l.strip() == key]
    else:
        hits = [i for i, l in enumerate(lines) if l.strip().startswith(key)]
    if len(hits) != 1:
        errors.append(f"{rel}: строка «{key[:70]}» найдена {len(hits)} раз (нужно ровно 1)")
        return
    i = hits[0]
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    block = [(indent + l) if l else l for l in new_lines]
    if mode == "after":
        lines[i + 1 : i + 1] = block
    elif mode == "before":
        lines[i:i] = block
    else:
        lines[i : i + 1] = block
    texts[p] = "\n".join(lines)
    report.append(f"изменён:   {rel}")


def patch_text(rel, old, new, *, marker):
    p = load(rel)
    text = texts[p]
    if marker in text:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    n = text.count(old)
    if n != 1:
        errors.append(f"{rel}: фрагмент «{old.strip()[:70]}» найден {n} раз (нужно ровно 1)")
        return
    texts[p] = text.replace(old, new)
    report.append(f"изменён:   {rel}")


def append_text(rel, block, *, marker):
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    texts[p] = texts[p].rstrip("\n") + "\n" + block
    report.append(f"изменён:   {rel}")


def need(rel, fragment, hint, *, or_already=None):
    p = load(rel)
    if fragment in texts[p] or (or_already and or_already in texts[p]):
        return
    errors.append(f"{rel}: не найдено «{fragment}». {hint}")


def write_new(rel, content):
    new_files[ROOT / rel] = content.lstrip("\n")
    report.append(f"создан:    {rel}")


# ============================================================ НОВЫЕ ФАЙЛЫ
write_new("backend/app/services/roost_assistant.py", r'''
"""Помощник в чате с Roost: напоминания (пока без ИИ).

Пока обращение в поддержку не открыто, сообщения человека читает только помощник:
понимает команду «/напомни …», остальное отвечает подсказкой. Модераторы эту
переписку не видят. Пока обращение открыто, помощник молчит: иначе тексты
напоминаний попали бы в поддержку (поэтому и срабатывание напоминаний откладывается).

Часовой пояс: браузер присылает сдвиг от UTC в минутах (conversations.roost_utc_offset),
так «завтра в 9:00» означает 9:00 по времени человека. Без базы часовых поясов
(на Windows её нет) этого достаточно.
"""
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import engine
from app.models import Conversation, RoostReminder
from app.services import roost

log = logging.getLogger("uvicorn.error")

MAX_ACTIVE = 20
MAX_TEXT = 500
MAX_AHEAD = timedelta(days=365)

HELP = (
    "Пока я умею ставить напоминания. Напишите, например:\n"
    "/напомни через 30 минут позвонить маме\n"
    "/напомни завтра в 9:00 купить хлеб\n"
    "/напомни в 18:30 тренировка\n"
    "Список напоминаний и их отмена: кнопка ⏰ над полем ввода. "
    "Если нужна помощь людей, нажмите «Позвать поддержку»."
)
TIME_HELP = (
    "Не получилось понять время. Примеры: «/напомни через 30 минут …», "
    "«/напомни завтра в 9:00 …», «/напомни в 18:30 …»."
)


class ParseError(Exception):
    """Сообщение для человека: что не получилось и как написать правильно."""


_COMMAND = re.compile(r"^\s*/?(?:напомни(?:ть)?|remind)\b[\s:,]*(.*)$", re.I | re.S)

_UNIT_MINUTES = {
    "мин": 1, "минуту": 1, "минуты": 1, "минут": 1, "минутку": 1,
    "час": 60, "часа": 60, "часов": 60, "ч": 60,
    "день": 1440, "дня": 1440, "дней": 1440, "дн": 1440, "сутки": 1440,
    "неделю": 10080, "недели": 10080, "недель": 10080, "нед": 10080,
}
_REL_WORDS = {"полчаса": 30, "час": 60, "минуту": 1, "день": 1440, "неделю": 10080}

_REL = r"через\s+(?:(?P<n>\d{1,4})\s*(?P<unit>[а-яё]+)|(?P<word>полчаса|час|минуту|день|неделю))"
_ABS = (
    r"(?:(?P<day>сегодня|завтра|послезавтра)\s+)?в\s+(?P<h>\d{1,2})"
    r"(?:[:.\-](?P<m>\d{2}))?(?:\s*(?P<part>утра|дня|вечера|ночи))?"
)
_TIME = rf"(?:{_REL}|{_ABS})"
_AT_START = re.compile(rf"^{_TIME}[\s:,\-—]+(?P<text>.+)$", re.I | re.S)
_AT_END = re.compile(rf"^(?P<text>.+?)[\s,]+{_TIME}$", re.I | re.S)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def aware(dt: datetime) -> datetime:
    """SQLite отдаёт время без пояса: считаем его UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_reminder(rest: str, now: datetime, offset_minutes: int) -> tuple[datetime, str]:
    """«через 30 минут позвонить» → (когда в UTC, о чём). Ошибка — ParseError с подсказкой."""
    rest = rest.strip()
    m = _AT_START.match(rest) or _AT_END.match(rest)
    if not m:
        raise ParseError(TIME_HELP)
    text = m.group("text").strip(" \t\r\n:,-—")
    if not text:
        raise ParseError("Напишите, о чём напомнить. Пример: «/напомни через 30 минут позвонить маме».")
    if len(text) > MAX_TEXT:
        raise ParseError(f"Слишком длинно: в напоминании не больше {MAX_TEXT} символов.")

    if m.group("n") or m.group("word"):
        if m.group("n"):
            unit = m.group("unit").lower()
            mult = _UNIT_MINUTES.get(unit)
            if mult is None:
                raise ParseError(f"Не понял единицу времени «{unit}». Пишите: минут, часов, дней или недель.")
            minutes = int(m.group("n")) * mult
        else:
            minutes = _REL_WORDS[m.group("word").lower()]
        if minutes < 1:
            raise ParseError("Время должно быть больше нуля.")
        when = now + timedelta(minutes=minutes)
    else:
        hour = int(m.group("h"))
        minute = int(m.group("m") or 0)
        part = (m.group("part") or "").lower()
        if part in ("вечера", "дня") and hour < 12:
            hour += 12
        elif part == "ночи" and hour == 12:
            hour = 0
        if hour > 23 or minute > 59:
            raise ParseError(TIME_HELP)
        local_now = now + timedelta(minutes=offset_minutes)
        day = (m.group("day") or "").lower()
        local = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        local += timedelta(days={"завтра": 1, "послезавтра": 2}.get(day, 0))
        if local <= local_now:
            if day == "сегодня":
                raise ParseError("Это время уже прошло. Укажите время в будущем.")
            if not day:
                local += timedelta(days=1)
        when = local - timedelta(minutes=offset_minutes)

    if when - now > MAX_AHEAD:
        raise ParseError("Напоминание можно поставить не дальше чем на год вперёд.")
    return when, text


def describe(when: datetime, now: datetime, offset: int | None) -> str:
    """«сегодня в 18:30» / «завтра в 9:00» / «25.12 в 10:00» по времени человека."""
    off = offset or 0
    local, local_now = when + timedelta(minutes=off), now + timedelta(minutes=off)
    if local.date() == local_now.date():
        day = "сегодня"
    elif local.date() == (local_now + timedelta(days=1)).date():
        day = "завтра"
    else:
        day = f"{local:%d.%m}"
    result = f"{day} в {local:%H:%M}"
    if offset is None:
        result += " (по UTC: часовой пояс пока не определён)"
    return result


async def check_limit(db: AsyncSession, user_id: int) -> None:
    active = await db.scalar(
        select(func.count())
        .select_from(RoostReminder)
        .where(RoostReminder.user_id == user_id, RoostReminder.fired_at.is_(None))
    )
    if (active or 0) >= MAX_ACTIVE:
        raise ParseError(
            f"Уже стоит {MAX_ACTIVE} напоминаний. Отмените ненужные (кнопка ⏰ над полем ввода)."
        )


async def after_user_message(db: AsyncSession, conversation, me, text: str) -> None:
    """Вызывается после того, как сообщение человека сохранено в чате с Roost."""
    command = _COMMAND.match(text)
    if conversation.support_status == "open":
        if command:
            await roost.send_roost_message(
                db,
                conversation.id,
                "Пока открыто обращение, напоминания приостановлены. Завершите обращение, и я снова смогу их ставить.",
                notify_user_push=False,
            )
        return  # в обращении отвечают люди
    if command is None:
        reply = HELP
    else:
        offset = conversation.roost_utc_offset
        now = now_utc()
        try:
            when, task = parse_reminder(command.group(1), now, offset or 0)
            await check_limit(db, me.id)
        except ParseError as e:
            reply = str(e)
        else:
            db.add(RoostReminder(user_id=me.id, conversation_id=conversation.id, text=task, remind_at=when))
            await db.commit()
            reply = f"Напомню {describe(when, now, offset)}: {task}"
    await roost.send_roost_message(db, conversation.id, reply, notify_user_push=False)


# ---------------------------------------------------------------- рассылка по времени
async def fire_due() -> None:
    """Раздаёт наступившие напоминания. Пока у человека открыто обращение, откладывает."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        now = now_utc()
        due = (
            await db.scalars(
                select(RoostReminder)
                .where(RoostReminder.fired_at.is_(None), RoostReminder.remind_at <= now)
                .order_by(RoostReminder.remind_at)
                .limit(50)
            )
        ).all()
        for reminder in due:
            conversation = await db.get(Conversation, reminder.conversation_id)
            if conversation is not None and conversation.support_status == "open":
                continue  # напоминание не должно попасть в обращение к поддержке
            reminder.fired_at = now  # отмечаем до отправки: лучше пропустить, чем слать бесконечно
            await db.commit()
            if conversation is not None:
                await roost.send_roost_message(db, reminder.conversation_id, f"⏰ {reminder.text}")


async def reminders_loop() -> None:
    """Фоновая задача: раз в 30 секунд проверяет, не пора ли напомнить."""
    while True:
        try:
            await fire_due()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Ошибка при отправке напоминаний")
        await asyncio.sleep(30)
''')

write_new("backend/app/routers/roost.py", r'''
"""Чат с Roost: обращения в поддержку, напоминания и рассылка от Roost."""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.deps import DB, Admin, CurrentUser, Moderator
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
async def open_support(me: CurrentUser, db: DB):
    """Позвать поддержку: с этого момента модераторы видят сообщения в чате с Roost."""
    cid = await svc.open_ticket(db, me.id)
    return (await build_conversations(db, me.id, [cid]))[0]


@router.post("/support/close", response_model=ConversationOut)
async def close_my_support(me: CurrentUser, db: DB):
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
    return [message_out(m) for m in rows]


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
''')

write_new("backend/migrations/versions/20261107_0014_roost_reminders.py", r'''
"""roost reminders

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-07
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("roost_utc_offset", sa.Integer(), nullable=True))
    op.create_table(
        "roost_reminders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("remind_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fired_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"],
            name=op.f("fk_roost_reminders_conversation_id_conversations"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_roost_reminders_user_id_users"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roost_reminders")),
    )
    op.create_index(op.f("ix_roost_reminders_user_id"), "roost_reminders", ["user_id"])
    op.create_index(op.f("ix_roost_reminders_remind_at"), "roost_reminders", ["remind_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_roost_reminders_remind_at"), table_name="roost_reminders")
    op.drop_index(op.f("ix_roost_reminders_user_id"), table_name="roost_reminders")
    op.drop_table("roost_reminders")
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("roost_utc_offset")
''')

write_new("frontend/src/components/messenger/RoostSupport.jsx", r'''
import { useCallback, useEffect, useState } from "react";
import { api } from "../../api.js";
import Modal from "../Modal.jsx";
import { useToast } from "../Toast.jsx";

const SUPPORT_CONFIRM =
  "Позвать поддержку?\n\nМодераторы увидят только сообщения, которые вы напишете в этом чате с этого момента. Остальную переписку с Roost они не видят.";

// Запасной вариант: поле ввода закрыто, пока не открыто обращение (сейчас писать можно всегда)
export function RoostSupportBar({ onChanged }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function call() {
    if (!window.confirm(SUPPORT_CONFIRM)) return;
    setBusy(true);
    try {
      onChanged(await api.supportOpen());
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="chat-blocked support-bar">
      <p className="muted">Здесь Roost рассказывает о новостях сети.</p>
      <button type="button" className="btn btn-primary" disabled={busy} onClick={call}>
        Позвать поддержку
      </button>
    </div>
  );
}

// Над перепиской, пока обращение открыто: честно показываем, кто читает
export function RoostOpenBar({ onChanged }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function finish() {
    setBusy(true);
    try {
      onChanged(await api.supportClose());
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="support-open-bar">
      <p>Вы на связи с поддержкой: модераторы видят сообщения этого обращения.</p>
      <button type="button" className="btn btn-soft btn-sm" disabled={busy} onClick={finish}>
        Завершить
      </button>
    </div>
  );
}

const PRESETS = [
  ["10 минут", 10],
  ["30 минут", 30],
  ["1 час", 60],
  ["3 часа", 180],
  ["Завтра в 9:00", "tomorrow"],
];

function pad(n) {
  return String(n).padStart(2, "0");
}
// Значение для <input type="datetime-local"> в местном времени
function toInput(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
function inMinutes(minutes) {
  return toInput(new Date(Date.now() + minutes * 60000));
}
function tomorrowNine() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  d.setHours(9, 0, 0, 0);
  return toInput(d);
}

function RemindersModal({ onClose }) {
  const toast = useToast();
  const [text, setText] = useState("");
  const [when, setWhen] = useState(() => inMinutes(30));
  const [items, setItems] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.roostReminders().then(setItems).catch(() => setItems([]));
  }, []);
  useEffect(load, [load]);

  async function add(e) {
    e.preventDefault();
    const date = new Date(when);
    if (!text.trim() || Number.isNaN(date.getTime())) return;
    if (date.getTime() <= Date.now()) {
      toast("Выберите время в будущем");
      return;
    }
    setBusy(true);
    try {
      await api.roostAddReminder({ text: text.trim(), remind_at: date.toISOString() });
      setText("");
      toast("Напоминание создано");
      load();
    } catch (err) {
      toast(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function cancel(id) {
    try {
      await api.roostCancelReminder(id);
      load();
    } catch (err) {
      toast(err.message);
    }
  }

  return (
    <Modal title="Напоминания" onClose={onClose}>
      <form className="report-form" onSubmit={add}>
        <label className="field">
          <span className="field-label">О чём напомнить</span>
          <input
            className="input"
            maxLength={500}
            value={text}
            placeholder="Например: позвонить маме"
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <div className="reminder-presets">
          {PRESETS.map(([label, value]) => (
            <button
              key={label}
              type="button"
              className="chip"
              onClick={() => setWhen(value === "tomorrow" ? tomorrowNine() : inMinutes(value))}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="field">
          <span className="field-label">Когда</span>
          <input className="input" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
        </label>
        <button className="btn btn-primary" disabled={busy || !text.trim()}>
          Напомнить
        </button>
      </form>

      <h4 className="reminder-title">Ваши напоминания</h4>
      {items === null && <div className="spinner" />}
      {items?.length === 0 && <p className="muted small">Пока ничего не поставлено.</p>}
      {items?.length > 0 && (
        <ul className="reminder-list">
          {items.map((r) => (
            <li key={r.id}>
              <div>
                <div>{r.text}</div>
                <div className="muted small">
                  {new Date(r.remind_at).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" })}
                </div>
              </div>
              <button type="button" className="btn btn-soft btn-sm" onClick={() => cancel(r.id)}>
                Отменить
              </button>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

// Над полем ввода в чате с Roost, пока обращение не открыто
export function RoostToolbar({ onChanged }) {
  const toast = useToast();
  const [showReminders, setShowReminders] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    // Сдвиг от UTC нужен, чтобы «завтра в 9:00» означало 9:00 по вашему времени
    api.roostTimezone(-new Date().getTimezoneOffset()).catch(() => {});
  }, []);

  async function callSupport() {
    if (!window.confirm(SUPPORT_CONFIRM)) return;
    setBusy(true);
    try {
      onChanged(await api.supportOpen());
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="roost-toolbar">
      <button type="button" className="btn btn-soft btn-sm" onClick={() => setShowReminders(true)}>
        ⏰ Напоминания
      </button>
      <button type="button" className="btn btn-soft btn-sm" disabled={busy} onClick={callSupport}>
        Позвать поддержку
      </button>
      {showReminders && <RemindersModal onClose={() => setShowReminders(false)} />}
    </div>
  );
}
''')

# ======================================================= ПРАВКИ СУЩЕСТВУЮЩИХ
# --- backend/app/models.py: сдвиг часового пояса у чата и таблица напоминаний
need("backend/app/models.py", "support_from_message_id", "Сначала должна быть сделана часть 2 (поддержка).")
patch_lines(
    "backend/app/models.py",
    "support_from_message_id: Mapped[int]",
    ["roost_utc_offset: Mapped[int | None] = mapped_column(Integer, default=None)  # сдвиг от UTC в минутах"],
    mode="after",
    how="start",
    marker="roost_utc_offset",
)
append_text(
    "backend/app/models.py",
    '''

# ---------- Чат с Roost: напоминания ----------


class RoostReminder(Base):
    """Напоминание: в remind_at фоновая задача пришлёт сообщение от Roost в чат человека."""

    __tablename__ = "roost_reminders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(EncryptedText, default="")
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    fired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
''',
    marker="class RoostReminder",
)

# --- приветствие для новых пользователей
patch_text(
    "backend/app/services/roost.py",
    '"о новых обновлениях. Скоро появятся напоминания."',
    '"о новых обновлениях и ставить напоминания: напишите «/напомни через 30 минут …» или нажмите ⏰."',
    marker="ставить напоминания",
)

# --- backend/app/services/messenger.py: в чат с Roost писать можно всегда
need("backend/app/services/messenger.py", "is_roost", "Сначала должна быть сделана часть 2 (поддержка).")
patch_lines(
    "backend/app/services/messenger.py",
    'can_send=(conversation.support_status == "open")',
    ["can_send=True"],
    mode="replace",
    marker="can_send=True",
)

# --- backend/app/routers/messenger.py
need("backend/app/routers/messenger.py", "Сначала нажмите «Позвать поддержку»",
     "Сначала должна быть сделана часть 2 (поддержка).",
     or_already="помощник отвечает вне обращения")
patch_text(
    "backend/app/routers/messenger.py",
    '        if conversation.support_status != "open":\n'
    '            raise HTTPException(status.HTTP_403_FORBIDDEN, "Сначала нажмите «Позвать поддержку»")\n',
    '        # Писать можно всегда: вне обращения отвечает помощник (напоминания), в обращении — люди\n',
    marker="помощник отвечает вне обращения",
) if False else None
# (строка выше нужна для читаемости; рабочая правка ниже, с маркером в самом тексте)
patch_text(
    "backend/app/routers/messenger.py",
    '        if conversation.support_status != "open":\n'
    '            raise HTTPException(status.HTTP_403_FORBIDDEN, "Сначала нажмите «Позвать поддержку»")\n',
    '        # Писать можно всегда: вне обращения помощник отвечает сам, в обращении отвечают люди\n',
    marker="вне обращения помощник отвечает сам",
)
patch_lines(
    "backend/app/routers/messenger.py",
    "from app.services.roost import ROOST_USERNAME, ensure_roost_chat",
    ["from app.services import roost_assistant"],
    mode="after",
    marker="import roost_assistant",
)
patch_lines(
    "backend/app/routers/messenger.py",
    "await _push_message(db, conversation, me, message, [u for u, muted in members if u != me.id and not muted])",
    [
        'if conversation.kind == "roost":',
        "    await roost_assistant.after_user_message(db, conversation, me, text)",
    ],
    mode="after",
    marker="roost_assistant.after_user_message",
)

# --- backend/app/main.py: фоновая рассылка напоминаний
need("backend/app/main.py", "from app.services import roost as roost_service",
     "Сначала должна быть сделана часть 1 (чат Roost).")
patch_lines(
    "backend/app/main.py",
    "from app.services import roost as roost_service",
    ["from app.services import roost_assistant"],
    mode="after",
    marker="import roost_assistant",
)
patch_lines(
    "backend/app/main.py",
    "cleanup = asyncio.create_task(archive_service.archive_loop())",
    ["reminders = asyncio.create_task(roost_assistant.reminders_loop())"],
    mode="after",
    marker="reminders = asyncio.create_task",
)
patch_lines(
    "backend/app/main.py",
    "cleanup.cancel()",
    ["reminders.cancel()"],
    mode="after",
    marker="reminders.cancel()",
)

# --- frontend/src/api.js
patch_lines(
    "frontend/src/api.js",
    'roostBroadcast: (text) => request("/roost/broadcast", { method: "POST", body: { text } }),',
    [
        'roostTimezone: (utc_offset_minutes) => request("/roost/timezone", { method: "PUT", body: { utc_offset_minutes } }),',
        'roostReminders: () => request("/roost/reminders"),',
        'roostAddReminder: (data) => request("/roost/reminders", { method: "POST", body: data }),',
        "roostCancelReminder: (id) => request(`/roost/reminders/${id}`, { method: \"DELETE\" }),",
    ],
    mode="after",
    marker="roostReminders:",
)

# --- frontend/src/components/messenger/ChatView.jsx
patch_lines(
    "frontend/src/components/messenger/ChatView.jsx",
    'import { RoostOpenBar, RoostSupportBar } from "./RoostSupport.jsx";',
    ['import { RoostOpenBar, RoostSupportBar, RoostToolbar } from "./RoostSupport.jsx";'],
    mode="replace",
    marker="RoostToolbar }",
)
patch_lines(
    "frontend/src/components/messenger/ChatView.jsx",
    "<PinnedBar",
    [
        '{conversation.kind === "roost" && conversation.support_status !== "open" && (',
        "  <RoostToolbar onChanged={setConversation} />",
        ")}",
    ],
    mode="before",
    marker="<RoostToolbar",
)

# --- frontend/src/styles.css
CSS_MARK = "/* ---------- Roost: панель помощника ---------- */"
CSS = r'''
/* ---------- Roost: панель помощника ---------- */
.roost-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 14px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
}
.reminder-presets { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 10px; }
.reminder-presets .chip { cursor: pointer; }
.reminder-title { margin: 18px 0 8px; }
.reminder-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.reminder-list li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  background: var(--surface-soft);
  overflow-wrap: anywhere;
}
'''
p_css = load("frontend/src/styles.css")
if CSS_MARK in texts[p_css]:
    report.append("уже есть:  frontend/src/styles.css  (стили панели помощника)")
else:
    texts[p_css] = texts[p_css].rstrip("\n") + "\n" + CSS
    report.append("изменён:   frontend/src/styles.css")

# ============================================================ ПРОВЕРКА И ЗАПИСЬ
for p, content in list(new_files.items()) + list(texts.items()):
    if p.suffix == ".py":
        try:
            compile(content, str(p), "exec")
        except SyntaxError as e:
            errors.append(f"{p.relative_to(ROOT)}: после правки получился неверный Python (строка {e.lineno}): {e.msg}")

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

for p, content in new_files.items():
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content.encode("utf-8"))
for p, content in texts.items():
    out = content.replace("\n", "\r\n") if crlf.get(p) else content
    p.write_bytes(out.encode("utf-8"))

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
print("\nДальше: закройте оба окна и запустите start.bat.")