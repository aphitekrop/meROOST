"""Настройка Alembic: как подключаться к базе и откуда брать описание таблиц."""
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

from app import models  # noqa: F401  (регистрирует таблицы в Base.metadata)
from app.config import settings
from app.db import Base

config = context.config

# При запуске из командной строки (alembic ...) настраиваем вывод сообщений.
# При запуске из сервера — нет, чтобы не сбить логи uvicorn.
if config.config_file_name and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata
# Адрес базы можно передать из кода (так делают тесты), иначе — из настроек.
DATABASE_URL = config.attributes.get("database_url") or settings.database_url
# SQLite почти не умеет ALTER TABLE. Режим batch пересоздаёт таблицу целиком
# (копия → новая таблица → перенос данных), и Alembic делает это сам.
IS_SQLITE = DATABASE_URL.startswith("sqlite")


def run_migrations_offline() -> None:
    """alembic upgrade --sql: напечатать SQL, не подключаясь к базе."""
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=IS_SQLITE,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=IS_SQLITE,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    # Отдельное подключение без внешних ключей (PRAGMA foreign_keys выключен):
    # иначе при пересоздании таблицы в SQLite сработало бы ON DELETE CASCADE.
    engine = create_async_engine(DATABASE_URL, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
