#!/usr/bin/env python3
"""Посты: название у каждой записи, сворачивание длинного текста («Читать дальше») и дизлайки.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python install_posts_upgrade.py

Что делает:
  - у каждого поста можно указать необязательное название (отдельная жирная строка);
  - текст длиннее трёх строк сворачивается, под ним серая кнопка «Читать дальше»;
    на странице самой записи текст виден целиком;
  - кнопка «не нравится» рядом с лайком. Количество дизлайков видят ТОЛЬКО модераторы и админ.
    Дизлайк снимает лайк (и наоборот), а для рекомендаций работает как «Не интересно»:
    запись пропадает из рекомендаций, автор и похожие записи получают минус;
  - сервер: новые колонки у постов и таблица дизлайков (миграция, номер определяется сам).
ПЕРЕД записью проверяет всю цепочку миграций на пустой временной базе. Если что-то не подошло
к вашему коду, ничего не меняется и скрипт пишет, что именно. Повторный запуск безопасен.
"""
import gc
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

POSTBODY = r'''
// Значок «не нравится» (рисуем сами, чтобы не зависеть от набора иконок)
function ThumbDownIcon({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zm7-13h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17" />
    </svg>
  );
}

// Название (если есть) и текст записи. Длинный текст сворачивается до трёх строк,
// под ним серая кнопка «Читать дальше»; на странице самой записи текст показан целиком.
function PostBody({ post, expanded = false }) {
  const [open, setOpen] = useState(false);
  const [clamped, setClamped] = useState(false);
  const textRef = useRef(null);
  const full = expanded || open;

  useLayoutEffect(() => {
    const el = textRef.current;
    if (!el || full) return undefined;
    const check = () => setClamped(el.scrollHeight > el.clientHeight + 1);
    check();
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(check);
    observer.observe(el);
    return () => observer.disconnect();
  }, [post.text, full]);

  if (!post.title && !post.text) return null;
  return (
    <>
      {post.title && <h3 className="post-title">{post.title}</h3>}
      {post.text && (
        <p ref={textRef} className={`post-text ${full ? "" : "post-text-clamp"}`}>
          {post.text}
        </p>
      )}
      {post.text && !full && clamped && (
        <button type="button" className="read-more" onClick={() => setOpen(true)}>
          Читать дальше
        </button>
      )}
    </>
  );
}

'''

errors: list[str] = []
report: list[tuple[str, str]] = []
texts: dict[Path, str] = {}
orig: dict[Path, str] = {}
crlf: dict[Path, bool] = {}


def ok(msg):
    report.append(("ok", msg))


def fixed(msg):
    report.append(("fix", msg))


def load(rel: str) -> Path:
    p = ROOT / rel
    if p not in texts:
        if not p.exists():
            errors.append(f"нет файла {rel}")
            texts[p] = orig[p] = ""
            crlf[p] = False
        else:
            raw = p.read_bytes().decode("utf-8")
            crlf[p] = "\r\n" in raw
            texts[p] = orig[p] = raw.replace("\r\n", "\n")
    return p


def class_range(rel, header):
    p = load(rel)
    lines = texts[p].split("\n")
    start = next((i for i, l in enumerate(lines) if l.startswith(header)), None)
    if start is None:
        errors.append(f"{rel}: не найден «{header}»")
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("class ")), len(lines))
    return start, end


def insert_after(rel, predicate, new_lines, what, rng=None):
    """Вставляет строки после единственной подходящей строки (в файле или в диапазоне строк)."""
    p = load(rel)
    lines = texts[p].split("\n")
    lo, hi = rng if rng else (0, len(lines))
    hits = [i for i in range(lo, hi) if predicate(lines[i].strip())]
    if len(hits) != 1:
        errors.append(f"{rel}: для «{what}» нужная строка найдена {len(hits)} раз (нужно ровно 1). Пришлите файл.")
        return False
    i = hits[0]
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    lines[i + 1 : i + 1] = [(indent + l) if l else l for l in new_lines]
    texts[p] = "\n".join(lines)
    return True


