from pathlib import Path
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.providers.base import TTSProviderUnavailableError, TTSQuotaExceededError
from app.providers.fake_tts import FakeTTSProvider
from app.storage.audio_storage import LocalAudioStorage

_TTS_PAYLOAD = {
    "text": "A short test sentence.",
    "language_code": "en-US",
    "voice_name": "en-US-Fake-Female",
}


async def register_and_login(client: AsyncClient, email: str) -> tuple[str, UUID]:
    registration = await client.post(
        "/api/auth/register",
        json={"email": email, "password": "secure-password"},
    )
    assert registration.status_code == 201
    user_id = UUID(registration.json()["id"])
    login = await client.post(
        "/api/auth/login",
        json={"email": email, "password": "secure-password"},
    )
    assert login.status_code == 200
    return login.json()["access_token"], user_id


async def create_generation(client: AsyncClient, token: str) -> dict[str, object]:
    response = await client.post(
        "/api/tts",
        headers={"Authorization": f"Bearer {token}"},
        json=_TTS_PAYLOAD,
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_create_generation_persists_metadata_and_private_mp3(
    client: AsyncClient,
    tmp_path: Path,
) -> None:
    token, user_id = await register_and_login(client, "generation@example.com")

    generation = await create_generation(client, token)

    assert generation["text"] == _TTS_PAYLOAD["text"]
    assert generation["char_count"] == len(_TTS_PAYLOAD["text"])
    assert generation["utf8_byte_count"] == len(_TTS_PAYLOAD["text"].encode("utf-8"))
    assert generation["language_code"] == "en-US"
    assert generation["voice_name"] == _TTS_PAYLOAD["voice_name"]
    assert generation["provider_mode"] == "fake"
    assert generation["is_favorite"] is False
    assert "audio_rel_path" not in generation

    audio_path = tmp_path / "audio" / str(user_id) / f"{generation['id']}.mp3"
    assert audio_path.is_file()
    assert audio_path.stat().st_size == generation["file_size_bytes"]

    history = await client.get(
        "/api/generations",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert history.status_code == 200
    assert history.json()["total"] == 1
    assert history.json()["generations"][0]["id"] == generation["id"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "text",
    [
        " \t\n ",
        "a" * 5001,
        "\u0939" * 1700,
        "text\u0000with-control",
        "\vtext",
    ],
)
async def test_create_generation_rejects_invalid_text(
    client: AsyncClient,
    text: str,
) -> None:
    token, _ = await register_and_login(client, "validation@example.com")
    response = await client.post(
        "/api/tts",
        headers={"Authorization": f"Bearer {token}"},
        json={**_TTS_PAYLOAD, "text": text},
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_generation_rejects_voice_language_mismatch(client: AsyncClient) -> None:
    token, _ = await register_and_login(client, "voice-mismatch@example.com")
    response = await client.post(
        "/api/tts",
        headers={"Authorization": f"Bearer {token}"},
        json={**_TTS_PAYLOAD, "language_code": "hi-IN"},
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_audio_is_private_streamed_and_missing_file_returns_404(
    client: AsyncClient,
    tmp_path: Path,
) -> None:
    token, user_id = await register_and_login(client, "audio-owner@example.com")
    generation = await create_generation(client, token)
    endpoint = f"/api/generations/{generation['id']}/audio"

    audio = await client.get(endpoint, headers={"Authorization": f"Bearer {token}"})
    assert audio.status_code == 200
    assert audio.headers["content-type"] == "audio/mpeg"
    assert audio.content[:2] == b"\xff\xfb"

    audio_path = tmp_path / "audio" / str(user_id) / f"{generation['id']}.mp3"
    audio_path.unlink()
    missing = await client.get(endpoint, headers={"Authorization": f"Bearer {token}"})
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_other_user_cannot_read_stream_favorite_or_delete_generation(
    client: AsyncClient,
) -> None:
    owner_token, _ = await register_and_login(client, "owner@example.com")
    other_token, _ = await register_and_login(client, "other@example.com")
    generation = await create_generation(client, owner_token)
    headers = {"Authorization": f"Bearer {other_token}"}
    generation_id = generation["id"]

    audio = await client.get(
        f"/api/generations/{generation_id}/audio",
        headers=headers,
    )
    favorite = await client.patch(
        f"/api/generations/{generation_id}/favorite",
        headers=headers,
        json={"is_favorite": True},
    )
    deletion = await client.delete(
        f"/api/generations/{generation_id}",
        headers=headers,
    )
    other_history = await client.get("/api/generations", headers=headers)

    assert audio.status_code == favorite.status_code == deletion.status_code == 404
    assert other_history.json()["total"] == 0


@pytest.mark.asyncio
async def test_favorite_toggle_and_history_filter(client: AsyncClient) -> None:
    token, _ = await register_and_login(client, "favorites@example.com")
    first = await create_generation(client, token)
    second = await create_generation(client, token)
    headers = {"Authorization": f"Bearer {token}"}

    updated = await client.patch(
        f"/api/generations/{first['id']}/favorite",
        headers=headers,
        json={"is_favorite": True},
    )
    all_generations = await client.get("/api/generations", headers=headers)
    favorites = await client.get(
        "/api/generations?favorites_only=true",
        headers=headers,
    )
    page = await client.get(
        "/api/generations?limit=1&offset=1",
        headers=headers,
    )

    assert updated.status_code == 200
    assert updated.json()["is_favorite"] is True
    assert all_generations.json()["total"] == 2
    assert favorites.json()["total"] == 1
    assert favorites.json()["generations"][0]["id"] == first["id"]
    assert favorites.json()["generations"][0]["id"] != second["id"]
    assert page.json()["total"] == 2
    assert page.json()["limit"] == 1
    assert page.json()["offset"] == 1
    assert len(page.json()["generations"]) == 1


@pytest.mark.asyncio
async def test_delete_removes_audio_and_database_row(
    client: AsyncClient,
    tmp_path: Path,
) -> None:
    token, user_id = await register_and_login(client, "delete@example.com")
    generation = await create_generation(client, token)
    audio_path = tmp_path / "audio" / str(user_id) / f"{generation['id']}.mp3"

    response = await client.delete(
        f"/api/generations/{generation['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    history = await client.get(
        "/api/generations",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 204
    assert not audio_path.exists()
    assert history.json()["total"] == 0


@pytest.mark.asyncio
async def test_delete_retries_after_database_commit_failure(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, user_id = await register_and_login(client, "retry-delete@example.com")
    generation = await create_generation(client, token)
    audio_path = tmp_path / "audio" / str(user_id) / f"{generation['id']}.mp3"
    original_commit = AsyncSession.commit

    async def fail_commit(_session: AsyncSession) -> None:
        raise SQLAlchemyError("simulated commit failure")

    monkeypatch.setattr(AsyncSession, "commit", fail_commit)
    first_attempt = await client.delete(
        f"/api/generations/{generation['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert first_attempt.status_code == 500
    assert audio_path.is_file() is False

    monkeypatch.setattr(AsyncSession, "commit", original_commit)
    retry = await client.delete(
        f"/api/generations/{generation['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert retry.status_code == 204


@pytest.mark.asyncio
async def test_delete_storage_error_preserves_generation(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, _ = await register_and_login(client, "locked-file@example.com")
    generation = await create_generation(client, token)

    def fail_delete(_storage: LocalAudioStorage, _relative_path: str) -> None:
        raise OSError("simulated locked file")

    monkeypatch.setattr(LocalAudioStorage, "delete_audio", fail_delete)
    response = await client.delete(
        f"/api/generations/{generation['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    history = await client.get(
        "/api/generations",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 500
    assert "generation retained" in response.json()["detail"]
    assert history.json()["total"] == 1


@pytest.mark.asyncio
async def test_creation_compensates_when_database_commit_fails(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, _ = await register_and_login(client, "rollback-create@example.com")

    async def fail_commit(_session: AsyncSession) -> None:
        raise SQLAlchemyError("simulated commit failure")

    monkeypatch.setattr(AsyncSession, "commit", fail_commit)
    response = await client.post(
        "/api/tts",
        headers={"Authorization": f"Bearer {token}"},
        json=_TTS_PAYLOAD,
    )

    assert response.status_code == 500
    assert list((tmp_path / "audio").rglob("*.mp3")) == []


@pytest.mark.asyncio
async def test_rate_limit_returns_429_and_retry_after(client: AsyncClient) -> None:
    token, _ = await register_and_login(client, "rate-limit@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    responses = []
    for _ in range(11):
        responses.append(await client.post("/api/tts", headers=headers, json=_TTS_PAYLOAD))

    assert [response.status_code for response in responses[:10]] == [201] * 10
    assert responses[10].status_code == 429
    assert 1 <= int(responses[10].headers["retry-after"]) <= 60


@pytest.mark.asyncio
async def test_rate_limit_also_applies_across_users_from_same_ip(
    client: AsyncClient,
) -> None:
    first_token, _ = await register_and_login(client, "ip-rate-a@example.com")
    second_token, _ = await register_and_login(client, "ip-rate-b@example.com")

    responses = []
    for index in range(10):
        token = first_token if index % 2 == 0 else second_token
        responses.append(
            await client.post(
                "/api/tts",
                headers={"Authorization": f"Bearer {token}"},
                json=_TTS_PAYLOAD,
            )
        )
    eleventh = await client.post(
        "/api/tts",
        headers={"Authorization": f"Bearer {first_token}"},
        json=_TTS_PAYLOAD,
    )

    assert all(response.status_code == 201 for response in responses)
    assert eleventh.status_code == 429
    assert 1 <= int(eleventh.headers["retry-after"]) <= 60


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider_error", "status_code"),
    [
        (TTSQuotaExceededError("quota"), 429),
        (TTSProviderUnavailableError("unavailable"), 503),
    ],
)
async def test_provider_errors_are_mapped_to_http_status(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    provider_error: Exception,
    status_code: int,
) -> None:
    token, _ = await register_and_login(client, f"provider-{status_code}@example.com")

    async def fail_synthesis(
        _provider: FakeTTSProvider,
        _text: str,
        _language_code: str,
        _voice_name: str,
    ) -> bytes:
        raise provider_error

    monkeypatch.setattr(FakeTTSProvider, "synthesize", fail_synthesis)
    response = await client.post(
        "/api/tts",
        headers={"Authorization": f"Bearer {token}"},
        json=_TTS_PAYLOAD,
    )

    assert response.status_code == status_code
