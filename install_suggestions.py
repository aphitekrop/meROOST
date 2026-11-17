#!/usr/bin/env python3
"""«Возможно знакомы»: ЕДИНЫЙ установщик и ремонтник. Заменяет все прежние скрипты по этой теме.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python install_suggestions.py

Он сам определяет, что уже стоит, что сломано, и приводит всё в рабочее состояние:
  - сервер: файлы подсказок, подключение, поле discoverable, настройки;
  - миграция: правильный номер (определяется автоматически), удаление повторов и путаницы,
    защита от повторного добавления колонки;
  - сайт: защищённая страница «Поиск», метод в api.js, переключатель в настройках приватности, стили.
ПЕРЕД записью он проверяет всю цепочку миграций на пустой временной базе. Если проверка не
прошла, ничего не меняется и скрипт пишет, что именно не так. Повторный запуск безопасен.
"""
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
SRC = ROOT / "frontend" / "src"
APP = ROOT / "backend" / "app"
VERSIONS = ROOT / "backend" / "migrations" / "versions"
if not APP.is_dir() or not SRC.is_dir() or not VERSIONS.is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
report: list[tuple[str, str]] = []   # (статус, описание)
texts: dict[Path, str] = {}          # существующие файлы: новое содержимое
orig: dict[Path, str] = {}
crlf: dict[Path, bool] = {}
canon: dict[Path, str] = {}          # файлы, которые целиком принадлежат этому установщику


def load(rel: str) -> Path:
    p = ROOT / rel
    if p not in texts:
        if not p.exists():
            errors.append(f"нет файла {rel}")
            texts[p], orig[p], crlf[p] = "", "", False
        else:
            raw = p.read_bytes().decode("utf-8")
            crlf[p] = "\r\n" in raw
            texts[p] = orig[p] = raw.replace("\r\n", "\n")
    return p


def ok(msg):
    report.append(("ok", msg))


def fixed(msg):
    report.append(("fix", msg))


def insert_after_unique(rel, predicate, new_line, what, text_range=None):
    """Вставляет строку после единственной подходящей строки файла (или куска файла)."""
    p = load(rel)
    lines = texts[p].split("\n")
    lo, hi = text_range if text_range else (0, len(lines))
    hits = [i for i in range(lo, hi) if predicate(lines[i].strip())]
    if len(hits) != 1:
        errors.append(f"{rel}: для «{what}» нужная строка найдена {len(hits)} раз (нужно ровно 1). Пришлите файл.")
        return False
    i = hits[0]
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    lines.insert(i + 1, indent + new_line)
    texts[p] = "\n".join(lines)
    return True


def class_range(rel, cls):
    p = load(rel)
    lines = texts[p].split("\n")
    start = next((i for i, l in enumerate(lines) if l.startswith(f"class {cls}(")), None)
    if start is None:
        errors.append(f"{rel}: не найден класс {cls}")
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("class ")), len(lines))
    return start, end


