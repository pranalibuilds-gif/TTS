from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401
from app.core.config import Settings
from app.db.base import Base
from app.main import create_app


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
async def client(settings: Settings, tmp_path: Path) -> AsyncIterator[AsyncClient]:
    test_database_url = settings.TEST_DATABASE_URL
    if test_database_url is None:
        pytest.skip("Set TEST_DATABASE_URL to the dedicated tts_app_test database")
    database_url = make_url(test_database_url)
    if database_url.database != "tts_app_test":
        raise RuntimeError("Integration tests require the dedicated tts_app_test database")
    if database_url.host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("Integration tests may only connect to a loopback PostgreSQL host")

    schema_engine = create_async_engine(test_database_url)
    try:
        async with schema_engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)

        test_settings = settings.model_copy(
            update={
                "DATABASE_URL": test_database_url,
                "AUDIO_STORAGE_DIR": tmp_path / "audio",
            }
        )
        application = create_app(test_settings)
        async with application.router.lifespan_context(application):
            transport = ASGITransport(app=application)
            async with AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as test_client:
                yield test_client
    finally:
        async with schema_engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await schema_engine.dispose()
