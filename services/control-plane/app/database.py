"""Async SQLAlchemy database engine and session factory."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    """Base declarative class for ORM models."""


def create_engine_and_session(database_url: str):
    """Build async SQLAlchemy engine and session maker."""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    eng = create_async_engine(database_url, echo=False, future=True, connect_args=connect_args)
    session_factory = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    return eng, session_factory


engine, AsyncSessionLocal = create_engine_and_session(settings.database_url)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session and rollback on failure."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
