#!/usr/bin/env python3
"""Roost, часть 2: поддержка по обращению + рассылка от Roost.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python apply_roost_support.py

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
texts: dict[Path, str] = {}      # новое содержимое существующих файлов
crlf: dict[Path, bool] = {}      # в каком стиле строк был файл
new_files: dict[Path, str] = {}  # файлы, которые создаём или перезаписываем целиком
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


def need(rel, fragment, hint, *, or_already=None):
    """Проверка, что часть 1 на месте (или что эта правка уже была сделана раньше)."""
    p = load(rel)
    if fragment in texts[p] or (or_already and or_already in texts[p]):
        return
    errors.append(f"{rel}: не найдено «{fragment}». {hint}")


def write_new(rel, content):
    new_files[ROOT / rel] = content.lstrip("\n")
    report.append(f"создан:    {rel}")


# ============================================================ НОВЫЕ ФАЙЛЫ
write_new("backend/app/services/roost.py", r'''
"""Чат с Roost: служебный пользователь, личный чат с ним и обращения в поддержку.

Roost — обычная запись в таблице users (войти нельзя: пароля нет), поэтому
чат с ним — обычный диалог kind="roost" с двумя участниками.

Приватность: по умолчанию переписку в чате с Roost не видит никто, кроме самого
человека. Когда он зовёт поддержку, открывается «обращение»: модераторы видят
только сообщения, написанные после этого (id больше support_from_message_id),
и только пока обращение открыто.
"""
import logging

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import engine
from app.models import Conversation, ConversationMember, Message, User, utcnow
from app.realtime import manager
from app.services import push
from app.services.messenger import MESSAGE_LOAD, message_out, notify_changed

log = logging.getLogger("uvicorn.error")

ROOST_USERNAME = "roost"
# На такой адрес нельзя получить код, поэтому зарегистрироваться «под Roost» невозможно
ROOST_EMAIL = "roost@roost.invalid"
ROOST_AVATAR = "/icons/icon-192.png"
WELCOME = (
    "Привет! Я Roost, служебный помощник сети. Здесь вы будете узнавать "
    "о новых обновлениях. Скоро появятся напоминания."
)
SUPPORT_OPENED = (
    "Вы на связи с поддержкой. Опишите вопрос: модераторы увидят сообщения, "
    "написанные с этого момента, и ответят прямо здесь."
)
SUPPORT_CLOSED_BY_USER = "Обращение завершено. Если понадобится помощь, позовите поддержку снова."
SUPPORT_CLOSED_BY_STAFF = "Обращение закрыто. Если останутся вопросы, позовите поддержку снова."


def roost_key(user_id: int) -> str:
    return f"roost:{user_id}"


async def roost_user(db: AsyncSession) -> User:
    """Служебный пользователь Roost (создаётся при первом обращении)."""
    user = await db.scalar(select(User).where(User.email == ROOST_EMAIL))
    if user is not None:
        return user
    if await db.scalar(select(User.id).where(User.username == ROOST_USERNAME)):
        raise RuntimeError("Имя «roost» уже занято обычным пользователем")
    user = User(
        username=ROOST_USERNAME,
        email=ROOST_EMAIL,
        password_hash="",
        display_name="Roost",
        bio="Официальный помощник сети.",
        avatar_url=ROOST_AVATAR,
        email_verified=True,
        searchable=False,
        show_online=False,
        read_receipts=False,
        messages_from="nobody",
        comments_from="nobody",
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:  # два запроса создали Roost одновременно
        await db.rollback()
        return await db.scalar(select(User).where(User.email == ROOST_EMAIL))
    await db.refresh(user)
    return user


async def ensure_roost_chat(db: AsyncSession, user_id: int) -> int:
    """Личный чат пользователя с Roost: создаётся один раз, с приветствием. Возвращает id диалога."""
    key = roost_key(user_id)
    cid = await db.scalar(select(Conversation.id).where(Conversation.direct_key == key))
    if cid is not None:
        return cid
    roost = await roost_user(db)
    roost_id = roost.id
    conversation = Conversation(kind="roost", direct_key=key, last_message_at=utcnow())
    db.add(conversation)
    try:
        await db.flush()
        cid = conversation.id
        db.add_all(
            [
                ConversationMember(conversation_id=cid, user_id=user_id, role="member"),
                ConversationMember(conversation_id=cid, user_id=roost_id, role="owner"),
            ]
        )
        db.add(Message(conversation_id=cid, sender_id=roost_id, text=WELCOME))
        await db.commit()
        return cid
    except IntegrityError:  # чат создали в ту же секунду
        await db.rollback()
        return await db.scalar(select(Conversation.id).where(Conversation.direct_key == key))


async def ensure_roost_for_all() -> None:
    """При запуске сервера: чат с Roost для всех существующих аккаунтов (повтор ничего не дублирует)."""
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db:
            roost = await roost_user(db)
            roost_id = roost.id
            ids = (await db.scalars(select(User.id).where(User.id != roost_id))).all()
            for uid in ids:
                await ensure_roost_chat(db, uid)
    except Exception:
        log.exception("Не удалось создать чаты с Roost")


# ---------------------------------------------------------------- сообщения
async def _chat_user_id(db: AsyncSession, conversation_id: int, roost_id: int) -> int | None:
    return await db.scalar(
        select(ConversationMember.user_id).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id != roost_id,
        )
    )


async def send_roost_message(
    db: AsyncSession, conversation_id: int, text: str, *, notify_user_push: bool = True
) -> Message | None:
    """Сообщение от имени Roost: сохраняем, доставляем по WebSocket и, если сайт закрыт, push-ом."""
    roost_id = (await roost_user(db)).id
    user_id = await _chat_user_id(db, conversation_id, roost_id)
    if user_id is None:
        return None
    message = Message(conversation_id=conversation_id, sender_id=roost_id, text=text)
    db.add(message)
    await db.flush()
    message_id = message.id
    await db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(last_message_at=message.created_at or utcnow())
    )
    await db.commit()
    message = await db.scalar(
        select(Message)
        .where(Message.id == message_id)
        .options(*MESSAGE_LOAD)
        .execution_options(populate_existing=True)
    )
    muted = bool(
        await db.scalar(
            select(ConversationMember.muted).where(
                ConversationMember.conversation_id == conversation_id,
                ConversationMember.user_id == user_id,
            )
        )
    )
    await manager.send_to_user(
        user_id,
        {"type": "message", "message": message_out(message).model_dump(mode="json"), "muted": muted},
    )
    if notify_user_push and not muted:
        show_text = await db.scalar(select(User.push_preview).where(User.id == user_id))
        payload = {"url": f"/messages/{conversation_id}", "tag": f"conv-{conversation_id}"}
        if show_text:
            payload.update(title="Roost", body=push.snippet(text))
        else:
            payload.update(title="Новое сообщение", body="Откройте, чтобы прочитать")
        push.send([user_id], payload)
    return message


# ---------------------------------------------------------------- поддержка
async def staff_ids(db: AsyncSession) -> list[int]:
    rows = await db.scalars(select(User.id).where(User.role.in_(("moderator", "admin"))))
    return list(rows.all())


async def open_ticket(db: AsyncSession, user_id: int) -> int:
    """Человек зовёт поддержку. Всё, что было в чате раньше, модераторам не видно."""
    cid = await ensure_roost_chat(db, user_id)
    conv = await db.get(Conversation, cid)
    if conv.support_status == "open":
        return cid
    last_id = await db.scalar(select(func.max(Message.id)).where(Message.conversation_id == cid)) or 0
    conv.support_status = "open"
    conv.support_opened_at = utcnow()
    conv.support_from_message_id = last_id
    await db.commit()
    await send_roost_message(db, cid, SUPPORT_OPENED, notify_user_push=False)
    await notify_changed([user_id], cid)
    push.send(
        await staff_ids(db),
        {
            "title": "Новое обращение в поддержку",
            "body": "Откройте «Модерация → Поддержка»",
            "url": "/moderation/support",
            "tag": "support",
        },
    )
    return cid


async def close_ticket(db: AsyncSession, conversation_id: int, *, by_staff: bool) -> bool:
    """Закрыть обращение. После этого модераторы переписку не видят."""
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.kind != "roost" or conv.support_status != "open":
        return False
    conv.support_status = "closed"
    await db.commit()
    text = SUPPORT_CLOSED_BY_STAFF if by_staff else SUPPORT_CLOSED_BY_USER
    await send_roost_message(db, conversation_id, text, notify_user_push=by_staff)
    roost_id = (await roost_user(db)).id
    user_id = await _chat_user_id(db, conversation_id, roost_id)
    if user_id is not None:
        await notify_changed([user_id], conversation_id)
    return True


async def broadcast(db: AsyncSession, text: str) -> int:
    """Сообщение от Roost всем пользователям. Возвращает, скольким отправлено."""
    roost_id = (await roost_user(db)).id
    ids = (await db.scalars(select(User.id).where(User.id != roost_id))).all()
    for uid in list(ids):
        cid = await ensure_roost_chat(db, uid)
        await send_roost_message(db, cid, text)
    return len(ids)
''')

write_new("backend/app/routers/roost.py", r'''
"""Чат с Roost: обращения в поддержку (пользователь и модераторы) и рассылка от Roost."""
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.deps import DB, Admin, CurrentUser, Moderator
from app.models import Conversation, ConversationMember, Message, User
from app.schemas import ConversationOut, MessageOut, UserPublic
from app.services import roost as svc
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


# ---------- Пользователь ----------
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

write_new("backend/migrations/versions/20261107_0013_roost_support.py", r'''
"""roost support

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-07
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("support_status", sa.String(length=16), server_default="closed", nullable=False),
    )
    op.add_column(
        "conversations",
        sa.Column("support_opened_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column("support_from_message_id", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("support_from_message_id")
        batch.drop_column("support_opened_at")
        batch.drop_column("support_status")
''')

write_new("frontend/src/components/messenger/RoostSupport.jsx", r'''
import { useState } from "react";
import { api } from "../../api.js";
import { useToast } from "../Toast.jsx";

// Вместо поля ввода в чате с Roost, пока обращение не открыто
export function RoostSupportBar({ onChanged }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function call() {
    const ok = window.confirm(
      "Позвать поддержку?\n\nМодераторы увидят только сообщения, которые вы напишете в этом чате с этого момента. Остальную переписку с Roost они не видят."
    );
    if (!ok) return;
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
      <p className="muted">
        Здесь Roost рассказывает о новостях сети. Писать сюда можно, только когда вы зовёте поддержку.
      </p>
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
''')

write_new("frontend/src/components/SupportSection.jsx", r'''
import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import Avatar from "./Avatar.jsx";
import { useToast } from "./Toast.jsx";
import { timeAgo } from "../utils.js";

// Вкладка «Поддержка» в модерации: открытые обращения, ответы от имени Roost и рассылка.
// Модератор видит только сообщения открытого обращения, а не всю переписку человека с Roost.

function Thread({ ticket, onChanged }) {
  const toast = useToast();
  const id = ticket.conversation_id;
  const [messages, setMessages] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.supportMessages(id).then(setMessages).catch(() => {});
  }, [id]);

  useEffect(() => {
    setMessages(null);
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [load]);

  async function reply(e) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    try {
      await api.supportReply(id, text.trim());
      setText("");
      load();
      onChanged();
    } catch (err) {
      toast(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function closeTicket() {
    setBusy(true);
    try {
      await api.supportCloseTicket(id);
      toast("Обращение закрыто");
      onChanged();
    } catch (err) {
      toast(err.message);
      setBusy(false);
    }
  }

  return (
    <section className="card card-pad">
      <h3>
        {ticket.user ? `${ticket.user.display_name} (@${ticket.user.username})` : "Обращение"}
      </h3>
      {messages === null && <div className="spinner" />}
      <div className="support-thread">
        {messages?.map((m) => {
          const fromUser = ticket.user && m.sender_id === ticket.user.id;
          return (
            <div key={m.id} className={`support-msg ${fromUser ? "" : "from-roost"}`}>
              <span className="meta">
                {fromUser ? ticket.user.display_name : "Roost"} · {timeAgo(m.created_at)}
              </span>
              <span>{m.text}</span>
            </div>
          );
        })}
      </div>
      <form className="support-form" onSubmit={reply}>
        <textarea
          className="input"
          rows={3}
          maxLength={4000}
          placeholder="Ответ от имени Roost"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="row-gap">
          <button className="btn btn-primary" disabled={busy || !text.trim()}>
            Ответить
          </button>
          <button type="button" className="btn btn-soft" disabled={busy} onClick={closeTicket}>
            Закрыть обращение
          </button>
        </div>
      </form>
    </section>
  );
}

function BroadcastPanel() {
  const toast = useToast();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  async function send(e) {
    e.preventDefault();
    if (!text.trim()) return;
    if (!window.confirm("Отправить это сообщение ВСЕМ пользователям от имени Roost? Отменить будет нельзя.")) return;
    setBusy(true);
    try {
      const r = await api.roostBroadcast(text.trim());
      setText("");
      toast(`Отправлено: ${r.sent}`);
    } catch (err) {
      toast(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card card-pad">
      <h3>Рассылка от Roost</h3>
      <p className="muted small">Сообщение придёт в чат с Roost у всех пользователей (и push, если сайт закрыт).</p>
      <form className="support-form" onSubmit={send}>
        <textarea
          className="input"
          rows={3}
          maxLength={4000}
          placeholder="Например: Добавили новые цвета оформления. Загляните в Настройки → Внешний вид."
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="btn btn-primary" disabled={busy || !text.trim()}>
          Отправить всем
        </button>
      </form>
    </section>
  );
}

export default function SupportSection() {
  const { me } = useAuth();
  const [queue, setQueue] = useState(null);
  const [openId, setOpenId] = useState(null);

  const refresh = useCallback(() => {
    api.supportQueue().then(setQueue).catch(() => {});
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 15000);
    return () => clearInterval(t);
  }, [refresh]);

  const current = queue?.find((t) => t.conversation_id === openId) ?? null;
  useEffect(() => {
    // Обращение закрыли (человек или другой модератор): убираем переписку с экрана
    if (queue && openId !== null && !current) setOpenId(null);
  }, [queue, openId, current]);

  return (
    <>
      <section className="card card-pad">
        <h3>Открытые обращения</h3>
        {queue === null && <div className="spinner" />}
        {queue?.length === 0 && <p className="muted">Открытых обращений нет.</p>}
        {queue?.length > 0 && (
          <ul className="member-list">
            {queue.map((t) => (
              <li key={t.conversation_id} className="member">
                <button type="button" className="member-user" onClick={() => setOpenId(t.conversation_id)}>
                  {t.user && <Avatar user={t.user} size={40} />}
                  <div>
                    <div className="name">{t.user ? t.user.display_name : "Обращение"}</div>
                    <div className="handle">{t.snippet || "Пока без сообщений"}</div>
                  </div>
                </button>
                <span className="muted small">{timeAgo(t.last_user_at || t.opened_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      {current && <Thread key={current.conversation_id} ticket={current} onChanged={refresh} />}
      {me.role === "admin" && <BroadcastPanel />}
    </>
  );
}
''')

# ======================================================= ПРАВКИ СУЩЕСТВУЮЩИХ
# --- backend/app/models.py: три поля обращения у диалога
patch_text(
    "backend/app/models.py",
    '    last_message_at: Mapped[datetime | None] = mapped_column(\n'
    '        DateTime(timezone=True), default=None, index=True\n'
    '    )\n',
    '    last_message_at: Mapped[datetime | None] = mapped_column(\n'
    '        DateTime(timezone=True), default=None, index=True\n'
    '    )\n'
    '    # Чат с Roost: обращение в поддержку. Модераторы видят только сообщения обращения\n'
    '    # (id больше support_from_message_id) и только пока оно открыто.\n'
    '    support_status: Mapped[str] = mapped_column(String(16), default="closed", server_default="closed")\n'
    '    support_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)\n'
    '    support_from_message_id: Mapped[int] = mapped_column(Integer, default=0, server_default="0")\n',
    marker="support_from_message_id",
)

# --- backend/app/schemas.py: статус обращения в карточке диалога
patch_lines(
    "backend/app/schemas.py",
    "can_pin: bool = True",
    ['support_status: str = "closed"  # чат с Roost: обращение open | closed'],
    mode="after",
    how="start",
    marker="support_status: str",
)

# --- backend/app/services/messenger.py
need("backend/app/services/messenger.py", 'is_roost = conversation.kind == "roost"',
     "Сначала должна быть сделана часть 1 (чат Roost).")
patch_lines(
    "backend/app/services/messenger.py",
    "can_send=not is_roost and",
    [
        'can_send=(conversation.support_status == "open")',
        '    if is_roost',
        '    else (is_group or is_saved or direct_can_send(me_id, others[0][1], blocked, peer_follows_me)),',
    ],
    mode="replace",
    how="start",
    marker='(conversation.support_status == "open")',
)
patch_lines(
    "backend/app/services/messenger.py",
    "can_pin=not is_group or mine.role in ADMIN_ROLES,",
    ['support_status=conversation.support_status if is_roost else "closed",'],
    mode="before",
    marker="support_status=conversation.support_status if is_roost",
)

# --- backend/app/routers/messenger.py: писать в чат с Roost можно только при открытом обращении
need("backend/app/routers/messenger.py", "В чат с Roost пока нельзя писать",
     "Сначала должна быть сделана часть 1 (чат Roost).",
     or_already="Сначала нажмите «Позвать поддержку»")
patch_lines(
    "backend/app/routers/messenger.py",
    'raise HTTPException(status.HTTP_403_FORBIDDEN, "В чат с Roost пока нельзя писать")',
    [
        'if conversation.support_status != "open":',
        '    raise HTTPException(status.HTTP_403_FORBIDDEN, "Сначала нажмите «Позвать поддержку»")',
        'if data.media_ids or data.gif is not None or data.secret:',
        '    raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "В чат с Roost можно отправлять только текст")',
    ],
    mode="replace",
    marker="Сначала нажмите «Позвать поддержку»",
)

# --- backend/app/main.py: подключаем роутер
patch_lines("backend/app/main.py", "push,", ["roost,"], mode="after", marker="\n    roost,\n")
patch_lines(
    "backend/app/main.py",
    "app.include_router(secret.router)",
    ["app.include_router(roost.router)"],
    mode="after",
    marker="app.include_router(roost.router)",
)

# --- backend/app/routers/admin.py: Roost и его системные сообщения не считаем в статистике
patch_lines(
    "backend/app/routers/admin.py",
    "from app.services import storage",
    ["from app.services.roost import ROOST_USERNAME"],
    mode="after",
    marker="from app.services.roost import ROOST_USERNAME",
)
patch_lines(
    "backend/app/routers/admin.py",
    "since = now - timedelta(days=CHART_DAYS)",
    ['chat_msgs = Message.conversation_id.not_in(select(Conversation.id).where(Conversation.kind == "roost"))'],
    mode="after",
    marker="chat_msgs =",
)
for old, new in [
    ("select(User.id, User.created_at, User.last_seen_at))).all()",
     "select(User.id, User.created_at, User.last_seen_at).where(User.username != ROOST_USERNAME))).all()"),
    ("await count(User, User.created_at >= start_today)",
     "await count(User, User.created_at >= start_today, User.username != ROOST_USERNAME)"),
    ("await count(User, User.created_at >= now - timedelta(days=7))",
     "await count(User, User.created_at >= now - timedelta(days=7), User.username != ROOST_USERNAME)"),
    ("await count(User, User.created_at >= since)",
     "await count(User, User.created_at >= since, User.username != ROOST_USERNAME)"),
    (".where(User.created_at >= since).group_by(func.date(User.created_at))",
     ".where(User.created_at >= since, User.username != ROOST_USERNAME).group_by(func.date(User.created_at))"),
    (".where(Message.created_at >= since)",
     ".where(Message.created_at >= since, chat_msgs)"),
    ("messages_total=await count(Message),",
     "messages_total=await count(Message, chat_msgs),"),
    ("messages_today=await count(Message, Message.created_at >= start_today),",
     "messages_today=await count(Message, Message.created_at >= start_today, chat_msgs),"),
]:
    patch_text("backend/app/routers/admin.py", old, new, marker=new)

# --- frontend/src/api.js
patch_lines(
    "frontend/src/api.js",
    'publishAnnouncement: (data) => request("/announcements", { method: "POST", body: data }),',
    [
        "",
        "// Чат с Roost: поддержка",
        'supportOpen: () => request("/roost/support/open", { method: "POST" }),',
        'supportClose: () => request("/roost/support/close", { method: "POST" }),',
        'supportQueue: () => request("/roost/support/queue"),',
        "supportMessages: (id) => request(`/roost/support/${id}/messages`),",
        'supportReply: (id, text) => request(`/roost/support/${id}/reply`, { method: "POST", body: { text } }),',
        'supportCloseTicket: (id) => request(`/roost/support/${id}/close`, { method: "POST" }),',
        'roostBroadcast: (text) => request("/roost/broadcast", { method: "POST", body: { text } }),',
    ],
    mode="after",
    marker="supportOpen:",
)

# --- frontend/src/components/messenger/ChatView.jsx
patch_lines(
    "frontend/src/components/messenger/ChatView.jsx",
    'import ChatComposer from "./ChatComposer.jsx";',
    ['import { RoostOpenBar, RoostSupportBar } from "./RoostSupport.jsx";'],
    mode="after",
    marker="RoostSupport.jsx",
)
patch_lines(
    "frontend/src/components/messenger/ChatView.jsx",
    "<PinnedBar",
    [
        '{conversation.kind === "roost" && conversation.support_status === "open" && (',
        "  <RoostOpenBar onChanged={setConversation} />",
        ")}",
    ],
    mode="before",
    marker="<RoostOpenBar",
)
patch_lines(
    "frontend/src/components/messenger/ChatView.jsx",
    "{!conversation.can_send ? (",
    [
        '{conversation.kind === "roost" && !conversation.can_send ? (',
        "  <RoostSupportBar onChanged={setConversation} />",
        ") : !conversation.can_send ? (",
    ],
    mode="replace",
    marker="<RoostSupportBar",
)

# --- frontend/src/pages/ModerationPage.jsx: вкладка «Поддержка»
patch_lines(
    "frontend/src/pages/ModerationPage.jsx",
    'import { timeAgo } from "../utils.js";',
    ['import SupportSection from "../components/SupportSection.jsx";'],
    mode="after",
    marker="SupportSection.jsx",
)
patch_lines(
    "frontend/src/pages/ModerationPage.jsx",
    "const TABS = [",
    ['const SupportIcon = () => <span aria-hidden="true">💬</span>;', ""],
    mode="before",
    marker="const SupportIcon",
)
patch_lines(
    "frontend/src/pages/ModerationPage.jsx",
    '["users", "Пользователи", UsersIcon],',
    ['["support", "Поддержка", SupportIcon],'],
    mode="after",
    marker='["support", "Поддержка"',
)
patch_lines(
    "frontend/src/pages/ModerationPage.jsx",
    '{tab === "users" && <UsersTab />}',
    ['{tab === "support" && <SupportSection />}'],
    mode="after",
    marker="<SupportSection />",
)

# --- frontend/src/styles.css: в конец
CSS_MARK = "/* ---------- Чат с Roost: поддержка ---------- */"
CSS = r'''
/* ---------- Чат с Roost: поддержка ---------- */
.support-bar {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  text-align: center;
}
.support-bar p { margin: 0; }
.support-open-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 14px;
  background: var(--primary-softer);
  border-bottom: 1px solid var(--border);
  font-size: 14px;
}
.support-open-bar p { margin: 0; }
.support-thread {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 10px 0;
  max-height: 360px;
  overflow-y: auto;
}
.support-msg {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  background: var(--surface-soft);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.support-msg.from-roost { background: var(--primary-softer); }
.support-msg .meta { font-size: 12px; color: var(--text-muted); }
.support-form { display: flex; flex-direction: column; gap: 8px; }
'''
p_css = load("frontend/src/styles.css")
if CSS_MARK in texts[p_css]:
    report.append("уже есть:  frontend/src/styles.css  (стили поддержки)")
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