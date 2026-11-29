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
            await conn.execute(
                text(
                    "INSERT INTO users (username, email, password_hash, display_name, bio, created_at)"
                    " VALUES ('old', 'old@example.com', 'x', 'Старый', '', '2026-01-01 00:00:00')"
                )
            )

        await upgrade_database(engine)
        await upgrade_database(engine)  # повторный запуск ничего не ломает

        async with engine.connect() as conn:
            version = (
                await conn.execute(text("SELECT version_num FROM alembic_version"))
            ).scalar()
            row = (
                await conn.execute(
                    text(
                        "SELECT username, email_verified, role, profile_visibility FROM users"
                    )
                )
            ).one()
        diff = await schema_diff(engine)
        await engine.dispose()
        return version, tuple(row), diff

    version, row, diff = run(scenario())
    assert version == "0052"  # привязана к 0001 и обновлена до последней
    assert row[0] == "old"  # данные на месте
    assert (
        bool(row[1]) is True and row[2] == "user" and row[3] == "nobody"
    )  # прежняя миграция приватности закрывает старые профили
    assert diff == []  # и схема совпадает с models.py


def test_multiple_choices_migration_preserves_old_single_votes():
    async def scenario():
        engine = new_engine()
        cfg = alembic_config(engine.url.render_as_string(hide_password=False))
        await asyncio.to_thread(command.upgrade, cfg, "0049")
        async with engine.begin() as conn:
            # Read defaults from models for unrelated user/post columns.
            from app.models import User, Post, PollVote
            from sqlalchemy.ext.asyncio import AsyncSession

            async with AsyncSession(bind=conn) as db:
                from sqlalchemy import Table, MetaData

                # Reflect the old table: current User already contains future columns.
                old_users = await conn.run_sync(
                    lambda sync: Table("users", MetaData(), autoload_with=sync)
                )
                record = {
                    "username": "migration_player",
                    "display_name": "Player",
                    "password_hash": "test",
                }
                for column in User.__table__.columns:
                    if (
                        column.name in old_users.c
                        and column.default is not None
                        and column.name not in record
                    ):
                        record[column.name] = (
                            column.default.arg(None)
                            if column.default.is_callable
                            else column.default.arg
                        )
                uid = (
                    await db.execute(
                        old_users.insert().values(**record).returning(old_users.c.id)
                    )
                ).scalar_one()
                post = Post(author_id=uid, text="Old poll")
                db.add(post)
                await db.flush()
                # Use SQL because the ORM already knows about the future column.
                await db.execute(
                    text(
                        "INSERT INTO post_polls(post_id,question,options,closed) VALUES (:id,'Question','[\"A\",\"B\"]',0)"
                    ),
                    {"id": post.id},
                )
                db.add(PollVote(post_id=post.id, user_id=uid, option_index=1))
                await db.flush()
        await upgrade_database(engine)
        async with engine.connect() as conn:
            choices = (
                (await conn.execute(text("SELECT option_index FROM poll_choices")))
                .scalars()
                .all()
            )
            multiple = await conn.scalar(text("SELECT multiple FROM post_polls"))
            preferences = await conn.scalar(
                text("SELECT COUNT(*) FROM game_visibility")
            )
        await engine.dispose()
        return choices, multiple, preferences

    assert run(scenario()) == ([1], 0, 0)
