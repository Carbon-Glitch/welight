from __future__ import annotations

from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings


engine: Optional[AsyncEngine] = None
session_factory: Optional[async_sessionmaker[AsyncSession]] = None


def init_db() -> AsyncEngine:
    global engine, session_factory

    if engine is not None and session_factory is not None:
        return engine

    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        echo=settings.db_echo,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine


async def ping_db() -> bool:
    current_engine = engine or init_db()
    try:
        async with current_engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def close_db() -> None:
    global engine, session_factory

    if engine is not None:
        await engine.dispose()
    engine = None
    session_factory = None


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """获取数据库 session 工厂（懒初始化）。

    替代之前散落在 13 个文件中的 _session_factory() 副本。
    """
    current_factory = session_factory
    if current_factory is None:
        init_db()
        current_factory = session_factory
    if current_factory is None:
        raise RuntimeError("Database session factory is not initialized.")
    return current_factory


async def get_db_session() -> AsyncSession:
    current_factory = session_factory
    if current_factory is None:
        init_db()
        current_factory = session_factory
    if current_factory is None:
        raise RuntimeError("Database session factory is not initialized.")

    async with current_factory() as session:
        yield session
