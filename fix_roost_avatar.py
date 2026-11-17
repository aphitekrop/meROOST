#!/usr/bin/env python3
"""Roost: логотип-птичка в аватарке.

Запуск из корня проекта (там, где лежат backend и frontend):
    python fix_roost_avatar.py

Что делает: при запуске сервера кладёт логотип в папку загрузок как roost-logo.png
и ставит Roost аватарку /files/roost-logo.png. Так она открывается точно так же,
как обычные аватарки пользователей. Правит один файл: backend/app/services/roost.py.
Повторный запуск безопасен.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
target = ROOT / "backend" / "app" / "services" / "roost.py"
if not target.exists():
    sys.exit("Запустите скрипт из корня проекта (там, где папки backend и frontend). "
             "Файл backend/app/services/roost.py не найден.")

raw = target.read_bytes().decode("utf-8")
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n")

if "install_logo" in text:
    print("Уже сделано: ничего менять не нужно.")
    sys.exit(0)

errors = []


def replace_once(old, new, what):
    global text
    n = text.count(old)
    if n != 1:
        errors.append(f"{what}: нужный фрагмент найден {n} раз (нужно ровно 1)")
        return
    text = text.replace(old, new)


replace_once(
    "import logging\n\nfrom sqlalchemy",
    "import logging\nimport shutil\nfrom pathlib import Path\n\nfrom sqlalchemy",
    "импорты",
)
replace_once(
    "from app.services import push\n",
    "from app.services import push, storage\n",
    "импорт storage",
)
replace_once(
    'ROOST_AVATAR = "/icons/icon-192.png"\n',
    '''ROOST_AVATAR = "/files/roost-logo.png"
_LOGO_SOURCES = [
    Path(__file__).resolve().parents[3] / "frontend" / "public" / "icons" / "icon-192.png",
    Path(__file__).resolve().parents[3] / "frontend" / "dist" / "icons" / "icon-192.png",
]


def install_logo() -> None:
    """Кладём логотип в папку загрузок: оттуда он открывается как обычная аватарка (/files/...)."""
    try:
        source = next((p for p in _LOGO_SOURCES if p.exists()), None)
        if source is None:
            log.warning("Логотип Roost не найден: %s", _LOGO_SOURCES[0])
            return
        target = storage.media_root() / "roost-logo.png"
        if not target.exists() or target.stat().st_size != source.stat().st_size:
            shutil.copyfile(source, target)
    except Exception:
        log.exception("Не удалось положить логотип Roost")
''',
    "константа аватарки",
)
replace_once(
    '''            roost_id = roost.id
            ids = (await db.scalars(select(User.id).where(User.id != roost_id))).all()
            for uid in ids:
                await ensure_roost_chat(db, uid)
''',
    '''            roost_id = roost.id
            install_logo()
            if roost.avatar_url != ROOST_AVATAR:
                roost.avatar_url = ROOST_AVATAR
                await db.commit()
            ids = (await db.scalars(select(User.id).where(User.id != roost_id))).all()
            for uid in ids:
                await ensure_roost_chat(db, uid)
''',
    "запуск сервера",
)

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

try:
    compile(text, str(target), "exec")
except SyntaxError as e:
    sys.exit(f"НИЧЕГО НЕ ИЗМЕНЕНО: после правки получился неверный Python (строка {e.lineno}): {e.msg}")

out = text.replace("\n", "\r\n") if crlf else text
target.write_bytes(out.encode("utf-8"))
print("Готово: backend/app/services/roost.py обновлён.")
print("Закройте оба окна и запустите start.bat. Аватарка появится после запуска сервера.")