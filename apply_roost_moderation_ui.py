#!/usr/bin/env python3
"""Roost: панель ИИ переезжает в «Модерацию» + удобные вкладки модерации.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python apply_roost_moderation_ui.py

Что делает:
  * убирает кнопку «⚙️ ИИ (админ)» из чата с Roost;
  * добавляет в «Модерацию» вкладку «ИИ» (видна только администратору), внутри та же
    панель настроек без изменений;
  * делает вкладки модерации крупными: на ПК в один ряд, на телефоне сеткой 2×2
    (текст больше не переносится по буквам). Другие вкладки сайта не затрагиваются.

Сначала скрипт проверяет ВСЕ правки в памяти. Если хоть одно место не нашлось, ничего не
записывается. Повторный запуск безопасен.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "backend" / "app").is_dir() or not (ROOT / "frontend" / "src").is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
texts: dict[Path, str] = {}
crlf: dict[Path, bool] = {}
report: list[str] = []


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


def _find(rel, key):
    lines = texts[load(rel)].split("\n")
    return lines, [i for i, l in enumerate(lines) if l.strip() == key]


def insert_after(rel, key, new_lines, *, marker):
    """Вставляет блок после РОВНО одной строки (сравнение без отступа)."""
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    lines, hits = _find(rel, key)
    if len(hits) != 1:
        errors.append(f"{rel}: строка «{key[:70]}» найдена {len(hits)} раз (нужно ровно 1)")
        return
    i = hits[0]
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    lines[i + 1 : i + 1] = [(indent + l) if l else l for l in new_lines]
    texts[p] = "\n".join(lines)
    report.append(f"изменён:   {rel}")


def remove_line(rel, key, *, label):
    """Удаляет РОВНО одну строку; если её уже нет, считает, что всё сделано."""
    p = load(rel)
    lines, hits = _find(rel, key)
    if not hits:
        report.append(f"уже убрано: {rel}  ({label})")
        return
    if len(hits) != 1:
        errors.append(f"{rel}: строка «{key[:70]}» найдена {len(hits)} раз (нужно ровно 1)")
        return
    del lines[hits[0]]
    texts[p] = "\n".join(lines)
    report.append(f"изменён:   {rel}  (убрано: {label})")


def patch_text(rel, old, new, *, marker):
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    n = texts[p].count(old)
    if n != 1:
        errors.append(f"{rel}: фрагмент «{old.strip()[:70]}» найден {n} раз (нужно ровно 1)")
        return
    texts[p] = texts[p].replace(old, new)
    report.append(f"изменён:   {rel}")


def append_text(rel, block, *, marker):
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    texts[p] = texts[p].rstrip("\n") + "\n" + block
    report.append(f"изменён:   {rel}")


# ============================================================ ЧАТ С ROOST: убрать кнопку
CHAT = "frontend/src/components/messenger/RoostSupport.jsx"
remove_line(CHAT, "<AiAdminButton />", label="кнопка «⚙️ ИИ (админ)»")
remove_line(CHAT, 'import { AiAdminButton } from "./AiAdminPanel.jsx";', label="импорт кнопки")

# ============================================================ МОДЕРАЦИЯ: вкладка «ИИ»
MOD = "frontend/src/pages/ModerationPage.jsx"
if not (ROOT / "frontend/src/components/messenger/AiAdminPanel.jsx").is_file():
    errors.append("нет frontend/src/components/messenger/AiAdminPanel.jsx. Сначала должна быть сделана часть 4б (apply_roost_ai_plus.py).")

insert_after(
    MOD,
    'import SupportSection from "../components/SupportSection.jsx";',
    ['import { AiAdminPanel } from "../components/messenger/AiAdminPanel.jsx";'],
    marker="{ AiAdminPanel }",
)
insert_after(
    MOD,
    'const SupportIcon = () => <span aria-hidden="true">💬</span>;',
    ['const AiIcon = () => <span aria-hidden="true">🤖</span>;'],
    marker="const AiIcon",
)
insert_after(
    MOD,
    '["support", "Поддержка", SupportIcon],',
    ['["ai", "ИИ", AiIcon],'],
    marker='"ИИ", AiIcon',
)
patch_text(
    MOD,
    'if (!TABS.some(([key]) => key === tab)) return <Navigate to="/moderation" replace />;',
    'const tabs = TABS.filter(([key]) => key !== "ai" || me.role === "admin"); // «ИИ» только для администратора\n'
    '  if (!tabs.some(([key]) => key === tab)) return <Navigate to="/moderation" replace />;',
    marker="const tabs = TABS.filter",
)
patch_text(MOD, '<div className="tabs">', '<div className="tabs mod-tabs">', marker="tabs mod-tabs")
patch_text(MOD, "{TABS.map(([key, title, Icon]) => (", "{tabs.map(([key, title, Icon]) => (", marker="{tabs.map(")
insert_after(
    MOD,
    '{tab === "support" && <SupportSection />}',
    [
        '{tab === "ai" && (',
        '  <div className="card card-pad mod-ai">',
        "    <AiAdminPanel />",
        "  </div>",
        ")}",
    ],
    marker="<AiAdminPanel />",
)

# ============================================================ СТИЛИ вкладок модерации
CSS = r'''
/* ---------- Модерация: вкладки ---------- */
.page-head .mod-tabs {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 8px;
  padding: 0;
}
.page-head .mod-tabs .tab {
  flex: none;
  min-width: 0;
  min-height: 46px;
  padding: 11px 14px;
  gap: 8px;
  font-size: 15px;
  white-space: nowrap;
  background: var(--surface-soft);
  border: 1px solid var(--border);
}
.page-head .mod-tabs .tab:hover { background: var(--primary-softer); }
.page-head .mod-tabs .tab.active {
  background: var(--primary-soft);
  border-color: var(--primary);
  color: var(--primary-soft-text);
}
@media (max-width: 720px) {
  /* на телефоне сеткой 2×2, последняя нечётная вкладка на всю ширину */
  .page-head .mod-tabs { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .page-head .mod-tabs .tab { min-height: 50px; padding: 12px 8px; }
  .page-head .mod-tabs .tab:last-child:nth-child(odd) { grid-column: 1 / -1; }
}
.mod-ai .ai-admin { max-height: none; overflow: visible; padding-right: 0; }
'''
append_text("frontend/src/styles.css", CSS, marker="/* ---------- Модерация: вкладки ---------- */")

# ============================================================ ЗАПИСЬ
if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

for p, content in texts.items():
    out = content.replace("\n", "\r\n") if crlf.get(p) else content
    p.write_bytes(out.encode("utf-8"))

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
print("\nДальше: закройте оба окна, запустите start.bat и обновите страницу (Ctrl+F5).")