#!/usr/bin/env python3
"""Roost: личные заметки о людях + смена аватарки и шапки только через «Редактировать».

Запуск из корня проекта (папка, где лежат backend и frontend):
    python apply_roost_personal_notes.py

Что появится:
  1) Личное название и заметка о любом человеке. Открываются в меню «⋯ Действия» на его
     профиле, чтобы ничего не мозолило глаза. Видит ТОЛЬКО автор: сервер отдаёт заметки
     лишь тому, кто их написал, а у самого человека в профиле ничего не появляется.
     Если заметка или личное название есть, имя человека на его профиле меняет цвет
     (янтарный: это знак «записано вами»), а заметка показывается под описанием.
     «Убрать» стирает всё. В окне заметки есть кнопка «Убрать».
  2) На своей странице кнопки «Изменить шапку» / «Убрать» и нажатие на аватарку работают
     только после кнопки «Редактировать».

Меняются: backend/app/models.py, backend/app/routers/users.py, новая миграция,
frontend/src/api.js, frontend/src/pages/ProfilePage.jsx, frontend/src/styles.css, и
добавляются frontend/src/personal.js, frontend/src/components/PersonalNote.jsx.
Сначала скрипт проверяет ВСЕ правки в памяти; при любой неточности ничего не записывается.
Повторный запуск безопасен.
"""
import re
import sys
from datetime import date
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
            raw = p.read_bytes().decode("utf-8-sig")
            crlf[p] = "\r\n" in raw
            texts[p] = raw.replace("\r\n", "\n")
    return p


def patch_text(rel, old, new, *, marker):
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:44]})")
        return
    n = texts[p].count(old)
    if n != 1:
        errors.append(f"{rel}: фрагмент «{old.strip()[:70]}» найден {n} раз (нужно ровно 1)")
        return
    texts[p] = texts[p].replace(old, new)
    report.append(f"изменён:   {rel}  ({marker[:44]})")


def _insert(rel, key, new_lines, *, marker, after):
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:44]})")
        return
    lines = texts[p].split("\n")
    hits = [i for i, l in enumerate(lines) if l.strip() == key]
    if len(hits) != 1:
        errors.append(f"{rel}: строка «{key[:70]}» найдена {len(hits)} раз (нужно ровно 1)")
        return
    i = hits[0]
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    block = [(indent + l) if l else l for l in new_lines]
    at = i + 1 if after else i
    lines[at:at] = block
    texts[p] = "\n".join(lines)
    report.append(f"изменён:   {rel}  ({marker[:44]})")


def insert_after(rel, key, new_lines, *, marker):
    _insert(rel, key, new_lines, marker=marker, after=True)


def insert_before(rel, key, new_lines, *, marker):
    _insert(rel, key, new_lines, marker=marker, after=False)


def append_text(rel, block, *, marker):
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:44]})")
        return
    texts[p] = texts[p].rstrip("\n") + "\n" + block
    report.append(f"изменён:   {rel}  ({marker[:44]})")


def write_new(rel, content):
    p = ROOT / rel
    existed = p.exists()
    content = content.lstrip("\n")
    if p in texts:
        texts[p] = content  # уже прочитан для проверки: иначе при записи вернулся бы старый текст
    else:
        new_files[p] = content
    report.append(("обновлён:  " if existed else "создан:    ") + rel)


