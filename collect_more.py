#!/usr/bin/env python3
"""Собирает исходники для следующих исправлений (посты, названия, дизлайки) в один архив.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python collect_more.py

Создаёт to-check2.zip рядом с папкой проекта (в «Загрузках»). Ключей, паролей и баз там нет.
Только читает файлы, ничего не меняет.
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "backend" / "app").is_dir() or not (ROOT / "frontend" / "src").is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

FILES = [
    "backend/app/models.py", "backend/app/schemas.py", "backend/app/main.py",
    "backend/app/routers/posts.py", "backend/app/routers/feed.py", "backend/app/routers/moderation.py",
    "backend/app/services/posts.py", "backend/app/services/moderation.py", "backend/app/services/notifications.py",
    "backend/app/recommendations/service.py", "backend/app/recommendations/features.py",
    "backend/app/recommendations/ranker.py", "backend/app/recommendations/cf.py",
    "frontend/src/api.js", "frontend/src/styles.css",
    "frontend/src/components/PostCard.jsx", "frontend/src/components/PostList.jsx",
    "frontend/src/components/Composer.jsx", "frontend/src/components/RichTextEditor.jsx",
    "frontend/src/components/Comments.jsx", "frontend/src/components/PostMedia.jsx",
    "frontend/src/components/Report.jsx", "frontend/src/components/Controls.jsx",
    "frontend/src/hooks/usePostList.js", "frontend/src/pages/PostPage.jsx",
    "frontend/src/pages/ProfilePage.jsx", "frontend/src/pages/FeedPage.jsx",
    "frontend/src/pages/ModerationPage.jsx", "frontend/src/utils.js",
]
FILES += sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "backend/migrations/versions").glob("*.py"))
# рядом с карточкой поста могут лежать новые файлы (редактор текста, редактор фото): берём все компоненты с этими словами
for p in sorted((ROOT / "frontend/src").rglob("*.jsx")):
    rel = str(p.relative_to(ROOT)).replace("\\", "/")
    if rel not in FILES and any(w in p.name for w in ("Post", "Rich", "Editor", "Photo")):
        FILES.append(rel)

out = ROOT.parent / "to-check2.zip"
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
