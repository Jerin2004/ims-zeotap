"""
PostgreSQL async client via SQLAlchemy + asyncpg.
Source of Truth for Work Items and RCA records.
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.core.config import settings
from app.models.orm import Base
import logging

logger = logging.getLogger(__name__)

_engine = None
_session_factory: async_sessionmaker = None


async def connect_postgres():
    global _engine, _session_factory
    _engine = create_async_engine(
        settings.postgres_url,
        pool_size=20,
        max_overflow=40,
        pool_pre_ping=True,
        echo=False,
    )
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    _session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
    logger.info("PostgreSQL connected.")


async def disconnect_postgres():
    global _engine
    if _engine:
        await _engine.dispose()
    logger.info("PostgreSQL disconnected.")


def get_session() -> AsyncSession:
    return _session_factory()


async def get_db():
    """Dependency for FastAPI routes."""
    async with _session_factory() as session:
        yield session