def insert_before(rel, predicate, new_lines, what):
    p = load(rel)
    lines = texts[p].split("\n")
    hits = [i for i, l in enumerate(lines) if predicate(l.strip())]
    if len(hits) != 1:
        errors.append(f"{rel}: для «{what}» нужная строка найдена {len(hits)} раз (нужно ровно 1). Пришлите файл.")
        return False
    i = hits[0]
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    lines[i:i] = [(indent + l) if l else l for l in new_lines]
    texts[p] = "\n".join(lines)
    return True


def replace_line(rel, predicate, new_lines, what):
    p = load(rel)
    lines = texts[p].split("\n")
    hits = [i for i, l in enumerate(lines) if predicate(l.strip())]
    if len(hits) != 1:
        errors.append(f"{rel}: для «{what}» нужная строка найдена {len(hits)} раз (нужно ровно 1). Пришлите файл.")
        return False
    i = hits[0]
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    lines[i : i + 1] = [(indent + l) if l else l for l in new_lines]
    texts[p] = "\n".join(lines)
    return True


def replace_text(rel, old, new, what):
    p = load(rel)
    if texts[p].count(old) != 1:
        errors.append(f"{rel}: для «{what}» фрагмент найден {texts[p].count(old)} раз (нужно ровно 1). Пришлите файл.")
        return False
    texts[p] = texts[p].replace(old, new)
    return True


def has(rel, needle):
    p = load(rel)
    return needle in texts[p]


# ================================================================ СЕРВЕР: МОДЕЛИ
M = "backend/app/models.py"
rng = class_range(M, "class Post(")
if rng:
    body = "\n".join(texts[load(M)].split("\n")[rng[0] : rng[1]])
    if re.search(r"^\s+title\s*:\s*Mapped\[str\]", body, re.M):
        ok("models.py: у поста есть title")
    elif insert_after(M, lambda s: s == 'text: Mapped[str] = mapped_column(Text, default="")',
                      ['title: Mapped[str] = mapped_column(String(120), default="", server_default="")  # название записи'],
                      "Post.title", rng):
        fixed("models.py: добавлено Post.title")
    rng = class_range(M, "class Post(")
    body = "\n".join(texts[load(M)].split("\n")[rng[0] : rng[1]])
    if re.search(r"^\s+dislikes_count\s*:", body, re.M):
        ok("models.py: у поста есть dislikes_count")
    elif insert_after(M, lambda s: s.startswith("reposts_count: Mapped[int]"),
                      ['dislikes_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # видят только модераторы'],
                      "Post.dislikes_count", rng):
        fixed("models.py: добавлено Post.dislikes_count")
if "class PostDislike(Base)" in texts[load(M)]:
    ok("models.py: таблица дизлайков на месте")
else:
    texts[load(M)] = texts[load(M)].rstrip("\n") + "\n" + r'''


# ---------- Дизлайки записей ----------


class PostDislike(Base):
    """«Не нравится». Количество видят только модераторы; для рекомендаций работает как «Не интересно»."""

    __tablename__ = "post_dislikes"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
'''
    fixed("models.py: добавлена таблица PostDislike")

# ================================================================ СЕРВЕР: СХЕМЫ
S = "backend/app/schemas.py"
rng = class_range(S, "class PostCreate(")
if rng:
    body = "\n".join(texts[load(S)].split("\n")[rng[0] : rng[1]])
    if re.search(r"^\s+title\s*:", body, re.M):
        ok("schemas.py: PostCreate принимает title")
    elif insert_after(S, lambda s: s == 'text: str = Field(default="", max_length=4000)',
                      ['title: str = Field(default="", max_length=120)  # необязательное название'],
                      "PostCreate.title", rng):
        fixed("schemas.py: PostCreate.title")
rng = class_range(S, "class PostOut(")
if rng:
    body = "\n".join(texts[load(S)].split("\n")[rng[0] : rng[1]])
    if re.search(r"^\s+title\s*:", body, re.M):
        ok("schemas.py: PostOut отдаёт title")
    elif insert_after(S, lambda s: s == "text: str", ['title: str = ""'], "PostOut.title", rng):
        fixed("schemas.py: PostOut.title")
    rng = class_range(S, "class PostOut(")
    body = "\n".join(texts[load(S)].split("\n")[rng[0] : rng[1]])
    if re.search(r"^\s+dislikes_count\s*:", body, re.M):
        ok("schemas.py: PostOut отдаёт disliked_by_me и dislikes_count")
    elif insert_after(S, lambda s: s == "liked_by_me: bool",
                      ["disliked_by_me: bool = False",
                       "dislikes_count: int | None = None  # только для модераторов, остальным null"],
                      "PostOut.dislikes", rng):
        fixed("schemas.py: PostOut.disliked_by_me, dislikes_count")

