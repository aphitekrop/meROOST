#!/usr/bin/env python3
"""Чинит меню «⋯» у сообщений (и все такие меню на сайте): они уезжали под сообщения.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python fix_message_menu.py

Причина: список меню был вложен прямо в ленту сообщений, и последующие сообщения
перекрывали его, а у края экрана он обрезался. Теперь список рисуется поверх страницы
(отдельным слоем), встаёт рядом с кнопкой, не вылезает за экран и при нехватке места
раскрывается вверх. Закрывается касанием вне меню, прокруткой и клавишей Esc.

Правит: frontend/src/components/Controls.jsx и frontend/src/styles.css.
Сначала проверяет всё в памяти; при любой неточности ничего не меняет. Повтор безопасен.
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


NEW_MENU = r'''// Выпадающее меню «⋯». items = [{label, onClick, danger}]
// Список рисуется поверх страницы (портал в body, position: fixed): так его не обрезает
// и не перекрывает лента сообщений, а у нижнего края экрана он раскрывается вверх.
export function Menu({ items, label = "Ещё", align = "right" }) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState(null);
  const btnRef = useRef(null);
  const listRef = useRef(null);

  const place = useCallback(() => {
    const btn = btnRef.current;
    const list = listRef.current;
    if (!btn || !list) return;
    const r = btn.getBoundingClientRect();
    const w = list.offsetWidth;
    const h = list.offsetHeight;
    const margin = 8;
    let left = align === "left" ? r.left : r.right - w;
    left = Math.max(margin, Math.min(left, window.innerWidth - w - margin));
    let top = r.bottom + 4;
    if (top + h > window.innerHeight - margin) top = Math.max(margin, r.top - h - 4);
    setPos({ top, left });
  }, [align]);

  useLayoutEffect(() => {
    if (open) place();
    else setPos(null);
  }, [open, place]);

  useEffect(() => {
    if (!open) return;
    const outside = (e) => {
      const t = e.target;
      if (t instanceof Node && (btnRef.current?.contains(t) || listRef.current?.contains(t))) return;
      setOpen(false);
    };
    const onScroll = (e) => {
      if (e.target instanceof Node && listRef.current?.contains(e.target)) return;
      setOpen(false);
    };
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", onKey);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", place);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", place);
    };
  }, [open, place]);

  const visible = items.filter(Boolean);
  if (!visible.length) return null;

  return (
    <div className="menu">
      <button
        type="button"
        ref={btnRef}
        className="action menu-btn"
        onClick={() => setOpen((v) => !v)}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        title={label}
      >
        <MoreIcon size={18} />
      </button>
      {open &&
        createPortal(
          <ul
            ref={listRef}
            className="menu-list menu-portal"
            role="menu"
            style={{ top: pos?.top ?? 0, left: pos?.left ?? 0, visibility: pos ? "visible" : "hidden" }}
          >
            {visible.map((item) => (
              <li key={item.label}>
                <button
                  type="button"
                  role="menuitem"
                  className={item.danger ? "danger-text" : ""}
                  onClick={() => {
                    setOpen(false);
                    item.onClick();
                  }}
                >
                  {item.label}
                </button>
              </li>
            ))}
          </ul>,
          document.body
        )}
    </div>
  );
}
'''

# ---------------------------------------------------------------- Controls.jsx
cp, controls, c_crlf = read("frontend/src/components/Controls.jsx")
new_controls = controls
if "menu-portal" in new_controls:
    report.append("Controls.jsx: меню уже исправлено")
else:
    lines = new_controls.split("\n")
    starts = [i for i, l in enumerate(lines) if l.startswith("export function Menu(")]
    if len(starts) != 1:
        errors.append(f"Controls.jsx: функция Menu найдена {len(starts)} раз (нужно ровно 1). Пришлите файл.")
    else:
        s = starts[0]
        if s > 0 and lines[s - 1].lstrip().startswith("//"):
            s -= 1  # захватываем строку-комментарий над функцией
        ends = [i for i in range(starts[0] + 1, len(lines)) if lines[i] == "}"]
        if not ends:
            errors.append("Controls.jsx: не нашёл конец функции Menu. Пришлите файл.")
        else:
            e = ends[0]
            lines[s : e + 1] = NEW_MENU.rstrip("\n").split("\n")
            new_controls = "\n".join(lines)
            # импорты
            first = new_controls.split("\n")[0]
            if first.startswith("import { useEffect, useRef, useState } from \"react\";"):
                new_controls = new_controls.replace(
                    'import { useEffect, useRef, useState } from "react";',
                    'import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";\nimport { createPortal } from "react-dom";',
                    1,
                )
            else:
                errors.append(f"Controls.jsx: первая строка с импортом react выглядит иначе: «{first[:80]}». Пришлите файл.")
            report.append("Controls.jsx: меню переписано (слой поверх страницы)")

# ---------------------------------------------------------------- styles.css
sp, css, s_crlf = read("frontend/src/styles.css")
new_css = css
MARK = "/* ---------- Меню «⋯» поверх страницы ---------- */"
if MARK in new_css:
    report.append("styles.css: стили меню уже на месте")
else:
    new_css = new_css.rstrip("\n") + "\n\n" + MARK + r'''
.menu-list.menu-portal {
  position: fixed;
  right: auto;
  bottom: auto;
  z-index: 2000;
  max-width: calc(100vw - 16px);
  max-height: calc(100dvh - 16px);
  overflow-y: auto;
  transform-origin: top center;
}
.menu-list.menu-portal li { list-style: none; }
'''
    report.append("styles.css: стили меню добавлены")

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

changed = False
for p, old, upd, crlf in ((cp, controls, new_controls, c_crlf), (sp, css, new_css, s_crlf)):
    if upd != old:
        out = upd.replace("\n", "\r\n") if crlf else upd
        p.write_bytes(out.encode("utf-8"))
        changed = True

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
if changed:
    print("\nДальше: обновите страницу (Ctrl+F5).")