# ============================================================ ФРОНТЕНД: хранилище и окно заметки
write_new("frontend/src/personal.js", r'''
// Личные названия и заметки о людях (видны только мне).
// Короткий список («у кого из людей есть мои пометки») подгружается один раз и
// хранится здесь, чтобы любой экран мог показать имя так, как я его записал.
//   const personal = usePersonal();
//   personal.nameOf(user)      // моё личное название или обычное имя
//   personal.has(user.id)      // есть ли у меня пометка об этом человеке
import { useEffect, useState } from "react";
import { api } from "./api.js";

let entries = new Map(); // user_id -> {alias, has_note}
let loaded = false;
let loading = null;
const listeners = new Set();
const emit = () => listeners.forEach((fn) => fn());

export function loadPersonal(force = false) {
  if (loading && !force) return loading;
  loading = api
    .myNotes()
    .then((rows) => {
      entries = new Map(rows.map((r) => [r.user_id, { alias: r.alias || "", has_note: !!r.has_note }]));
      loaded = true;
      emit();
    })
    .catch(() => {
      loading = null; // не получилось (например, ещё не вошли): попробуем в следующий раз
    });
  return loading;
}

// Обновить после сохранения или удаления пометки
export function setPersonal(userId, entry) {
  if (!entry || (!entry.alias && !entry.has_note)) entries.delete(userId);
  else entries.set(userId, { alias: entry.alias || "", has_note: !!entry.has_note });
  emit();
}

export function usePersonal() {
  const [, rerender] = useState(0);
  useEffect(() => {
    const fn = () => rerender((n) => n + 1);
    listeners.add(fn);
    if (!loaded) loadPersonal();
    return () => listeners.delete(fn);
  }, []);
  return {
    get: (id) => entries.get(id) || null,
    has: (id) => entries.has(id),
    nameOf: (user) => entries.get(user?.id)?.alias || user?.display_name || "",
  };
}
''')

write_new("frontend/src/components/PersonalNote.jsx", r'''
import { useState } from "react";
import { api } from "../api.js";
import Modal from "./Modal.jsx";
import { useToast } from "./Toast.jsx";

// Заметка под описанием профиля. Видит только тот, кто её написал.
export function PersonalNoteBlock({ note, onEdit }) {
  return (
    <div className="personal-note">
      <div className="personal-note-title">Ваша заметка · видна только вам</div>
      <p>{note}</p>
      <button type="button" className="link-btn" onClick={onEdit}>
        Изменить
      </button>
    </div>
  );
}

// Окно: личное название + заметка. Пустые поля и «Убрать» стирают пометку.
export function PersonalNoteModal({ profile, initial, onClose, onSaved }) {
  const toast = useToast();
  const [alias, setAlias] = useState(initial?.alias || "");
  const [note, setNote] = useState(initial?.note || "");
  const [busy, setBusy] = useState(false);
  const exists = !!(initial?.alias || initial?.note);

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const saved = await api.saveUserNote(profile.username, { alias: alias.trim(), note: note.trim() });
      onSaved(saved);
      toast(saved.alias || saved.note ? "Сохранено" : "Заметка убрана");
    } catch (err) {
      toast(err.message);
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api.deleteUserNote(profile.username);
      onSaved({ user_id: profile.id, alias: "", note: "" });
      toast("Заметка убрана");
    } catch (err) {
      toast(err.message);
      setBusy(false);
    }
  }

  return (
    <Modal title={`Заметка о ${profile.display_name}`} onClose={onClose}>
      <form className="report-form" onSubmit={save}>
        <p className="muted small">
          Видите только вы. {profile.display_name} об этом не узнает, у него в профиле ничего не появится.
        </p>
        <label className="field">
          <span className="field-label">Личное название</span>
          <input
            className="input"
            maxLength={64}
            placeholder={profile.display_name}
            value={alias}
            onChange={(e) => setAlias(e.target.value)}
          />
        </label>
        <label className="field">
          <span className="field-label">Заметка</span>
          <textarea className="textarea" rows={4} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
        <div className="row-gap">
          <button className="btn btn-primary" disabled={busy}>
            Сохранить
          </button>
          {exists && (
            <button type="button" className="btn btn-soft danger-text" disabled={busy} onClick={remove}>
              Убрать
            </button>
          )}
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
        </div>
      </form>
    </Modal>
  );
}
''')

# ============================================================ ФРОНТЕНД: api.js, стили, ProfilePage
insert_after(
    "frontend/src/api.js",
    'deleteCover: () => request("/users/me/cover", { method: "DELETE" }),',
    [
        "myNotes: () => request(\"/users/me/notes\"),",
        "userNote: (username) => request(`/users/${username}/note`),",
        "saveUserNote: (username, data) => request(`/users/${username}/note`, { method: \"PUT\", body: data }),",
        "deleteUserNote: (username) => request(`/users/${username}/note`, { method: \"DELETE\" }),",
    ],
    marker="saveUserNote:",
)

