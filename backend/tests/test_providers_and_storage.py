from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from google.api_core.exceptions import GoogleAPICallError, InvalidArgument, ResourceExhausted
from google.cloud import texttospeech
from httpx import AsyncClient

from app.core.config import Settings
from app.main import create_app
from app.providers.base import (
    TTSProviderUnavailableError,
    TTSQuotaExceededError,
    TTSValidationError,
)
from app.providers.fake_tts import FakeTTSProvider
from app.providers.google_tts import GoogleCloudTTSProvider
from app.storage.audio_storage import AudioPathError, LocalAudioStorage

_BITRATES_MPEG1_LAYER3 = [
    0,
    32,
    40,
    48,
    56,
    64,
    80,
    96,
    112,
    128,
    160,
    192,
    224,
    256,
    320,
    0,
]
_SAMPLE_RATES_MPEG1 = [44100, 48000, 32000, 0]


def assert_valid_mpeg1_layer3_frames(audio: bytes) -> None:
    offset = 0
    frames = 0
    while offset < len(audio):
        assert offset + 4 <= len(audio)
        header = int.from_bytes(audio[offset : offset + 4], "big")
        assert (header >> 21) & 0x7FF == 0x7FF
        assert (header >> 19) & 0b11 == 0b11
        assert (header >> 17) & 0b11 == 0b01
        bitrate_index = (header >> 12) & 0b1111
        sample_rate_index = (header >> 10) & 0b11
        assert 0 < bitrate_index < 15
        assert sample_rate_index < 3
        frame_size = (
            144
            * _BITRATES_MPEG1_LAYER3[bitrate_index]
            * 1000
            // _SAMPLE_RATES_MPEG1[sample_rate_index]
        ) + ((header >> 9) & 1)
        assert offset + frame_size <= len(audio)
        offset += frame_size
        frames += 1
    assert offset == len(audio)
    assert frames >= 2


@pytest.mark.asyncio
async def test_fake_provider_has_two_voices_per_supported_language() -> None:
    provider = FakeTTSProvider()

    voices = await provider.list_voices()

    languages = {"en-US", "hi-IN", "mr-IN", "gu-IN", "es-ES", "fr-FR", "de-DE"}
    assert {voice.language_code for voice in voices} == languages
    assert all(
        len([voice for voice in voices if voice.language_code == language]) == 2
        for language in languages
    )
    assert {voice.gender for voice in voices} == {"FEMALE", "MALE"}


@pytest.mark.asyncio
async def test_fake_provider_filters_voices_and_rejects_language_mismatch() -> None:
    provider = FakeTTSProvider()
    hindi_voices = await provider.list_voices("hi-IN")

    assert len(hindi_voices) == 2
    assert all(voice.language_code == "hi-IN" for voice in hindi_voices)
    with pytest.raises(TTSValidationError):
        await provider.synthesize("hello", "hi-IN", "en-US-Fake-Female")


@pytest.mark.asyncio
async def test_fake_provider_returns_valid_mp3_frames() -> None:
    provider = FakeTTSProvider()
    voices = await provider.list_voices("en-US")

    audio = await provider.synthesize("offline test", "en-US", voices[0].voice_name)

    assert_valid_mpeg1_layer3_frames(audio)


@pytest.mark.asyncio
async def test_google_provider_caches_voice_catalogue() -> None:
    client = Mock()
    client.list_voices.return_value = SimpleNamespace(
        voices=[
            SimpleNamespace(
                name="en-US-Test-A",
                language_codes=["en-US"],
                ssml_gender=1,
            ),
            SimpleNamespace(
                name="hi-IN-Test-B",
                language_codes=["hi-IN"],
                ssml_gender=2,
            ),
        ]
    )
    provider = GoogleCloudTTSProvider(client=client)

    first = await provider.list_voices("en-US")
    second = await provider.list_voices("hi-IN")

    assert [voice.voice_name for voice in first] == ["en-US-Test-A"]
    assert [voice.language_name for voice in second] == ["Hindi"]
    assert client.list_voices.call_count == 1