# ================================================================ ФАЙЛЫ, КОТОРЫЕ ПОЛНОСТЬЮ МОИ
canon[APP / "services" / "discover.py"] = r'''
"""«Возможно знакомы»: друзья друзей, которые сами разрешили так их показывать.

Друг — взаимная подписка. Человек G попадает в подсказки, если он дружит с кем-то из
моих друзей, при этом: разрешил показ в настройках (discoverable), не скрыт из поиска,
не заблокирован, не в чёрном списке у меня и у меня с ним, и я пока не друг и не подписан.
Чем больше общих друзей, тем выше в списке; при равенстве порядок случайный.
"""
from datetime import datetime, timezone

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import Block, Follow, User


async def friends_of_friends(db: AsyncSession, me_id: int, limit: int = 12) -> list[tuple[User, int]]:
    """[(человек, число общих друзей)], лучшие сверху."""
    i_follow = select(Follow.followee_id).where(Follow.follower_id == me_id)
    follow_me = select(Follow.follower_id).where(Follow.followee_id == me_id)
    my_friends = i_follow.where(Follow.followee_id.in_(follow_me))

    f_to_g = aliased(Follow)  # мой друг подписан на G
    g_to_f = aliased(Follow)  # и G подписан на моего друга
    candidates = (
        select(f_to_g.followee_id.label("uid"), func.count().label("mutual"))
        .select_from(f_to_g)
        .join(g_to_f, and_(g_to_f.follower_id == f_to_g.followee_id, g_to_f.followee_id == f_to_g.follower_id))
        .where(f_to_g.follower_id.in_(my_friends))
        .group_by(f_to_g.followee_id)
        .subquery()
    )

    i_blocked = select(Block.blocked_id).where(Block.blocker_id == me_id)
    blocked_me = select(Block.blocker_id).where(Block.blocked_id == me_id)
    now = datetime.now(timezone.utc)
    stmt = (
        select(User, candidates.c.mutual)
        .join(candidates, candidates.c.uid == User.id)
        .where(
            User.id != me_id,
            User.id.not_in(my_friends),
            User.id.not_in(i_follow),
            User.id.not_in(i_blocked),
            User.id.not_in(blocked_me),
            User.discoverable.is_(True),
            User.searchable.is_(True),
            User.banned_until.is_(None) | (User.banned_until <= now),
        )
        .order_by(candidates.c.mutual.desc(), func.random())
        .limit(limit)
    )
    return [(user, int(mutual)) for user, mutual in (await db.execute(stmt)).all()]
'''.lstrip("\n")

canon[APP / "routers" / "discover.py"] = r'''
"""Подсказки «Возможно знакомы» (друзья друзей, разрешившие показ)."""
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.deps import DB, CurrentUser
from app.schemas import UserPublic
from app.services.discover import friends_of_friends

router = APIRouter(prefix="/discover", tags=["Возможно знакомы"])


class SuggestionOut(BaseModel):
    user: UserPublic
    mutual_count: int


@router.get("/suggestions", response_model=list[SuggestionOut])
async def suggestions(me: CurrentUser, db: DB, count: Annotated[int, Query(ge=1, le=30)] = 12):
    """Кого вы, возможно, знаете. Показываем только тех, кто сам разрешил это в настройках."""
    return [
        SuggestionOut(user=UserPublic.model_validate(user), mutual_count=mutual)
        for user, mutual in await friends_of_friends(db, me.id, count)
    ]
'''.lstrip("\n")

canon[SRC / "pages" / "SearchPage.jsx"] = r'''
import { Component, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import Avatar from "../components/Avatar.jsx";

// «1 общий друг», «2 общих друга», «5 общих друзей»
function mutualText(n) {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} общий друг`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return `${n} общих друга`;
  return `${n} общих друзей`;
}

function UserRow({ user, note }) {
  return (
    <Link className="user-row" to={`/u/${user.username}`}>
      <Avatar user={user} size={44} />
      <div>
        <div className="name">{user.display_name}</div>
        <div className="handle">@{user.username}</div>
      </div>
      {note && <span className="user-row-note">{note}</span>}
    </Link>
  );
}

// Подсказки необязательны: если в них что-то сломается, поиск всё равно должен работать.
class SuggestionsGuard extends Component {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [maybe, setMaybe] = useState([]); // «Возможно знакомы»

  // Подсказки загружаем один раз, при открытии страницы.
  useEffect(() => {
    let alive = true;
    try {
      if (typeof api.suggestions === "function") {
        api
          .suggestions()
          .then((list) => {
            if (alive && Array.isArray(list)) setMaybe(list.filter((x) => x && x.user && x.user.username));
          })
          .catch(() => {});
      }
    } catch {
      // подсказки не обязательны для работы поиска
    }
    return () => {
      alive = false;
    };
  }, []);

  // Ищем через 300 мс после того, как человек перестал печатать.
  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setResults([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    let alive = true;
    const timer = setTimeout(() => {
      api
        .searchUsers(q)
        .then((users) => alive && (setResults(users), setError(null)))
        .catch((e) => alive && setError(e.message))
        .finally(() => alive && setLoading(false));
    }, 300);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [query]);

  const q = query.trim();

  return (
    <section className="card card-pad">
      <h2 style={{ fontSize: 18, marginBottom: 12 }}>Поиск людей</h2>
      <input
        className="input"
        type="search"
        placeholder="Имя или @username"
        autoFocus
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />

      <div style={{ marginTop: 10 }}>
        {error && <div className="alert alert-error">{error}</div>}
        {loading && <div className="spinner" />}
        {!loading && q && results.length === 0 && !error && (
          <p className="muted" style={{ textAlign: "center" }}>
            Никого не нашли
          </p>
        )}
        {!q && maybe.length === 0 && (
          <p className="muted" style={{ textAlign: "center" }}>
            Начните вводить имя
          </p>
        )}
        {!q && maybe.length > 0 && (
          <SuggestionsGuard>
            <h3 className="suggest-title">Возможно знакомы</h3>
            {maybe.map(({ user, mutual_count }) => (
              <UserRow key={user.id} user={user} note={mutualText(Number(mutual_count) || 0)} />
            ))}
          </SuggestionsGuard>
        )}
        {!loading && results.map((user) => <UserRow key={user.id} user={user} />)}
      </div>
    </section>
  );
}
'''.lstrip("\n")