append_text(
    "frontend/src/styles.css",
    r'''
/* ---------- Личные заметки о людях ---------- */
:root { --personal: #b7791f; }
:root[data-theme="dark"] { --personal: #f0b95a; }
.personal-name { color: var(--personal); }
.personal-note {
  margin: 10px 0; padding: 8px 12px;
  border-left: 3px solid var(--personal);
  border-radius: var(--radius-sm);
  background: color-mix(in srgb, var(--personal) 12%, transparent);
  overflow-wrap: anywhere;
}
.personal-note-title { color: var(--personal); font-size: 12px; }
.personal-real { margin-left: 6px; }
.personal-note p { margin: 4px 0 2px; white-space: pre-wrap; }
''',
    marker="/* ---------- Личные заметки о людях ---------- */",
)

PROFILE = "frontend/src/pages/ProfilePage.jsx"
pf = load(PROFILE)

# --- кнопки шапки и аватарка только в режиме «Редактировать»
patch_text(PROFILE, "{isMe && !editing && <CoverEditor", "{isMe && editing && <CoverEditor", marker="{isMe && editing && <CoverEditor")
patch_text(
    PROFILE,
    "{isMe ? (\n              <AvatarUploader",
    "{isMe && editing ? (\n              <AvatarUploader",
    marker="{isMe && editing ? (",
)

# --- заметки
insert_after(
    PROFILE,
    'import { lastSeenText, plural } from "../utils.js";',
    [
        'import { PersonalNoteBlock, PersonalNoteModal } from "../components/PersonalNote.jsx";',
        'import { setPersonal } from "../personal.js";',
    ],
    marker="PersonalNoteBlock, PersonalNoteModal }",
)
insert_after(
    PROFILE,
    "const list = usePostList((startFrom) => api.userPosts(username, startFrom), [username]);",
    [
        "",
        "// Моя личная пометка об этом человеке (видна только мне)",
        "const [noting, setNoting] = useState(false);",
        "const [mine, setMine] = useState(null); // {alias, note}",
        "useEffect(() => {",
        "  setNoting(false);",
        "  setMine(null);",
        "  if (isMe) return undefined;",
        "  let alive = true;",
        "  api.userNote(username).then((n) => alive && setMine(n)).catch(() => {});",
        "  return () => {",
        "    alive = false;",
        "  };",
        "}, [username, isMe]);",
        "const personal = !!(mine && (mine.alias || mine.note));",
    ],
    marker="const [noting, setNoting]",
)
patch_text(
    PROFILE,
    "<h1>{profile.display_name}</h1>",
    '<h1 className={personal ? "personal-name" : undefined}>{(personal && mine.alias) || profile.display_name}</h1>',
    marker='className={personal ? "personal-name"',
)
insert_after(
    PROFILE,
    '<span className="muted">@{profile.username}</span>',
    ["{personal && mine.alias && <span className=\"muted small personal-real\">({profile.display_name})</span>}"],
    marker="({profile.display_name})</span>}",
)
insert_after(
    PROFILE,
    '{profile.bio && <p className="profile-bio">{profile.bio}</p>}',
    ["{!isMe && mine?.note && <PersonalNoteBlock note={mine.note} onEdit={() => setNoting(true)} />}"],
    marker="<PersonalNoteBlock note=",
)
patch_text(
    PROFILE,
    '{ label: "Пожаловаться", onClick: () => report("user", profile.id) },',
    '{ label: personal ? "Личное название и заметка" : "Добавить заметку", onClick: () => setNoting(true) },\n'
    '                    { label: "Пожаловаться", onClick: () => report("user", profile.id) },',
    marker='"Личное название и заметка"',
)
insert_before(
    PROFILE,
    "{isMe && <Composer onCreated={onPostCreated} />}",
    [
        "{noting && (",
        "  <PersonalNoteModal",
        "    profile={profile}",
        "    initial={mine}",
        "    onClose={() => setNoting(false)}",
        "    onSaved={(n) => {",
        "      setMine(n);",
        "      setPersonal(profile.id, { alias: n.alias, has_note: !!n.note });",
        "      setNoting(false);",
        "    }}",
        "  />",
        ")}",
    ],
    marker="<PersonalNoteModal",
)

