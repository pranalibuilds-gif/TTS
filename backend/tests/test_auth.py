from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import Settings


@pytest.mark.asyncio
async def test_register_creates_user_without_exposing_password_hash(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/api/auth/register",
        json={"email": " Reader@Example.com ", "password": "secure-password"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "reader@example.com"
    assert UUID(body["id"])
    assert body["created_at"]
    assert "password_hash" not in body


@pytest.mark.asyncio
async def test_register_rejects_duplicate_email_case_insensitively(
    client: AsyncClient,
) -> None:
    first = await client.post(
        "/api/auth/register",
        json={"email": "reader@example.com", "password": "secure-password"},
    )
    duplicate = await client.post(
        "/api/auth/register",
        json={"email": "READER@example.com", "password": "another-password"},
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": "secure-password"},
        {"email": "reader@example.com", "password": "short"},
        {
            "email": "reader@example.com",
            "password": "secure-password",
            "unexpected": True,
        },
    ],
)
async def test_register_rejects_invalid_input(
    client: AsyncClient,
    payload: dict[str, object],
) -> None:
    response = await client.post("/api/auth/register", json=payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_issues_sixty_minute_jwt_and_me_returns_current_user(
    client: AsyncClient,
    settings: Settings,
) -> None:
    await client.post(
        "/api/auth/register",
        json={"email": "reader@example.com", "password": "secure-password"},
    )
    response = await client.post(
        "/api/auth/login",
        json={"email": "READER@example.com", "password": "secure-password"},
    )

    assert response.status_code == 200
    token_response = response.json()
    assert token_response["token_type"] == "bearer"
    assert token_response["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    secret = settings.JWT_SECRET_KEY
    assert secret is not None
    claims = jwt.decode(
        token_response["access_token"],
        secret.get_secret_value(),
        algorithms=["HS256"],
    )
    assert UUID(claims["sub"])
    assert 0 < claims["exp"] - claims["iat"] <= settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    profile = await client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token_response['access_token']}"},
    )
    assert profile.status_code == 200
    assert profile.json()["email"] == "reader@example.com"
    assert "password_hash" not in profile.json()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("reader@example.com", "wrong-password"),
        ("missing@example.com", "secure-password"),
    ],
)
async def test_login_returns_generic_unauthorized_for_invalid_credentials(
    client: AsyncClient,
    email: str,
    password: str,
) -> None:
    await client.post(
        "/api/auth/register",
        json={"email": "reader@example.com", "password": "secure-password"},
    )

    response = await client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
@pytest.mark.parametrize("authorization", [None, "Bearer malformed"])
async def test_me_rejects_missing_or_malformed_token(
    client: AsyncClient,
    authorization: str | None,
) -> None:
    headers = {} if authorization is None else {"Authorization": authorization}
    response = await client.get("/api/auth/me", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_me_rejects_expired_token(client: AsyncClient, settings: Settings) -> None:
    secret = settings.JWT_SECRET_KEY
    assert secret is not None
    expired_token = jwt.encode(
        {
            "sub": "4a9d05d4-55b4-4c7f-9f88-14c48326c8fd",
            "iat": datetime.now(UTC) - timedelta(minutes=2),
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        secret.get_secret_value(),
        algorithm="HS256",
    )

    response = await client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
