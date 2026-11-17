#!/usr/bin/env python3
"""Roost: аватарка снова поверх шапки профиля.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python fix_roost_cover_layer.py

Меняется только frontend/src/styles.css (в конец добавляется одно правило).
Повторный запуск безопасен.
"""
import sys
from pathlib import Path

CSS = Path.cwd() / "frontend" / "src" / "styles.css"
if not CSS.is_file():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

MARK = "/* ---------- Шапка профиля: слои ---------- */"
BLOCK = f"""
{MARK}
/* Аватарка заходит на шапку (отрицательный отступ): поднимаем её над картинкой шапки */
.profile-top > .avatar,
.profile-top > .avatar-upload {{ position: relative; z-index: 2; }}
"""

raw = CSS.read_bytes().decode("utf-8-sig")
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n")
if MARK in text:
    print("Уже исправлено: ничего менять не нужно.")
    sys.exit(0)
text = text.rstrip("\n") + "\n" + BLOCK
CSS.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
print("Готово: аватарка теперь рисуется поверх шапки. Обновите страницу (Ctrl+F5).")