# ============================================================ БЭКЕНД
append_text(
    "backend/app/models.py",
    '''

# ---------- Личные заметки о людях (видит только автор) ----------


class UserNote(Base):
    """Личное название и заметка владельца owner_id о человеке target_id.
    Читается и меняется только владельцем: у самого человека и у других её нет."""

    __tablename__ = "user_notes"
    __table_args__ = (UniqueConstraint("owner_id", "target_id", name="uq_user_notes_owner_target"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(64), default="")
    note: Mapped[str] = mapped_column(EncryptedText, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
''',
    marker="class UserNote",
)

USERS = "backend/app/routers/users.py"
patch_text(
    USERS,
    "from app.models import Block, Follow, Post, ProfileField, User\n",
    "from app.models import Block, Follow, Post, ProfileField, User, UserNote, utcnow\n",
    marker="User, UserNote, utcnow",
)
insert_after(USERS, "from sqlalchemy import delete, func, select", ["from pydantic import BaseModel, Field"], marker="from pydantic import BaseModel, Field")
patch_text(
    USERS,
    '@router.get("/search", response_model=list[UserPublic])',
    '''# ---------- Личные заметки о людях: видит и меняет только автор ----------

MAX_NOTES = 2000


class NoteIn(BaseModel):
    alias: str = Field("", max_length=64)
    note: str = Field("", max_length=500)


class NoteOut(BaseModel):
    user_id: int
    alias: str
    note: str


class NoteBrief(BaseModel):
    user_id: int
    alias: str
    has_note: bool


async def _my_note(db, owner_id: int, target_id: int):
    # Всегда фильтруем по владельцу: чужие заметки отсюда получить нельзя
    return await db.scalar(select(UserNote).where(UserNote.owner_id == owner_id, UserNote.target_id == target_id))


@router.get("/me/notes", response_model=list[NoteBrief])
async def my_notes(me: CurrentUser, db: DB):
    """Краткий список моих пометок (имена и «есть ли заметка»): чтобы показывать людей так, как я их записал."""
    rows = (await db.scalars(select(UserNote).where(UserNote.owner_id == me.id))).all()
    return [NoteBrief(user_id=r.target_id, alias=r.alias or "", has_note=bool(r.note)) for r in rows]


@router.get("/{username}/note", response_model=NoteOut)
async def get_note(username: str, me: CurrentUser, db: DB):
    target = await _get_user_or_404(db, username)
    row = await _my_note(db, me.id, target.id)
    return NoteOut(user_id=target.id, alias=(row.alias if row else "") or "", note=(row.note if row else "") or "")


@router.put("/{username}/note", response_model=NoteOut)
async def put_note(username: str, data: NoteIn, me: CurrentUser, db: DB):
    """Сохранить личное название и заметку. Если оба поля пустые, пометка стирается."""
    target = await _get_user_or_404(db, username)
    if target.id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Заметка о себе не нужна")
    alias, note = data.alias.strip(), data.note.strip()
    row = await _my_note(db, me.id, target.id)
    if not alias and not note:
        if row is not None:
            await db.delete(row)
            await db.commit()
        return NoteOut(user_id=target.id, alias="", note="")
    if row is None:
        count = await db.scalar(select(func.count()).select_from(UserNote).where(UserNote.owner_id == me.id)) or 0
        if count >= MAX_NOTES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Можно сделать не больше {MAX_NOTES} заметок")
        row = UserNote(owner_id=me.id, target_id=target.id)
        db.add(row)
    row.alias, row.note, row.updated_at = alias, note, utcnow()
    await db.commit()
    return NoteOut(user_id=target.id, alias=alias, note=note)


@router.delete("/{username}/note", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(username: str, me: CurrentUser, db: DB):
    target = await _get_user_or_404(db, username)
    await db.execute(delete(UserNote).where(UserNote.owner_id == me.id, UserNote.target_id == target.id))
    await db.commit()


@router.get("/search", response_model=list[UserPublic])''',
    marker="async def put_note",
)

