from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True, slots=True)
class VoiceInfo:
    voice_name: str
    display_name: str
    language_code: str
    language_name: str
    gender: str


class TTSValidationError(ValueError):
    pass


class TTSQuotaExceededError(Exception):
    pass


class TTSProviderUnavailableError(Exception):
    pass


class TTSProvider(Protocol):
    provider_name: Literal["fake", "google"]

    async def list_voices(self, language_code: str | None = None) -> list[VoiceInfo]: ...

    async def synthesize(
        self,
        text: str,
        language_code: str,
        voice_name: str,
    ) -> bytes: ...

    def close(self) -> None: ...
