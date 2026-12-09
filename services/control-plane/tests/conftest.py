"""Shared pytest fixtures for Monggo Simpan Control Plane tests."""

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base, create_engine_and_session, get_db
from app.main import create_app
from app.services.s3_service import InMemoryStorageBackend, get_storage_backend


@pytest.fixture
async def test_client(tmp_path) -> AsyncGenerator[AsyncClient, None]:
    """Provide an isolated HTTPX AsyncClient backed by fresh SQLite DB and InMemoryStorageBackend."""
    db_file = tmp_path / "test_monggo.db"
    engine, session_factory = create_engine_and_session(f"sqlite+aiosqlite:///{db_file}")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    storage = InMemoryStorageBackend()
    application = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_db] = override_get_db
    application.dependency_overrides[get_storage_backend] = lambda: storage

    async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as client:
        yield client

    await engine.dispose()