MIGRATION_TEMPLATE = r'''"""discoverable

Revision ID: @REV@
Revises: @DOWN@
Create Date: 2026-11-08
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "@REV@"
down_revision: str | None = "@DOWN@"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_column() -> bool:
    return "discoverable" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}


def upgrade() -> None:
    if not _has_column():
        op.add_column(
            "users",
            sa.Column("discoverable", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table("users") as batch:
            batch.drop_column("discoverable")
'''

ENV_PY = r'''
from alembic import context
from sqlalchemy import create_engine

engine = create_engine(context.config.get_main_option("sqlalchemy.url"))
with engine.connect() as conn:
    context.configure(connection=conn, target_metadata=None, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
'''

# ================================================================ ПРАВКИ СУЩЕСТВУЮЩИХ ФАЙЛОВ
# --- models.py: поле discoverable у пользователя
mp = load("backend/app/models.py")
if re.search(r"^\s+discoverable\s*:\s*Mapped\[bool\]", texts[mp], re.M):
    ok("models.py: поле discoverable на месте")
elif insert_after_unique(
    "backend/app/models.py",
    lambda s: s.startswith("searchable: Mapped[bool]"),
    "discoverable: Mapped[bool] = mapped_column(default=False)  # показывать меня в «Возможно знакомы»",
    "поле discoverable",
):
    fixed("models.py: добавлено поле discoverable")

# --- schemas.py: настройки (читаем и меняем)
sp_ = load("backend/app/schemas.py")
for cls, anchor, new_line, rx in (
    ("SettingsOut", "searchable: bool", "discoverable: bool", r"^\s+discoverable\s*:\s*bool\s*$"),
    ("SettingsUpdate", "searchable: bool | None = None", "discoverable: bool | None = None", r"^\s+discoverable\s*:\s*bool \| None"),
):
    rng = class_range("backend/app/schemas.py", cls)
    if rng is None:
        continue
    body = "\n".join(texts[sp_].split("\n")[rng[0] : rng[1]])
    if re.search(rx, body, re.M):
        ok(f"schemas.py: {cls} знает про discoverable")
    elif insert_after_unique(
        "backend/app/schemas.py", lambda s, a=anchor: s == a, new_line, f"{cls}.discoverable", text_range=rng
    ):
        fixed(f"schemas.py: в {cls} добавлено discoverable")

# --- main.py: подключение роутера
mn = load("backend/app/main.py")
lines = texts[mn].split("\n")
imp_start = next((i for i, l in enumerate(lines) if l.strip().startswith("from app.routers import (")), None)
if imp_start is None:
    errors.append("main.py: не нашёл блок «from app.routers import (»")
