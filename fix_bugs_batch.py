#!/usr/bin/env python3
"""Исправление ошибок интерфейса: поля ввода, прокрутка под просмотром, Zalgo-текст, длинные строки, поиск.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python fix_bugs_batch.py

Что делает:
  1. Поля ввода везде: без полосы прокрутки и без рамки изменения размера, высота подстраивается
     под текст и сама сжимается после отправки (чат, комментарии, посты, настройки).
  2. Пока открыт просмотр фото/видео, история или окно, страница под ним не прокручивается.
  3. «Zalgo»-текст: больше трёх сочетающихся знаков подряд на букву убираются у всего,
     что приходит с сервера (посты, комментарии, сообщения, имена).
  4. Строка «Подобрано по вашим лайкам…» в рекомендациях переносится, а не уходит за экран;
     длинные слова без пробелов не вылезают за рамки.
  5. Поиск людей: минимум 2 символа (и на сайте, и на сервере).
Сначала проверяет всё в памяти; при неточности ничего не меняет. Повторный запуск безопасен.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
SRC = ROOT / "frontend" / "src"
if not SRC.is_dir() or not (ROOT / "backend" / "app").is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
warnings: list[str] = []
report: list[str] = []
texts: dict[Path, str] = {}
orig: dict[Path, str] = {}
crlf: dict[Path, bool] = {}
new_files: dict[Path, str] = {}


def load(rel: str, *, soft: bool = False):
    p = ROOT / rel
    if p not in texts:
        if not p.exists():
            (warnings if soft else errors).append(f"нет файла {rel}")
            return None
        raw = p.read_bytes().decode("utf-8")
        crlf[p] = "\r\n" in raw
        texts[p] = orig[p] = raw.replace("\r\n", "\n")
    return p


def patch_text(rel, old, new, *, marker, soft=False):
    p = load(rel, soft=soft)
    if p is None:
        return
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker.strip()[:46]})")
        return
    n = texts[p].count(old)
    if n != 1:
        (warnings if soft else errors).append(f"{rel}: фрагмент «{old.strip()[:60]}» найден {n} раз (нужно ровно 1)")
        return
    texts[p] = texts[p].replace(old, new)
    report.append(f"изменён:   {rel}")


def append_text(rel, block, *, marker):
    p = load(rel)
    if p is None:
        return
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  (стили исправлений)")
        return
    texts[p] = texts[p].rstrip("\n") + "\n" + block
    report.append(f"изменён:   {rel}")


def write_new(rel, content):
    new_files[ROOT / rel] = content.lstrip("\n")


# ================================================================ НОВЫЕ МОДУЛИ САЙТА
write_new("frontend/src/autosize.js", r'''
// Поля ввода растут по мере набора текста и сжимаются после отправки (в том числе когда
// текст меняется программно). Рамка ручного изменения размера и полоса прокрутки скрыты стилями.
const MAX_SHARE = 0.4; // не выше 40% высоты экрана

const num = (v) => parseFloat(v) || 0;

function fit(el) {
  if (!(el instanceof HTMLTextAreaElement) || el.dataset.noAutosize !== undefined) return;
  if (!el.isConnected) return;
  const style = getComputedStyle(el);
  if (style.display === "none") return;
  el.style.height = "auto";
  let height = el.scrollHeight;
  if (style.boxSizing === "border-box") height += num(style.borderTopWidth) + num(style.borderBottomWidth);
  else height -= num(style.paddingTop) + num(style.paddingBottom);
  const cap = Math.round(window.innerHeight * MAX_SHARE);
  el.style.height = `${Math.min(height, cap)}px`;
  // Полоса прокрутки нужна, только если текст не поместился даже в максимальную высоту
  el.style.overflowY = el.scrollHeight > el.clientHeight + 1 ? "auto" : "hidden";
}

function fitSoon(el) {
  requestAnimationFrame(() => fit(el));
}

document.addEventListener("input", (e) => fit(e.target), true);
document.addEventListener("focusin", (e) => fit(e.target), true);
window.addEventListener("resize", () => document.querySelectorAll("textarea").forEach(fit));

// React сбрасывает текст после отправки через textarea.value = "" и не вызывает событие input,
// поэтому следим за самим присваиванием.
const descriptor = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value");
if (descriptor && descriptor.set) {
  Object.defineProperty(HTMLTextAreaElement.prototype, "value", {
    ...descriptor,
    set(next) {
      descriptor.set.call(this, next);
      fitSoon(this);
    },
  });
}

// Поля, появившиеся на странице позже (окна, редактирование)
new MutationObserver((mutations) => {
  for (const m of mutations) {
    for (const node of m.addedNodes) {
      if (node.nodeType !== 1) continue;
      if (node.matches?.("textarea")) fitSoon(node);
      node.querySelectorAll?.("textarea").forEach(fitSoon);
    }
  }
}).observe(document.documentElement, { childList: true, subtree: true });
''')
write_new("frontend/src/scrollLock.js", r'''
// Пока открыт просмотр фото/видео, окно или история, страница под ними не прокручивается.
const OVERLAYS = ".modal-overlay, .lightbox, .pe-overlay, .story-overlay";

let locked = false;
function update() {
  const need = Boolean(document.querySelector(OVERLAYS));
  if (need !== locked) {
    locked = need;
    document.documentElement.classList.toggle("scroll-locked", need);
  }
}

new MutationObserver(update).observe(document.documentElement, { childList: true, subtree: true });
update();
''')
write_new("frontend/src/textSafe.js", r'''
// Защита от «Zalgo»-текста: не больше трёх сочетающихся знаков подряд на одну букву.
// Обычные тексты (в том числе русское «й», вьетнамский, тайский, арабский) это не затрагивает.
const MAX_MARKS = 3;
const HAS_MARK = /\p{M}/u;
const TOO_MANY = new RegExp(`(\\P{M})(\\p{M}{${MAX_MARKS + 1},})`, "gu");

export function squashMarks(text) {
  if (typeof text !== "string" || text.length < 4 || !HAS_MARK.test(text)) return text;
  return text
    .replace(/^\p{M}+/u, "")
    .replace(TOO_MANY, (_, base, marks) => base + Array.from(marks).slice(0, MAX_MARKS).join(""));
}

// Обходит ответ сервера и чистит все строки (меняет на месте: это свежий разобранный JSON)
export function cleanDeep(value) {
  if (typeof value === "string") return squashMarks(value);
  if (Array.isArray(value)) {
    for (let i = 0; i < value.length; i++) value[i] = cleanDeep(value[i]);
    return value;
  }
  if (value && typeof value === "object") {
    for (const key of Object.keys(value)) value[key] = cleanDeep(value[key]);
  }
  return value;
}
''')

# ================================================================ ПОДКЛЮЧЕНИЕ
patch_text(
    "frontend/src/main.jsx",
    'import "./styles.css";\n',
    'import "./styles.css";\nimport "./autosize.js";\nimport "./scrollLock.js";\n',
    marker='import "./autosize.js";',
)
patch_text(
    "frontend/src/api.js",
    'import { API_URL } from "./config.js";\n',
    'import { API_URL } from "./config.js";\nimport { cleanDeep } from "./textSafe.js";\n',
    marker='import { cleanDeep }',
)
patch_text(
    "frontend/src/api.js",
    "    throw new ApiError(response.status, errorMessage(data, response.status));\n  }\n  return data;\n}\n",
    "    throw new ApiError(response.status, errorMessage(data, response.status));\n  }\n  return cleanDeep(data); // убираем «Zalgo»-текст\n}\n",
    marker="return cleanDeep(data)",
)

# ================================================================ СТИЛИ
append_text(
    "frontend/src/styles.css",
    r'''
/* ---------- Исправления: поля ввода, прокрутка, текст ---------- */
/* Поля ввода: без полосы прокрутки и рамки ручного изменения размера (высоту подстраивает autosize.js) */
textarea,
.textarea {
  resize: none;
  scrollbar-width: none;
  -ms-overflow-style: none;
}
textarea::-webkit-scrollbar { display: none; width: 0; height: 0; }

/* Длинный текст и «слова без пробелов» не должны вылезать за рамки */
body { overflow-wrap: break-word; }
.card.rec-hint { flex-wrap: wrap; white-space: normal; }
.card.rec-hint > span { flex: 1 1 180px; min-width: 0; }

/* Пока открыт просмотр, история или окно, страница под ними не прокручивается */
html.scroll-locked,
html.scroll-locked body { overflow: hidden !important; overscroll-behavior: none; }
.modal-overlay, .lightbox, .pe-overlay, .story-overlay { overscroll-behavior: contain; }
''',
    marker="/* ---------- Исправления: поля ввода, прокрутка, текст ---------- */",
)

# ================================================================ ПОИСК: МИНИМУМ 2 СИМВОЛА
SP = "frontend/src/pages/SearchPage.jsx"
for old, new, marker in (
    ("    const q = query.trim();\n    if (!q) {\n      setResults([]);", "    const q = query.trim();\n    if (q.length < 2) {\n      setResults([]);", "if (q.length < 2) {"),
    ("{!loading && q && results.length === 0 && !error && (", "{!loading && q.length >= 2 && results.length === 0 && !error && (", "q.length >= 2 && results.length === 0"),
    ("{!q && maybe.length === 0 && (", "{q.length < 2 && maybe.length === 0 && (", "{q.length < 2 && maybe.length === 0"),
    ("{!q && maybe.length > 0 && (", "{q.length < 2 && maybe.length > 0 && (", "{q.length < 2 && maybe.length > 0"),
    ("            Начните вводить имя\n", "            Введите не меньше двух символов\n", "Введите не меньше двух символов"),
):
    patch_text(SP, old, new, marker=marker, soft=True)
patch_text(
    "backend/app/routers/users.py",
    "Query(min_length=1, max_length=64)",
    "Query(min_length=2, max_length=64)",
    marker="Query(min_length=2, max_length=64)",
    soft=True,
)

# ================================================================ ПРОВЕРКА И ЗАПИСЬ
for p, content in list(new_files.items()) + list(texts.items()):
    if p.suffix == ".py":
        try:
            compile(content, str(p), "exec")
        except SyntaxError as e:
            errors.append(f"{p.relative_to(ROOT)}: получился неверный Python (строка {e.lineno}): {e.msg}")

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

for p, content in new_files.items():
    p.parent.mkdir(parents=True, exist_ok=True)
    old = p.read_bytes().decode("utf-8").replace("\r\n", "\n") if p.exists() else None
    if old != content:
        p.write_bytes(content.encode("utf-8"))
for p, content in texts.items():
    if content != orig[p]:
        p.write_bytes((content.replace("\n", "\r\n") if crlf.get(p) else content).encode("utf-8"))

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
if warnings:
    print("\nНе удалось (это не страшно, остальное сделано):")
    for w in warnings:
        print("  -", w)
print("\nДальше: если start.bat запущен, обновите страницу (Ctrl+F5). Для поиска с 2 символами перезапустите бэкенд.")
