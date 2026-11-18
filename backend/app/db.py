"""Подключение к базе данных."""
from collections.abc import AsyncIterator

from sqlalchemy import MetaData, event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(settings.database_url)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

if engine.dialect.name == "sqlite":
    # SQLite по умолчанию игнорирует внешние ключи (и ON DELETE CASCADE). Включаем.
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _):
        # SQLite's built-in lower() only handles ASCII; community names are Russian too.
        dbapi_conn.create_function("roost_lower", 1, lambda value: value.lower() if value else value, deterministic=True)
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        # Чтение не мешает записи (и наоборот), а при занятой базе ждём, а не падаем
        if ":memory:" not in settings.database_url:
            cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


class Base(DeclarativeBase):
    # Единые правила имён для индексов и ограничений. Без них SQLite создаёт
    # безымянные ограничения, и позже миграции не смогут их изменить или удалить.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


async def get_db() -> AsyncIterator[AsyncSession]:
    """Зависимость FastAPI: одна сессия БД на один запрос."""
    async with SessionLocal() as session:
        yield session