# ================================================================ СЕРВЕР: СЕРИАЛИЗАЦИЯ ПОСТОВ
SV = "backend/app/services/posts.py"
if has(SV, "PostDislike"):
    ok("services/posts.py: дизлайки уже подключены")
else:
    replace_text(SV, "from app.models import CommunityMember, Follow, Like, Post, User",
                 "from app.models import CommunityMember, Follow, Like, Post, PostDislike, User", "импорт PostDislike")
    insert_after(SV, lambda s: s == "liked: set[int] = set()", ["disliked: set[int] = set()"], "disliked: set")
    insert_after(SV, lambda s: s == "liked = set(rows.all())",
                 ["rows = await db.scalars(",
                  "    select(PostDislike.post_id).where(PostDislike.user_id == viewer.id, PostDislike.post_id.in_(ids))",
                  ")",
                  "disliked = set(rows.all())"], "disliked_by_me")
    insert_after(SV, lambda s: s == "liked_by_me=p.id in liked,",
                 ["title=p.title,",
                  "disliked_by_me=p.id in disliked,",
                  "dislikes_count=p.dislikes_count if viewer is not None and viewer.is_moderator else None,"],
                 "поля в ответе")
    fixed("services/posts.py: название и дизлайки в ответе")

# ================================================================ СЕРВЕР: ЭНДПОИНТЫ
R = "backend/app/routers/posts.py"
if has(R, "/dislike"):
    ok("routers/posts.py: дизлайки уже подключены")
else:
    replace_text(R, "from app.models import Comment, Community, Like, Media, Post, PostView, RecFeedback, post_media",
                 "from app.models import Comment, Community, Like, Media, Post, PostDislike, PostView, RecFeedback, post_media",
                 "импорт PostDislike")
    replace_line(R, lambda s: s == "text=data.text.strip(),", ["text=data.text.strip(),", "title=data.title.strip(),"], "название при создании")
    insert_before(R, lambda s: s == "# ---------- Посты ----------", [
        "async def _remove_dislike(db: DB, user_id: int, post_id: int) -> None:",
        '    """Снимает дизлайк и связанный с ним минус в рекомендациях."""',
        "    result = await db.execute(",
        "        delete(PostDislike).where(PostDislike.user_id == user_id, PostDislike.post_id == post_id)",
        "    )",
        "    if result.rowcount:",
        "        await _change_counter(db, post_id, Post.dislikes_count, -1)",
        "        await db.execute(delete(RecFeedback).where(RecFeedback.user_id == user_id, RecFeedback.post_id == post_id))",
        "",
        "",
    ], "вспомогательная функция")
    insert_before(R, lambda s: s == "if await db.get(Like, (me.id, post_id)) is None:",
                  ["await _remove_dislike(db, me.id, post_id)  # лайк снимает дизлайк"], "лайк снимает дизлайк")
    insert_before(R, lambda s: s == "# ---------- Комментарии ----------", [
        "# ---------- Дизлайки ----------",
        "# Количество видят только модераторы (PostOut.dislikes_count). Дизлайк работает как «Не интересно»:",
        "# запись пропадает из рекомендаций, автор и похожие записи получают минус.",
        "",
        '@router.post("/{post_id}/dislike", response_model=PostOut)',
        "async def dislike_post(post_id: int, me: CurrentUser, db: DB):",
        "    post = await _get_post_or_404(db, post_id)",
        "    await ensure_post_visible(db, me, post)",
        "    if post.author_id == me.id:",
        '        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Свою запись нельзя дизлайкнуть")',
        "    if await is_blocked(db, me.id, post.author_id):",
        '        raise HTTPException(status.HTTP_403_FORBIDDEN, "Вы не можете оценивать записи этого автора")',
        "    if await db.get(PostDislike, (me.id, post_id)) is None:",
        "        db.add(PostDislike(user_id=me.id, post_id=post_id))",
        "        await _change_counter(db, post_id, Post.dislikes_count, +1)",
        "        liked = await db.execute(delete(Like).where(Like.user_id == me.id, Like.post_id == post_id))",
        "        if liked.rowcount:  # дизлайк снимает лайк",
        "            await _change_counter(db, post_id, Post.likes_count, -1)",
        '            await notifications.withdraw(db, user_id=post.author_id, actor_id=me.id, type="like", post_id=post_id)',
        "        if await db.get(RecFeedback, (me.id, post_id)) is None:",
        "            db.add(RecFeedback(user_id=me.id, post_id=post_id))",
        "        try:",
        "            await db.commit()",
        "        except IntegrityError:",
        "            await db.rollback()",
        "    post = await get_post(db, post_id)",
        "    return (await serialize_posts(db, [post], me))[0]",
        "",
        "",
        '@router.delete("/{post_id}/dislike", response_model=PostOut)',
        "async def undislike_post(post_id: int, me: CurrentUser, db: DB):",
        "    await _get_post_or_404(db, post_id)",
        "    await _remove_dislike(db, me.id, post_id)",
        "    await db.commit()",
        "    post = await get_post(db, post_id)",
        "    return (await serialize_posts(db, [post], me))[0]",
        "",
        "",
    ], "эндпоинты дизлайков")
    fixed("routers/posts.py: название при создании, эндпоинты дизлайков, лайк снимает дизлайк")

