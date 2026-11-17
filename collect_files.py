#!/usr/bin/env python3
"""Собирает исходники проекта в один архив для проверки (ключей, паролей и баз там нет).

Запуск из корня проекта (папка, где лежат backend и frontend):
    python collect_files.py

Создаёт файл to-check.zip рядом с папкой проекта (в «Загрузках») и пишет, чего не нашлось.
Только читает файлы, ничего не меняет.
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "backend" / "app").is_dir() or not (ROOT / "frontend" / "src").is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

FILES = [
    # --- бэкенд
    "backend/app/models.py", "backend/app/schemas.py", "backend/app/main.py", "backend/app/config.py",
    "backend/app/deps.py", "backend/app/db_types.py", "backend/requirements.txt",
    "backend/app/routers/messenger.py", "backend/app/routers/users.py", "backend/app/routers/settings.py",
    "backend/app/routers/moderation.py", "backend/app/routers/media.py", "backend/app/routers/feed.py",
    "backend/app/routers/stories.py",
    "backend/app/services/moderation.py", "backend/app/services/privacy.py", "backend/app/services/images.py",
    "backend/app/services/media.py", "backend/app/services/storage.py", "backend/app/services/audience.py",
    "backend/app/services/limits.py", "backend/app/services/ratelimit.py", "backend/app/services/messenger.py",
    "backend/app/services/roost.py",
    # --- сайт
    "frontend/index.html", "frontend/vite.config.js", "frontend/package.json",
    "frontend/src/api.js", "frontend/src/auth.jsx", "frontend/src/App.jsx", "frontend/src/main.jsx",
    "frontend/src/theme.js", "frontend/src/appearance.js", "frontend/src/config.js", "frontend/src/utils.js",
    "frontend/src/styles.css", "frontend/src/realtime.js",
    "frontend/src/pages/SearchPage.jsx", "frontend/src/pages/SettingsPage.jsx",
    "frontend/src/pages/ModerationPage.jsx", "frontend/src/pages/FriendsPage.jsx",
    "frontend/src/pages/MessagesPage.jsx", "frontend/src/pages/FeedPage.jsx",
    "frontend/src/components/ExpressionPicker.jsx", "frontend/src/components/Layout.jsx",
    "frontend/src/components/Report.jsx", "frontend/src/components/Controls.jsx",
    "frontend/src/components/Avatar.jsx", "frontend/src/components/Modal.jsx",
    "frontend/src/components/AppearancePanel.jsx", "frontend/src/components/UserPicker.jsx",
    "frontend/src/components/messenger/ChatView.jsx", "frontend/src/components/messenger/ChatComposer.jsx",
    "frontend/src/components/messenger/ConversationList.jsx", "frontend/src/components/messenger/RoostSupport.jsx",
    "frontend/src/hooks/usePhotoUploads.js",
]
# все миграции (маленькие файлы): нужны номера ревизий
FILES += sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "backend/migrations/versions").glob("*.py"))

out = ROOT.parent / "to-check.zip"
missing = []
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for rel in FILES:
        p = ROOT / rel
        if p.is_file():
            z.write(p, rel)
        else:
            missing.append(rel)

print(f"\nГотово: {out}")
print(f"Файлов в архиве: {len(FILES) - len(missing)}")
if missing:
    print("Не нашлись (это нормально, если у вас такого файла нет):")
    for m in missing:
        print("  -", m)
print("\nЗагрузите этот архив в чат.")