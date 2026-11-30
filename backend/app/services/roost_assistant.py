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


_COMMAND = re.compile(r"^\s*/?(?:напомни(?:ть)?|remind)\b[\s:,]*(?:мне\s+)?(.*)$", re.I | re.S)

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
        from app.services import roost_ai  # ИИ-ответы (часть 4)

        if await roost_ai.handle(db, conversation, me, text):
            return
        reply = HELP
    else:
        offset = conversation.roost_utc_offset
        now = now_utc()
        if offset is None and me.profile_timezone:
            from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
            try:
                offset = int(now.astimezone(ZoneInfo(me.profile_timezone)).utcoffset().total_seconds() / 60)
            except ZoneInfoNotFoundError:
                pass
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
