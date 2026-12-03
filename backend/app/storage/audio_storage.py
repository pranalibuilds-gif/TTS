import os
import tempfile
from pathlib import Path
from uuid import UUID

from app.core.config import Settings


class AudioPathError(ValueError):
    pass


class LocalAudioStorage:
    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir.resolve()

    @classmethod
    def from_settings(cls, settings: Settings) -> "LocalAudioStorage":
        return cls(settings.resolved_audio_storage_dir)

    def _resolve_contained_path(self, path: Path) -> Path:
        base_dir = self._base_dir.resolve()
        resolved_path = path.resolve()
        try:
            resolved_path.relative_to(base_dir)
        except ValueError as error:
            raise AudioPathError("Audio path must remain inside private storage") from error
        if resolved_path == base_dir:
            raise AudioPathError("Audio path must identify a file inside private storage")
        return resolved_path

    def save_audio(
        self,
        user_id: UUID,
        generation_id: UUID,
        audio_bytes: bytes,
    ) -> tuple[str, int]:
        self._base_dir.mkdir(parents=True, exist_ok=True)
        relative_path = Path(str(user_id)) / f"{generation_id}.mp3"
        target_path = self._resolve_contained_path(self._base_dir / relative_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path = self._resolve_contained_path(target_path)

        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target_path.parent,
                prefix=f".{generation_id}.",
                suffix=".tmp",
                delete=False,
            ) as temp_file:
                temp_path = Path(temp_file.name)
                temp_file.write(audio_bytes)
            os.replace(temp_path, target_path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

        return relative_path.as_posix(), len(audio_bytes)

    def resolve_audio_path(self, relative_path: str) -> Path:
        candidate = Path(relative_path)
        if candidate.is_absolute():
            raise AudioPathError("Audio path must be relative to private storage")
        return self._resolve_contained_path(self._base_dir / candidate)

    def delete_audio(self, relative_path: str) -> None:
        self.resolve_audio_path(relative_path).unlink(missing_ok=True)
