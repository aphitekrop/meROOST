"""Миграции: схема из миграций совпадает с models.py, старая база переводится без потери данных."""
import asyncio
import tempfile

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.db import Base
from app.migrate import alembic_config, upgrade_database


def run(coro):
    return asyncio.run(coro)


def new_engine():
    return create_async_engine(f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/db.sqlite")


async def schema_diff(engine):
    async with engine.connect() as conn:
        return await conn.run_sync(
            lambda c: compare_metadata(MigrationContext.configure(c), Base.metadata)
        )


def test_fresh_database_matches_models():
    async def scenario():
        engine = new_engine()
        await upgrade_database(engine)
        diff = await schema_diff(engine)
        await engine.dispose()
        return diff

    # Пустой список = миграции создают ровно то, что описано в models.py
    assert run(scenario()) == []


def test_legacy_database_keeps_data():
    """База версии 0.1, созданная до миграций: таблицы есть, а alembic_version нет."""

    async def scenario():
        engine = new_engine()
        url = engine.url.render_as_string(hide_password=False)
        # Схема 0.1 = миграция 0001; потом «забываем», что миграции были
        await asyncio.to_thread(command.upgrade, alembic_config(url), "0001")
        async with engine.begin() as conn:
            await conn.execute(text("DROP TABLE alembic_version"))
            await conn.execute(text(
                "INSERT INTO users (username, email, password_hash, display_name, bio, created_at)"
                " VALUES ('old', 'old@example.com', 'x', 'Старый', '', '2026-01-01 00:00:00')"
            ))

        await upgrade_database(engine)
        await upgrade_database(engine)  # повторный запуск ничего не ломает

        async with engine.connect() as conn:
            version = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar()
            row = (await conn.execute(text(
                "SELECT username, email_verified, role, profile_visibility FROM users"
            ))).one()
        diff = await schema_diff(engine)
        await engine.dispose()
        return version, tuple(row), diff

    version, row, diff = run(scenario())
    assert version == "0048"  # привязана к 0001 и обновлена до последней
    assert row[0] == "old"  # данные на месте
    assert bool(row[1]) is True and row[2] == "user" and row[3] == "nobody"  # прежняя миграция приватности закрывает старые профили
    assert diff == []  # и схема совпадает с models.py