# --- миграция базы (следующий номер находим по уже имеющимся)
versions = ROOT / "backend" / "migrations" / "versions"
if not versions.is_dir():
    errors.append("нет папки backend/migrations/versions")
else:
    revs, downs, has_table = set(), set(), False
    for f in versions.glob("*.py"):
        src = f.read_text(encoding="utf-8", errors="ignore")
        if '"user_notes"' in src:
            has_table = True
        m = re.search(r'^revision(?::\s*str)?\s*=\s*["\']([^"\']+)["\']', src, re.M)
        d = re.search(r'^down_revision[^=\n]*=\s*(?:["\']([^"\']+)["\']|None)', src, re.M)
        if m:
            revs.add(m.group(1))
        if d and d.group(1):
            downs.add(d.group(1))
    heads = revs - downs
    if has_table:
        report.append("уже есть:  миграция таблицы user_notes")
    elif len(heads) != 1 or not next(iter(heads)).isdigit():
        errors.append(f"не смог определить последнюю миграцию (концов цепочки: {sorted(heads)}). Пришлите список файлов из backend/migrations/versions.")
    else:
        head = next(iter(heads))
        rev = f"{int(head) + 1:0{len(head)}d}"
        write_new(
            f"backend/migrations/versions/{date.today():%Y%m%d}_{rev}_user_notes.py",
            f'''
"""user notes

Revision ID: {rev}
Revises: {head}
Create Date: {date.today():%Y-%m-%d}
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "{rev}"
down_revision: str | None = "{head}"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_notes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("alias", sa.String(64), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name=op.f("fk_user_notes_owner_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["users.id"], name=op.f("fk_user_notes_target_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_notes")),
        sa.UniqueConstraint("owner_id", "target_id", name="uq_user_notes_owner_target"),
    )
    op.create_index(op.f("ix_user_notes_owner_id"), "user_notes", ["owner_id"])
    op.create_index(op.f("ix_user_notes_target_id"), "user_notes", ["target_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_user_notes_target_id"), table_name="user_notes")
    op.drop_index(op.f("ix_user_notes_owner_id"), table_name="user_notes")
    op.drop_table("user_notes")
''',
        )

# ============================================================ ПРОВЕРКА И ЗАПИСЬ
for p, content in list(new_files.items()) + list(texts.items()):
    if p.suffix == ".py":
        try:
            compile(content, str(p), "exec")
        except SyntaxError as e:
            errors.append(f"{p.relative_to(ROOT)}: после правки получился неверный Python (строка {e.lineno}): {e.msg}")

# повторные импорты в ProfilePage (чтобы не повторилась прежняя ошибка «already declared»)
prof = texts.get(ROOT / PROFILE, "")
imports = re.findall(r"^import .*$", prof, re.M)
dupes = sorted({i for i in imports if imports.count(i) > 1})
if dupes:
    errors.append("в ProfilePage.jsx получились повторные импорты: " + "; ".join(dupes))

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

# ---------------------------------------------------------------- итоговая самопроверка по записанным файлам
final = (ROOT / PROFILE).read_text(encoding="utf-8-sig")
checks = [
    ("кнопки шапки только в режиме «Редактировать»", "{isMe && editing && <CoverEditor" in final and "{isMe && !editing && <CoverEditor" not in final),
    ("аватарка нажимается только в режиме «Редактировать»", "{isMe && editing ? (" in final),
    ("заметки о людях подключены к профилю", "<PersonalNoteModal" in final and "Добавить заметку" in final),
]
print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
print("\nПроверка по записанным файлам:")
for name, ok in checks:
    print(f"  {'ДА ' if ok else 'НЕТ'}  {name}")
print("\nДальше: закройте оба окна, запустите start.bat (нужен перезапуск: появилась новая таблица) и обновите страницу (Ctrl+F5).")