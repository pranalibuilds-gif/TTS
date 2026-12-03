from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app


class FakeDatabaseSession:
    async def execute(self, _query: object) -> int:
        return 1


class FailedDatabaseSession:
    async def execute(self, _query: object) -> None:
        raise SQLAlchemyError("database unavailable")


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "DATABASE_URL": "postgresql+asyncpg://user:password@localhost/tts_test",
        "JWT_SECRET_KEY": "test-secret-key-that-is-at-least-32-characters",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def app_with_fake_database(settings: Settings):
    application = create_app(settings)

    async def override_get_db() -> AsyncIterator[FakeDatabaseSession]:
        yield FakeDatabaseSession()

    application.dependency_overrides[get_db] = override_get_db
    return application


def app_with_failed_database(settings: Settings):
    application = create_app(settings)

    async def override_get_db() -> AsyncIterator[FailedDatabaseSession]:
        yield FailedDatabaseSession()

    application.dependency_overrides[get_db] = override_get_db
    return application


def test_health_reports_fake_provider_without_google_credentials() -> None:
    application = app_with_fake_database(make_settings())

    with TestClient(application) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "connected",
        "tts_provider": "fake",
        "provider_config": "configured",
    }


def test_health_returns_503_when_database_query_fails() -> None:
    application = app_with_failed_database(make_settings())

    with TestClient(application) as client:
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "database": "disconnected",
        "tts_provider": "fake",
        "provider_config": "configured",
    }


def test_google_provider_fails_startup_when_credentials_are_missing(
    tmp_path: Path,
) -> None:
    missing_credentials = tmp_path / "missing-service-account.json"
    application = create_app(
        make_settings(
            TTS_PROVIDER="google",
            GOOGLE_APPLICATION_CREDENTIALS=missing_credentials,
        )
    )

    with pytest.raises(RuntimeError, match="GOOGLE_APPLICATION_CREDENTIALS"):
        with TestClient(application):
            pass


@pytest.mark.asyncio
async def test_live_health_reports_connected_postgresql(client: AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"