# ================================================================ САЙТ
A = "frontend/src/api.js"
if has(A, "undislike:"):
    ok("api.js: методы дизлайка на месте")
else:
    replace_text(A, 'audience = null) =>', 'audience = null, title = "") =>', "параметр title в createPost")
    replace_text(A, "community_id: communityId, audience }", "community_id: communityId, audience, title }", "title в теле createPost")
    insert_after(A, lambda s: s.startswith("unlike:"), [
        'dislike: (id) => request(`/posts/${id}/dislike`, { method: "POST" }),',
        'undislike: (id) => request(`/posts/${id}/dislike`, { method: "DELETE" }),',
    ], "методы дизлайка")
    fixed("api.js: createPost принимает название, добавлены dislike/undislike")

C = "frontend/src/components/Composer.jsx"
if has(C, "composer-title"):
    ok("Composer.jsx: поле названия на месте")
else:
    insert_after(C, lambda s: s == 'const [text, setText] = useState("");', ['const [title, setTitle] = useState("");'], "состояние title")
    replace_text(C, "api.createPost(value, null, mediaIds, communityId, hasVideo ? audience : null)",
                 "api.createPost(value, null, mediaIds, communityId, hasVideo ? audience : null, title.trim())", "отправка названия")
    insert_after(C, lambda s: s == 'setText("");', ['setTitle("");'], "очистка названия")
    insert_before(C, lambda s: s == "<textarea", [
        "<input",
        '  className="input composer-title"',
        '  placeholder="Название (необязательно)"',
        "  value={title}",
        "  maxLength={120}",
        "  onChange={(e) => setTitle(e.target.value)}",
        "/>",
    ], "поле названия")
    fixed("Composer.jsx: поле «Название»")

P = "frontend/src/components/PostCard.jsx"
if has(P, "function PostBody"):
    ok("PostCard.jsx: сворачивание и дизлайк на месте")