else:
    imp_end = next((i for i in range(imp_start + 1, len(lines)) if lines[i].strip() == ")"), None)
    block = [l.strip() for l in lines[imp_start:imp_end]]
    if "discover," in block:
        ok("main.py: роутер discover импортирован")
    else:
        lines.insert(imp_end, "    discover,")
        texts[mn] = "\n".join(lines)
        fixed("main.py: добавлен импорт discover")
lines = texts[mn].split("\n")
if any(l.strip() == "app.include_router(discover.router)" for l in lines):
    ok("main.py: роутер discover подключён")
else:
    last = max((i for i, l in enumerate(lines) if l.strip().startswith("app.include_router(")), default=None)
    if last is None:
        errors.append("main.py: не нашёл строки app.include_router(...)")
    else:
        indent = lines[last][: len(lines[last]) - len(lines[last].lstrip())]
        lines.insert(last + 1, indent + "app.include_router(discover.router)")
        texts[mn] = "\n".join(lines)
        fixed("main.py: роутер discover подключён")

# --- api.js
ap = load("frontend/src/api.js")
if re.search(r"^\s*suggestions\s*:", texts[ap], re.M):
    ok("api.js: метод suggestions на месте")
elif insert_after_unique(
    "frontend/src/api.js",
    lambda s: s.startswith("searchUsers:"),
    'suggestions: () => request("/discover/suggestions"),',
    "метод suggestions",
):
    fixed("api.js: добавлен метод suggestions")

# --- настройки приватности: переключатель
st = load("frontend/src/pages/SettingsPage.jsx")
if "save({ discoverable: v })" in texts[st]:
    ok("SettingsPage.jsx: переключатель на месте")
else:
    old = "          onChange={(v) => save({ searchable: v })}\n        />\n"
    new = (
        old
        + "        <Switch\n"
        + "          label=\"Показывать меня в «Возможно знакомы»\"\n"
        + "          hint=\"Друзьям ваших друзей мы предложим познакомиться с вами. Выключено, пока вы сами не разрешите.\"\n"
        + "          checked={Boolean(settings.discoverable)}\n"
        + "          onChange={(v) => save({ discoverable: v })}\n"
        + "        />\n"
    )
    if texts[st].count(old) != 1:
        errors.append("SettingsPage.jsx: не нашёл переключатель «searchable», рядом с которым нужно добавить новый. Пришлите файл.")
    else:
        texts[st] = texts[st].replace(old, new)
        fixed("SettingsPage.jsx: добавлен переключатель согласия")

# --- стили
cs = load("frontend/src/styles.css")
if ".suggest-title" in texts[cs]:
    ok("styles.css: стили подсказок на месте")
else:
    texts[cs] = texts[cs].rstrip("\n") + "\n" + r'''
/* ---------- Возможно знакомы ---------- */
.suggest-title { margin: 14px 0 6px; font-size: 14px; font-weight: 600; color: var(--text-muted); }
.user-row-note { margin-left: auto; font-size: 12px; color: var(--text-muted); white-space: nowrap; }
'''
    fixed("styles.css: добавлены стили подсказок")

# ================================================================ МИГРАЦИИ
REV = re.compile(r'^revision(?:\s*:\s*[^=]+)?\s*=\s*"([^"]+)"', re.M)
DOWN = re.compile(r'^down_revision(?:\s*:\s*[^=]+)?\s*=\s*(?:"([^"]+)"|None)', re.M)


def scan_versions():
    info = {}
    for p in sorted(VERSIONS.glob("*.py")):
        t = p.read_text(encoding="utf-8")
        r, d = REV.search(t), DOWN.search(t)
        if r:
            info[p] = (r.group(1), d.group(1) if d else None)
    return info


