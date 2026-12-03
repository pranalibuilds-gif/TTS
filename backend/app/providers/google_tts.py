import asyncio
from pathlib import Path
from typing import Literal, NoReturn

import anyio
from google.api_core.exceptions import (
    GoogleAPICallError,
    InvalidArgument,
    ResourceExhausted,
    RetryError,
)
from google.auth.exceptions import GoogleAuthError
from google.cloud import texttospeech
from google.oauth2 import service_account

from app.providers.base import (
    TTSProviderUnavailableError,
    TTSQuotaExceededError,
    TTSValidationError,
    VoiceInfo,
)

_LANGUAGE_NAMES: dict[str, str] = {
    "de": "German",
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "gu": "Gujarati",
    "hi": "Hindi",
    "mr": "Marathi",
}


def _raise_provider_error(error: Exception) -> NoReturn:
    if isinstance(error, ResourceExhausted):
        raise TTSQuotaExceededError("Google Cloud Text-to-Speech quota was exceeded") from error
    if isinstance(error, InvalidArgument):
        raise TTSValidationError("Google Cloud Text-to-Speech rejected the request") from error
    if isinstance(error, (GoogleAPICallError, RetryError, TimeoutError)):
        raise TTSProviderUnavailableError(
            "Google Cloud Text-to-Speech is temporarily unavailable"
        ) from error
    raise error


class GoogleCloudTTSProvider:
    provider_name: Literal["google"] = "google"

    def __init__(
        self,
        credentials_path: Path | None = None,
        client: texttospeech.TextToSpeechClient | None = None,
    ) -> None:
        if client is not None:
            self._client = client
        elif credentials_path is not None:
            try:
                credentials = service_account.Credentials.from_service_account_file(
                    str(credentials_path)
                )
            except (GoogleAuthError, OSError, ValueError) as error:
                raise RuntimeError(
                    "Google Cloud Text-to-Speech service-account credentials are invalid"
                ) from error
            self._client = texttospeech.TextToSpeechClient(credentials=credentials)
        else:
            raise RuntimeError("Google service-account credentials are required")
        self._voices: tuple[VoiceInfo, ...] | None = None
        self._voices_lock = asyncio.Lock()

    def _fetch_voices(self) -> tuple[VoiceInfo, ...]:
        response = self._client.list_voices()
        voices: list[VoiceInfo] = []
        for voice in response.voices:
            gender = texttospeech.SsmlVoiceGender(voice.ssml_gender).name
            for language_code in voice.language_codes:
                language_prefix = language_code.split("-", maxsplit=1)[0].lower()
                voices.append(
                    VoiceInfo(
                        voice_name=voice.name,
                        display_name=voice.name,
                        language_code=language_code,
                        language_name=_LANGUAGE_NAMES.get(language_prefix, language_code),
                        gender=gender,
                    )
                )
        return tuple(voices)

    async def list_voices(self, language_code: str | None = None) -> list[VoiceInfo]:
        if self._voices is None:
            async with self._voices_lock:
                if self._voices is None:
                    try:
                        self._voices = await anyio.to_thread.run_sync(self._fetch_voices)
                    except (
                        ResourceExhausted,
                        InvalidArgument,
                        GoogleAPICallError,
                        RetryError,
                        TimeoutError,
                    ) as error:
                        _raise_provider_error(error)
        voices = self._voices
        assert voices is not None
        if language_code is not None:
            return [voice for voice in voices if voice.language_code == language_code]
        return list(voices)

    async def synthesize(
        self,
        text: str,
        language_code: str,
        voice_name: str,
    ) -> bytes:
        request_input = texttospeech.SynthesisInput(text=text)
        voice = texttospeech.VoiceSelectionParams(
            language_code=language_code,
            name=voice_name,
        )
        audio_config = texttospeech.AudioConfig(
            audio_encoding=texttospeech.AudioEncoding.MP3,
        )
        try:
            response = await anyio.to_thread.run_sync(
                lambda: self._client.synthesize_speech(
                    input=request_input,
                    voice=voice,
                    audio_config=audio_config,
                )
            )
        except (
            ResourceExhausted,
            InvalidArgument,
            GoogleAPICallError,
            RetryError,
            TimeoutError,
        ) as error:
            _raise_provider_error(error)
        return bytes(response.audio_content)

    def close(self) -> None:
        self._client.transport.close()