else:
    replace_text(P, 'import { useState } from "react";\n', 'import { useLayoutEffect, useRef, useState } from "react";\n', "импорт react")
    insert_before(P, lambda s: s == "export default function PostCard({", POSTBODY.rstrip("\n").split("\n") + ["", ""], "компоненты")
    insert_after(P, lambda s: s == "const [likeBusy, setLikeBusy] = useState(false);",
                 ["const [dislikeBusy, setDislikeBusy] = useState(false);"], "состояние дизлайка")
    insert_before(P, lambda s: s == "async function repost() {", [
        "async function toggleDislike() {",
        "  if (dislikeBusy) return;",
        "  setDislikeBusy(true);",
        "  const was = post.disliked_by_me;",
        "  const staff = post.dislikes_count != null; // количество знают только модераторы",
        "  // Дизлайк снимает лайк",
        "  onChange({",
        "    ...post,",
        "    disliked_by_me: !was,",
        "    liked_by_me: was ? post.liked_by_me : false,",
        "    likes_count: !was && post.liked_by_me ? post.likes_count - 1 : post.likes_count,",
        "    dislikes_count: staff ? post.dislikes_count + (was ? -1 : 1) : post.dislikes_count,",
        "  });",
        "  try {",
        "    onChange(await (was ? api.undislike(post.id) : api.dislike(post.id)));",
        "  } catch (e) {",
        "    onChange(post);",
        "    toast(e.message);",
        "  } finally {",
        "    setDislikeBusy(false);",
        "  }",
        "}",
        "",
    ], "функция дизлайка")
    replace_line(P, lambda s: s == '{post.text && <p className="post-text">{post.text}</p>}',
                 ["<PostBody post={post} expanded={commentsOpen} />"], "текст записи")
    replace_line(P, lambda s: s == '{original.text && <p className="post-text">{original.text}</p>}',
                 ["<PostBody post={original} expanded={commentsOpen} />"], "текст оригинала репоста")
    insert_before(P, lambda s: s == '<button className="action" onClick={() => setShowComments((v) => !v)} title="Комментарии">', [
        "{post.author.id !== me.id && (",
        "  <button",
        '    className={`action ${post.disliked_by_me ? "disliked" : ""}`}',
        "    onClick={toggleDislike}",
        "    disabled={dislikeBusy}",
        "    aria-pressed={post.disliked_by_me}",
        '    title="Не нравится"',
        "  >",
        "    <ThumbDownIcon size={18} />",
        "    {post.dislikes_count > 0 && post.dislikes_count}",
        "  </button>",
        ")}",
    ], "кнопка дизлайка")
    fixed("PostCard.jsx: название, «Читать дальше», кнопка «не нравится»")

CSS_FILE = "frontend/src/styles.css"
CSS_MARK = "/* ---------- Посты: название, «Читать дальше», дизлайк ---------- */"
if has(CSS_FILE, CSS_MARK):
    ok("styles.css: стили постов на месте")
else:
    texts[load(CSS_FILE)] = texts[load(CSS_FILE)].rstrip("\n") + "\n\n" + CSS_MARK + r'''
.post-title { margin: 10px 0 0; font-size: calc(17px * var(--ts, 1)); font-weight: 700; line-height: 1.3; overflow-wrap: anywhere; }
.post-title + .post-text { margin-top: 4px; }
.post-text-clamp { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.read-more {
  margin-top: 4px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--text-muted);
  font: inherit;
  font-size: calc(14px * var(--ts, 1));
  cursor: pointer;
}
.read-more:hover { text-decoration: underline; }
.action.disliked { color: var(--danger); }
.action.disliked:hover { background: var(--danger-soft); color: var(--danger); }
.action.disliked svg { fill: currentColor; }
.composer-title { margin-bottom: 6px; font-weight: 600; }
'''
    fixed("styles.css: стили названия, «Читать дальше», дизлайка")

# ================================================================ МИГРАЦИИ
TEMPLATE = r'''"""post titles and dislikes

Revision ID: @REV@
Revises: @DOWN@
Create Date: 2026-11-09
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "@REV@"
down_revision: str | None = "@DOWN@"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("posts")}
    if "title" not in columns:
        op.add_column("posts", sa.Column("title", sa.String(length=120), nullable=False, server_default=""))
    if "dislikes_count" not in columns:
        op.add_column("posts", sa.Column("dislikes_count", sa.Integer(), nullable=False, server_default="0"))
    if "post_dislikes" not in inspector.get_table_names():
        op.create_table(
            "post_dislikes",
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("post_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["post_id"], ["posts.id"], name=op.f("fk_post_dislikes_post_id_posts"), ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["user_id"], ["users.id"], name=op.f("fk_post_dislikes_user_id_users"), ondelete="CASCADE"
            ),
            sa.PrimaryKeyConstraint("user_id", "post_id", name=op.f("pk_post_dislikes")),
        )
        op.create_index(op.f("ix_post_dislikes_post_id"), "post_dislikes", ["post_id"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "post_dislikes" in inspector.get_table_names():
        op.drop_index(op.f("ix_post_dislikes_post_id"), table_name="post_dislikes")
        op.drop_table("post_dislikes")
    columns = {c["name"] for c in inspector.get_columns("posts")}
    with op.batch_alter_table("posts") as batch:
        if "dislikes_count" in columns:
            batch.drop_column("dislikes_count")
        if "title" in columns:
            batch.drop_column("title")
'''