@pytest.mark.asyncio
async def test_google_provider_requests_mp3_audio() -> None:
    client = Mock()
    client.synthesize_speech.return_value.audio_content = b"google-mp3"
    provider = GoogleCloudTTSProvider(client=client)

    audio = await provider.synthesize("hello", "en-US", "en-US-Test-A")

    assert audio == b"google-mp3"
    request = client.synthesize_speech.call_args.kwargs
    assert request["input"].text == "hello"
    assert request["voice"].language_code == "en-US"
    assert request["voice"].name == "en-US-Test-A"
    assert request["audio_config"].audio_encoding == texttospeech.AudioEncoding.MP3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider_error", "domain_error"),
    [
        (ResourceExhausted("quota"), TTSQuotaExceededError),
        (GoogleAPICallError("unavailable"), TTSProviderUnavailableError),
        (InvalidArgument("invalid request"), TTSValidationError),
    ],
)
async def test_google_provider_translates_synthesis_errors(
    provider_error: Exception,
    domain_error: type[Exception],
) -> None:
    client = Mock()
    client.synthesize_speech.side_effect = provider_error
    provider = GoogleCloudTTSProvider(client=client)

    with pytest.raises(domain_error):
        await provider.synthesize("hello", "en-US", "en-US-Test-A")


def test_google_provider_fails_startup_when_service_account_file_is_invalid(
    tmp_path: Path,
) -> None:
    credentials = tmp_path / "service-account.json"
    credentials.write_text("not a service-account document", encoding="utf-8")
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://user:password@127.0.0.1/tts_dev",
        JWT_SECRET_KEY="test-secret-key-that-is-at-least-32-characters",
        TTS_PROVIDER="google",
        GOOGLE_APPLICATION_CREDENTIALS=credentials,
    )
    application = create_app(settings)

    from fastapi.testclient import TestClient

    with pytest.raises(RuntimeError, match="credentials are invalid"):
        with TestClient(application):
            pass


def test_local_audio_storage_saves_atomically_and_resolves_path(tmp_path: Path) -> None:
    storage = LocalAudioStorage(tmp_path / "private-audio")
    user_id = uuid4()
    generation_id = uuid4()
    payload = b"private-audio"

    relative_path, size = storage.save_audio(user_id, generation_id, payload)

    saved_path = storage.resolve_audio_path(relative_path)
    assert saved_path.read_bytes() == payload
    assert size == len(payload)
    assert relative_path == f"{user_id}/{generation_id}.mp3"
    assert list(saved_path.parent.glob("*.tmp")) == []


@pytest.mark.parametrize("relative_path", ["../outside.mp3", "nested/../../outside.mp3"])
def test_local_audio_storage_rejects_path_traversal(
    tmp_path: Path,
    relative_path: str,
) -> None:
    storage = LocalAudioStorage(tmp_path / "private-audio")

    with pytest.raises(AudioPathError):
        storage.resolve_audio_path(relative_path)


def test_local_audio_storage_delete_is_idempotent_and_surfaces_os_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = LocalAudioStorage(tmp_path / "private-audio")
    relative_path, _ = storage.save_audio(uuid4(), uuid4(), b"audio")
    audio_path = storage.resolve_audio_path(relative_path)
    storage.delete_audio(relative_path)
    storage.delete_audio(relative_path)
    assert not audio_path.exists()

    original_unlink = Path.unlink

    def fail_for_audio(path: Path, missing_ok: bool = False) -> None:
        if path == audio_path:
            raise OSError("simulated file lock")
        original_unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", fail_for_audio)
    with pytest.raises(OSError, match="simulated file lock"):
        storage.delete_audio(relative_path)


def test_local_audio_storage_cleans_temp_file_after_atomic_replace_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = LocalAudioStorage(tmp_path / "private-audio")

    def fail_replace(_source: Path, _destination: Path) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr("app.storage.audio_storage.os.replace", fail_replace)
    with pytest.raises(OSError, match="simulated replace failure"):
        storage.save_audio(uuid4(), uuid4(), b"audio")
    assert list((tmp_path / "private-audio").rglob("*.tmp")) == []


@pytest.mark.asyncio
async def test_voices_endpoint_requires_auth_and_filters_languages(client: AsyncClient) -> None:
    unauthenticated = await client.get("/api/voices")
    assert unauthenticated.status_code == 401

    registration = await client.post(
        "/api/auth/register",
        json={"email": "voices@example.com", "password": "secure-password"},
    )
    assert registration.status_code == 201
    login = await client.post(
        "/api/auth/login",
        json={"email": "voices@example.com", "password": "secure-password"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = await client.get("/api/voices?language=hi-IN", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["provider_mode"] == "fake"
    assert len(body["voices"]) == 2
    assert all(voice["language_code"] == "hi-IN" for voice in body["voices"])
