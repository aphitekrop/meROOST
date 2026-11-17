#!/usr/bin/env python3
"""Возвращает вкладки модерации в рабочее состояние (одна строка, на телефоне прокрутка).

Запуск из корня проекта (папка, где лежат backend и frontend):
    python restore_mod_tabs.py

Что делает: добавляет классу вкладок имя mod-tabs, эффект «активная вкладка видна» и стили.
Плюс у «Вашей истории», Enter на телефоне и всё остальное НЕ трогает.
Сначала проверяет всё в памяти; при любой неточности ничего не меняет. Повторный запуск безопасен.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "frontend" / "src").is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
report: list[str] = []


def read(rel):
    p = ROOT / rel
    if not p.exists():
        errors.append(f"нет файла {rel}")
        return p, "", False
    raw = p.read_bytes().decode("utf-8")
    return p, raw.replace("\r\n", "\n"), "\r\n" in raw


# ---------------------------------------------------------------- ModerationPage.jsx
mp, mod, mod_crlf = read("frontend/src/pages/ModerationPage.jsx")
new = mod
if 'className="tabs mod-tabs"' in new:
    report.append("ModerationPage.jsx: класс mod-tabs уже на месте")
else:
    hits = [i for i, l in enumerate(new.split("\n")) if l.strip() == '<div className="tabs">']
    if len(hits) != 1:
        errors.append(f'ModerationPage.jsx: строка <div className="tabs"> найдена {len(hits)} раз (нужно ровно 1). Пришлите файл.')
    else:
        new = new.replace('<div className="tabs">', '<div className="tabs mod-tabs">', 1)
        report.append("ModerationPage.jsx: класс mod-tabs возвращён")

if '.mod-tabs .tab.active")?.scrollIntoView' in new:
    report.append("ModerationPage.jsx: эффект прокрутки уже на месте")
else:
    lines = new.split("\n")
    hits = [i for i, l in enumerate(lines) if l.strip() == 'const { tab = "reports" } = useParams();']
    if len(hits) != 1:
        errors.append(f'ModerationPage.jsx: строка с useParams найдена {len(hits)} раз (нужно ровно 1). Пришлите файл.')
    else:
        i = hits[0]
        indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
        block = [
            "useEffect(() => {",
            '  document.querySelector(".mod-tabs .tab.active")?.scrollIntoView({ inline: "center", block: "nearest" });',
            "}, [tab]);",
        ]
        lines[i + 1 : i + 1] = [indent + l for l in block]
        new = "\n".join(lines)
        report.append("ModerationPage.jsx: эффект прокрутки возвращён")

# ---------------------------------------------------------------- styles.css
cp, css, css_crlf = read("frontend/src/styles.css")
css_new = css
CSS_MARK = "/* ---------- Вкладки модерации: в одну строку с прокруткой ---------- */"
if ".page-head .tabs.mod-tabs {" in css_new:
    report.append("styles.css: стили вкладок уже на месте")
else:
    css_new = css_new.rstrip("\n") + "\n\n" + r'''/* ---------- Вкладки модерации: в одну строку с прокруткой ---------- */
.page-head .tabs.mod-tabs {
  display: flex;
  flex-wrap: nowrap;
  gap: 6px;
  padding: 2px 0 4px;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scrollbar-width: none;
  -webkit-overflow-scrolling: touch;
  scroll-snap-type: x proximity;
}
.page-head .tabs.mod-tabs::-webkit-scrollbar { display: none; }
.page-head .tabs.mod-tabs .tab {
  flex: 0 0 auto;
  min-width: 0;
  padding: 9px 14px;
  gap: 7px;
  font-size: 14px;
  white-space: nowrap;
  border: 1px solid var(--border);
  border-radius: 999px;
  scroll-snap-align: start;
}
.page-head .tabs.mod-tabs .tab.active { border-color: transparent; }
.page-head .tabs.mod-tabs .tab svg { flex: none; }
'''
    report.append("styles.css: стили вкладок возвращены")

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

changed = False
for p, old, upd, crlf in ((mp, mod, new, mod_crlf), (cp, css, css_new, css_crlf)):
    if upd != old:
        out = upd.replace("\n", "\r\n") if crlf else upd
        p.write_bytes(out.encode("utf-8"))
        changed = True

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
if changed:
    print("\nДальше: обновите страницу (Ctrl+F5).")