ENV_PY = r'''
from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

# NullPool + dispose: после проверки файл базы не остаётся занятым (важно для Windows)
engine = create_engine(context.config.get_main_option("sqlalchemy.url"), poolclass=NullPool)
try:
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=None, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
'''

REV = re.compile(r'^revision(?:\s*:\s*[^=]+)?\s*=\s*"([^"]+)"', re.M)
DOWN = re.compile(r'^down_revision(?:\s*:\s*[^=]+)?\s*=\s*(?:"([^"]+)"|None)', re.M)
TAG = "post_titles_dislikes"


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
mine_all = [p for p in info if TAG in p.name]
others = {p: v for p, v in info.items() if p not in mine_all}
other_revs = [r for r, _ in others.values()]
other_dup = sorted({r for r in other_revs if other_revs.count(r) > 1})
heads_o = sorted(set(other_revs) - {d for _, d in others.values() if d})
mig_write: dict[Path, str] = {}
mig_remove: list[Path] = []
mig_move: list[Path] = []
if other_dup or len(heads_o) != 1:
    errors.append(
        "Среди остальных миграций путаница (не из-за этой установки): "
        f"повторяющиеся номера: {', '.join(other_dup) or 'нет'}; голов: {len(heads_o)} ({', '.join(heads_o)}). "
        "Таблица миграций:\n" + table(info)
    )
else:
    head = heads_o[0]
    keep = max(mine_all, key=lambda p: (int(info[p][0]) if info[p][0].isdigit() else -1, p.name)) if mine_all else None
    mig_move = [p for p in mine_all if p != keep]
    numbers = [int(r) for r in other_revs if r.isdigit()]
    if keep is not None and info[keep][0] not in other_revs and info[keep][1] == head:
        new_rev = info[keep][0]
    else:
        new_rev = f"{max(numbers) + 1:04d}"
    new_text = TEMPLATE.replace("@REV@", new_rev).replace("@DOWN@", head)
    target = VERSIONS / f"20261109_{new_rev}_{TAG}.py" if keep is None else keep.with_name(re.sub(r"_\d{4}_", f"_{new_rev}_", keep.name, count=1))
    if keep is not None and target != keep:
        mig_remove.append(keep)
    if target != keep and target.exists():
        errors.append(f"миграции: файл {target.name} уже существует. Таблица:\n" + table(info))
    mig_write[target] = new_text
    if keep is not None and target == keep and keep.read_text(encoding="utf-8").replace("\r\n", "\n") == new_text and not mig_move:
        ok(f"миграция: {keep.name} в порядке (номер {new_rev}, после {head})")
    else:
        fixed(f"миграция: {target.name} (номер {new_rev}, после {head})")

# ================================================================ ПРОВЕРКА ДО ЗАПИСИ
for p, content in list(texts.items()) + list(mig_write.items()):
    if p.suffix == ".py":
        try:
            compile(content, str(p), "exec")
        except SyntaxError as e:
            errors.append(f"{p.relative_to(ROOT)}: получился неверный Python (строка {e.lineno}): {e.msg}")


def verify_chain(final_files):
    try:
        from alembic import command
        from alembic.config import Config
        from alembic.script import ScriptDirectory
    except Exception:
        return None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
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
            cols = [r[1] for r in con.execute("pragma table_info(posts)")]
            tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
            con.close()
            if "title" not in cols or "dislikes_count" not in cols or "post_dislikes" not in tabs:
                return "после всех миграций нет нужных колонок или таблицы дизлайков"
        except Exception as e:  # noqa: BLE001
            return f"{type(e).__name__}: {e}"
        finally:
            gc.collect()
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
        changed.append(p)

print("\n=== Посты: название, «Читать дальше», дизлайки ===\n")
for status, msg in report:
    print(f"  [{'исправлено' if status == 'fix' else 'в порядке '}] {msg}")
for p in changed:
    print(f"  [записан   ] {p.relative_to(ROOT)}")
print("\nТаблица миграций после работы:")
print(table(scan_versions()))
revs_now = {r for r, _ in scan_versions().values()}
dbp = ROOT / "backend" / "dev.db"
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
print("\nДальше: закройте оба окна и запустите start.bat (миграция применится сама).")
