from pathlib import Path
from typing import Literal

from app.providers.base import TTSValidationError, VoiceInfo

_LANGUAGES = {
    "en-US": ("English (United States)", "United States"),
    "hi-IN": ("Hindi", "India"),
    "mr-IN": ("Marathi", "India"),
    "gu-IN": ("Gujarati", "India"),
    "es-ES": ("Spanish", "Spain"),
    "fr-FR": ("French", "France"),
    "de-DE": ("German", "Germany"),
}

_VOICES = tuple(
    VoiceInfo(
        voice_name=f"{language_code}-Fake-{gender.title()}",
        display_name=f"{language_name} {gender.title()} (offline demo)",
        language_code=language_code,
        language_name=language_name,
        gender=gender.upper(),
    )
    for language_code, (language_name, _region) in _LANGUAGES.items()
    for gender in ("female", "male")
)

_AUDIO_FIXTURE = Path(__file__).parent / "assets" / "silence.mp3"


class FakeTTSProvider:
    provider_name: Literal["fake"] = "fake"

    async def list_voices(self, language_code: str | None = None) -> list[VoiceInfo]:
        if language_code is None:
            return list(_VOICES)
        return [voice for voice in _VOICES if voice.language_code == language_code]

    async def synthesize(
        self,
        text: str,
        language_code: str,
        voice_name: str,
    ) -> bytes:
        matching_voice = next(
            (
                voice
                for voice in _VOICES
                if voice.language_code == language_code and voice.voice_name == voice_name
            ),
            None,
        )
        if matching_voice is None:
            raise TTSValidationError("The selected voice is not supported for this language")
        if not text.strip():
            raise TTSValidationError("Text must not be empty")
        return _AUDIO_FIXTURE.read_bytes()

    def close(self) -> None:
        return None
