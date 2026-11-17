#!/usr/bin/env python3
"""Roost: чат на весь экран на телефоне (как в Telegram) + список чатов без «вылетов».

Запуск из корня проекта (папка, где лежат backend и frontend):
    python apply_roost_fullscreen_chat.py

Что исправляется (только телефон, ширина экрана до 720 пикселей; на компьютере ничего не меняется):
  1) Открытый чат занимает весь экран: верхней плашки с логотипом и нижних вкладок нет,
     вернуться в список можно стрелкой «назад» в шапке чата. Поле ввода поднимается над
     клавиатурой на Android и на iPhone. Отступы под «чёлку» и полосу жестов учтены.
  2) Список чатов больше не вылезает за край экрана: длинные превью сообщений
     обрезаются многоточием, имя и время остаются на месте.

Меняются: frontend/src/styles.css (в конец добавляется блок) и frontend/src/appearance.js
(одна строка подключения); создаётся frontend/src/chatViewport.js.
Сначала проверяется всё в памяти, при любой неточности ничего не записывается.
Повторный запуск безопасен.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
SRC = ROOT / "frontend" / "src"
if not SRC.is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
report: list[str] = []

CSS_MARK = "/* ---------- Чат на весь экран (телефон) ---------- */"
CSS_BLOCK = f"""
{CSS_MARK}
@media (max-width: 720px) {{
  /* Список чатов: колонка не может стать шире экрана, длинный текст обрезается «…» */
  .messenger {{ grid-template-columns: minmax(0, 1fr); }}
  .conv-pane,
  .conv-list,
  .conv-item,
  .conv-body,
  .conv-top,
  .conv-bottom {{ min-width: 0; }}
  .conv-list {{ overflow-x: hidden; }}
  .conv-name,
  .conv-preview {{ min-width: 0; flex: 1 1 auto; }}

  /* Открытый чат закрывает верхнюю плашку и нижние вкладки (слой выше них, ниже окон и тостов) */
  .messenger.has-active {{
    position: fixed;
    top: var(--vvt, 0px);
    left: 0;
    right: 0;
    bottom: auto;
    height: var(--vvh, 100dvh);
    margin: 0;
    z-index: 45;
    border: 0;
    border-radius: 0;
    box-shadow: none;
    background: var(--chat-bg);
  }}
  .messenger.has-active .chat-header {{ padding-top: calc(10px + env(safe-area-inset-top, 0px)); }}
  .messenger.has-active .chat-composer {{ padding-bottom: calc(10px + env(safe-area-inset-bottom, 0px)); }}
  /* Когда выехала клавиатура, отступ под полосу жестов не нужен */
  :root[data-kb] .messenger.has-active .chat-composer {{ padding-bottom: 10px; }}
  /* Страница под чатом не прокручивается */
  body:has(.messenger.has-active) {{ overflow: hidden; }}
}}
"""

VIEWPORT_JS = """// Телефон: чат на весь экран подстраивается под клавиатуру.
// visualViewport сообщает, сколько экрана реально видно (клавиатура его уменьшает).
// Значения кладутся в --vvh (высота) и --vvt (сдвиг сверху); стили чата их используют.
// Если браузер не умеет visualViewport, чат остаётся высотой в экран (100dvh).
const root = document.documentElement;
const vv = window.visualViewport;

function update() {
  if (!vv || vv.scale > 1.01) return; // при увеличении пальцами ничего не пересчитываем
  root.style.setProperty("--vvh", `${Math.round(vv.height)}px`);
  root.style.setProperty("--vvt", `${Math.round(vv.offsetTop)}px`);
  if (window.innerHeight - vv.height > 120) root.dataset.kb = "1";
  else delete root.dataset.kb;
}

if (vv) {
  vv.addEventListener("resize", update);
  vv.addEventListener("scroll", update);
  update();
}
"""

# ---------------------------------------------------------------- проверки и подготовка
css_path = SRC / "styles.css"
app_path = SRC / "appearance.js"
for p in (css_path, app_path):
    if not p.is_file():
        errors.append(f"нет файла {p.relative_to(ROOT)}")

css_new = app_new = None
css_crlf = app_crlf = False
if not errors:
    raw = css_path.read_bytes().decode("utf-8-sig")
    css_crlf = "\r\n" in raw
    css_text = raw.replace("\r\n", "\n")
    for needed in (".messenger.has-active", ".chat-composer", ".conv-preview"):
        if needed not in css_text:
            errors.append(f"в styles.css нет «{needed}»: это не тот файл, который я видел.")
    if CSS_MARK in css_text:
        report.append("уже есть:  styles.css  (чат на весь экран)")
    else:
        css_new = css_text.rstrip("\n") + "\n" + CSS_BLOCK
        report.append("изменён:   frontend/src/styles.css")

    raw = app_path.read_bytes().decode("utf-8-sig")
    app_crlf = "\r\n" in raw
    app_text = raw.replace("\r\n", "\n")
    if 'import "./chatViewport.js";' in app_text:
        report.append("уже есть:  appearance.js  (подключение chatViewport.js)")
    else:
        anchor = 'import { useEffect, useState } from "react";'
        if app_text.count(anchor) != 1:
            errors.append("в appearance.js не нашёл строку import { useEffect, useState } from \"react\"; (нужна ровно одна).")
        else:
            app_new = app_text.replace(anchor, anchor + '\nimport "./chatViewport.js"; // чат на весь экран: высота под клавиатуру', 1)
            report.append("изменён:   frontend/src/appearance.js")

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

# ---------------------------------------------------------------- запись
if css_new is not None:
    backup = css_path.with_name("styles.css.bak-fullscreen-chat")
    if not backup.exists():
        backup.write_bytes(css_path.read_bytes())
    css_path.write_bytes((css_new.replace("\n", "\r\n") if css_crlf else css_new).encode("utf-8"))
if app_new is not None:
    app_path.write_bytes((app_new.replace("\n", "\r\n") if app_crlf else app_new).encode("utf-8"))
vp = SRC / "chatViewport.js"
existed = vp.exists()
vp.write_bytes(VIEWPORT_JS.encode("utf-8"))
report.append(("обновлён:  " if existed else "создан:    ") + "frontend/src/chatViewport.js")

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
print("\nДальше: обновите страницу на телефоне (если сайт открыт через npm run dev, перезапускать start.bat не нужно).")