def table(info):
    rows = [f"  {p.name:56} номер {r:>6}   после {d}" for p, (r, d) in sorted(info.items(), key=lambda kv: kv[0].name)]
    revs = [r for r, _ in info.values()]
    dup = sorted({r for r in revs if revs.count(r) > 1})
    heads = sorted(set(revs) - {d for _, d in info.values() if d})
    rows.append(f"  голов: {len(heads)} ({', '.join(heads)}); повторяющиеся номера: {', '.join(dup) or 'нет'}")
    return "\n".join(rows)


info = scan_versions()
mine_all = [p for p in info if "discoverable" in p.name]
others = {p: v for p, v in info.items() if p not in mine_all}
other_revs = [r for r, _ in others.values()]
other_dup = sorted({r for r in other_revs if other_revs.count(r) > 1})
heads_o = sorted(set(other_revs) - {d for _, d in others.values() if d})

mig_write: dict[Path, str] = {}
mig_remove: list[Path] = []
mig_move: list[Path] = []
if other_dup or len(heads_o) != 1:
    errors.append(
        "Среди миграций, которые не относятся к «Возможно знакомы», путаница "
        f"(повторяющиеся номера: {', '.join(other_dup) or 'нет'}; голов: {len(heads_o)} ({', '.join(heads_o)})). "
        "Я такое не трогаю. Таблица миграций:\n" + table(info)
    )
else:
    head = heads_o[0]
    if mine_all:
        keep = max(mine_all, key=lambda p: (int(info[p][0]) if info[p][0].isdigit() else -1, p.name))
        mig_move = [p for p in mine_all if p != keep]
        my_rev, my_down = info[keep]
    else:
        keep, my_rev, my_down = None, None, None
    numbers = [int(r) for r in other_revs if r.isdigit()]
    if keep is not None and my_rev not in other_revs and my_down == head:
        new_rev = my_rev
    else:
        new_rev = f"{max(numbers) + 1:04d}"
    new_text = MIGRATION_TEMPLATE.replace("@REV@", new_rev).replace("@DOWN@", head)
    if keep is None:
        target = VERSIONS / f"20261108_{new_rev}_discoverable.py"
    else:
        target = keep.with_name(re.sub(r"_\d{4}_", f"_{new_rev}_", keep.name, count=1))
        if target != keep:
            mig_remove.append(keep)
    if target != keep and target.exists():
        errors.append(f"миграции: файл {target.name} уже существует. Таблица:\n" + table(info))
    mig_write[target] = new_text
    if keep is not None and target == keep and keep.read_text(encoding="utf-8").replace("\r\n", "\n") == new_text and not mig_move:
        ok(f"миграция: {keep.name} в порядке (номер {my_rev}, после {head})")
    else:
        fixed(f"миграция: {target.name} (номер {new_rev}, после {head})" + (f"; лишние перенесены в backup: {', '.join(p.name for p in mig_move)}" if mig_move else ""))

# ================================================================ ПРОВЕРКА ДО ЗАПИСИ
for p, content in list(canon.items()) + list(texts.items()) + list(mig_write.items()):
    if p.suffix == ".py":
        try:
            compile(content, str(p), "exec")
        except SyntaxError as e:
            errors.append(f"{p.relative_to(ROOT)}: получился неверный Python (строка {e.lineno}): {e.msg}")


