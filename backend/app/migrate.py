"""Применение миграций базы данных при запуске сервера.

Как это работает:
- в базе есть служебная таблица alembic_version с номером последней миграции;
- при старте Alembic сравнивает его с папкой migrations/versions/ и применяет
  недостающие миграции по порядку. Данные при этом сохраняются.

Особый случай — база, созданная до появления миграций (там уже есть таблицы,
но нет alembic_version). Такую базу мы «записываем» в начальную миграцию 0001,
не трогая данные, и дальше она обновляется как обычно.
"""
import asyncio
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncEngine

from app import models  # noqa: F401  (регистрирует таблицы в Base.metadata)
from app.db import Base, engine as app_engine

log = logging.getLogger("uvicorn.error")

BACKEND_DIR = Path(__file__).resolve().parent.parent
INITIAL_REVISION = "0001"
INITIAL_TABLES = ("users", "follows", "media", "posts", "post_media", "likes", "comments")


def alembic_config(database_url: str | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    # Абсолютный путь — чтобы работало, из какой бы папки ни запустили сервер
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["configure_logger"] = False
    if database_url:
        cfg.attributes["database_url"] = database_url
    return cfg


async def upgrade_database(engine: AsyncEngine = app_engine) -> None:
    async with engine.connect() as conn:
        tables = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))

    cfg = alembic_config(engine.url.render_as_string(hide_password=False))

    if "users" in tables and "alembic_version" not in tables:
        log.info("База создана до миграций — привязываю её к миграции %s", INITIAL_REVISION)
        # Досоздаём таблицы начальной схемы, которых могло не быть
        # (например, если база появилась до добавления фото).
        initial = [Base.metadata.tables[name] for name in INITIAL_TABLES]
        async with engine.begin() as conn:
            await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=initial))
        await asyncio.to_thread(command.stamp, cfg, INITIAL_REVISION)

    # Alembic внутри запускает свой цикл asyncio, поэтому — в отдельном потоке.
    await asyncio.to_thread(command.upgrade, cfg, "head")
    log.info("База данных в актуальном состоянии")
