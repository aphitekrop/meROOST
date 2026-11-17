#!/usr/bin/env python3
"""Добавляет синюю надпись «.beta» к логотипу (компонент Logo: шапка сайта, входы и регистрация).

Запуск из корня проекта (папка, где лежат backend и frontend):
    python add_beta_badge.py

Правит два файла: frontend/src/components/Layout.jsx и frontend/src/styles.css.
Сначала проверяет всё в памяти; при любой неточности ничего не меняет. Повтор безопасен.
Если логотип встречается ещё где-то отдельно (не через компонент Logo), скрипт покажет эти файлы.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
SRC = ROOT / "frontend" / "src"
if not SRC.is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
report: list[str] = []


def read(p):
    raw = p.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" in raw


layout = SRC / "components" / "Layout.jsx"
css_path = SRC / "styles.css"
for p in (layout, css_path):
    if not p.exists():
        errors.append(f"нет файла {p.relative_to(ROOT)}")

if not errors:
    text, text_crlf = read(layout)
    new_text = text
    if "logo-beta" in new_text:
        report.append("Layout.jsx: надпись уже добавлена")
    else:
        old = (
            '      <img className="logo-mark" src="/icons/logo.svg" alt="" width="32" height="32" />\n'
            "      {APP_NAME}\n"
            "    </Link>\n"
        )
        new = (
            '      <img className="logo-mark" src="/icons/logo.svg" alt="" width="32" height="32" />\n'
            '      <span className="logo-text">\n'
            "        {APP_NAME}\n"
            '        <span className="logo-beta">.beta</span>\n'
            "      </span>\n"
            "    </Link>\n"
        )
        if new_text.count(old) != 1:
            errors.append("Layout.jsx: компонент Logo выглядит иначе, чем я его знаю. Пришлите файл.")
        else:
            new_text = new_text.replace(old, new)
            report.append("Layout.jsx: к названию добавлена надпись .beta")

    css, css_crlf = read(css_path)
    new_css = css
    MARK = "/* ---------- Надпись .beta у логотипа ---------- */"
    if MARK in new_css:
        report.append("styles.css: стиль надписи уже есть")
    else:
        new_css = new_css.rstrip("\n") + "\n\n" + MARK + r"""
.logo-text { display: inline-flex; align-items: flex-start; }
.logo-beta {
  margin-left: 2px;
  margin-top: 0.1em;
  font-size: 0.5em;
  font-weight: 700;
  letter-spacing: 0;
  color: var(--primary-strong);
}
"""
        report.append("styles.css: добавлен стиль надписи")

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

for p, old, upd, crlf in ((layout, text, new_text, text_crlf), (css_path, css, new_css, css_crlf)):
    if upd != old:
        p.write_bytes((upd.replace("\n", "\r\n") if crlf else upd).encode("utf-8"))

# Другие места, где логотип нарисован отдельно от компонента Logo
others = []
for p in list(SRC.rglob("*.jsx")) + [ROOT / "frontend" / "index.html"]:
    if p == layout or not p.exists():
        continue
    t = p.read_text(encoding="utf-8", errors="ignore")
    if "icons/logo.svg" in t or 'className="logo"' in t:
        others.append(str(p.relative_to(ROOT)))

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
if others:
    print("\nЛоготип нарисован отдельно ещё в этих файлах (там надпись не появится, пришлите их, если нужно):")
    for o in others:
        print("  -", o)
print("\nДальше: обновите страницу (Ctrl+F5).")