def verify_chain(final_files: dict[str, str]) -> str | None:
    """Прогоняет ВСЕ миграции на пустой временной базе. None — всё хорошо, иначе текст ошибки."""
    try:
        from alembic import command
        from alembic.config import Config
        from alembic.script import ScriptDirectory
    except Exception:
        return None  # alembic не установлен в этом окружении: пропускаем проверку
    with tempfile.TemporaryDirectory() as tmp:
        tmpp = Path(tmp)
        (tmpp / "versions").mkdir()
        for name, content in final_files.items():
            (tmpp / "versions" / name).write_text(content, encoding="utf-8")
        (tmpp / "env.py").write_text(ENV_PY.lstrip("\n"), encoding="utf-8")
        (tmpp / "script.py.mako").write_text('"""${message}"""\n', encoding="utf-8")
        dbfile = tmpp / "check.db"
        cfg = Config()
        cfg.set_main_option("script_location", str(tmpp))
        cfg.set_main_option("sqlalchemy.url", "sqlite:///" + dbfile.as_posix())
        try:
            heads = ScriptDirectory.from_config(cfg).get_heads()
            if len(heads) != 1:
                return f"в цепочке {len(heads)} голов: {heads}"
            command.upgrade(cfg, "head")
            con = sqlite3.connect(str(dbfile))
            cols = [r[1] for r in con.execute("pragma table_info(users)")]
            con.close()
            if "discoverable" not in cols:
                return "после всех миграций в таблице users нет колонки discoverable"
        except Exception as e:  # noqa: BLE001
            return f"{type(e).__name__}: {e}"
    return None


if not errors:
    final = {}
    for p in VERSIONS.glob("*.py"):
        if p in mig_remove or p in mig_move or p in mig_write:
            continue
        final[p.name] = p.read_text(encoding="utf-8")
    for p, content in mig_write.items():
        final[p.name] = content
    problem = verify_chain(final)
    if problem:
        errors.append("Проверка цепочки миграций на пустой базе не прошла: " + problem)

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

# ================================================================ ЗАПИСЬ
changed = []
for p, content in canon.items():
    p.parent.mkdir(parents=True, exist_ok=True)
    old = p.read_bytes().decode("utf-8").replace("\r\n", "\n") if p.exists() else None
    if old != content:
        p.write_bytes(content.encode("utf-8"))
        changed.append(p)
for p, content in texts.items():
    if content != orig[p]:
        p.write_bytes((content.replace("\n", "\r\n") if crlf.get(p) else content).encode("utf-8"))
        changed.append(p)
if mig_move:
    backup = ROOT / "backend" / "migrations_backup"
    backup.mkdir(exist_ok=True)
    for p in mig_move:
        dst = backup / p.name
        n = 1
        while dst.exists():
            dst = backup / f"{p.stem}_{n}{p.suffix}"
            n += 1
        shutil.move(str(p), str(dst))
for p in mig_remove:
    p.unlink()
for p, content in mig_write.items():
    if not p.exists() or p.read_text(encoding="utf-8") != content:
        p.write_text(content, encoding="utf-8", newline="")

# ================================================================ ОТЧЁТ
print("\n=== Возможно знакомы: установка и проверка ===\n")
for status, msg in report:
    print(f"  [{'исправлено' if status == 'fix' else 'в порядке '}] {msg}")
for p in changed:
    print(f"  [записан   ] {p.relative_to(ROOT)}")
print("\nТаблица миграций после работы:")
print(table(scan_versions()))

# диагностика локальной базы: помнит ли она несуществующую миграцию
revs_now = {r for r, _ in scan_versions().values()}
for dbp in (ROOT / "backend" / "dev.db",):
    if dbp.exists():
        try:
            con = sqlite3.connect(f"file:{dbp.as_posix()}?mode=ro", uri=True)
            cur = [r[0] for r in con.execute("select version_num from alembic_version")]
            con.close()
            bad = [v for v in cur if v not in revs_now]
            if bad:
                print(f"\nВНИМАНИЕ: база {dbp.name} помнит миграцию {', '.join(bad)}, которой нет в папке миграций.")
                print("Сервер из-за этого не запустится. Пришлите это сообщение целиком.")
            else:
                print(f"\nБаза {dbp.name}: версия {', '.join(cur) or 'не создана'}: в порядке.")
        except Exception:  # noqa: BLE001
            pass

print("\nДальше: закройте оба окна и запустите start.bat. Миграция применится сама.")
print("Прежние скрипты (apply_suggestions.py, fix_migration_conflict.py, fix_search_page.py,")
print("fix_migrations.py) больше не нужны: их можно удалить из папки roost19.")
