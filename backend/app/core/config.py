from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str | None = None
    TEST_DATABASE_URL: str | None = None
    JWT_SECRET_KEY: SecretStr | None = None
    TTS_PROVIDER: Literal["fake", "google"] = "fake"
    GOOGLE_APPLICATION_CREDENTIALS: Path | None = None
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, gt=0)
    MAX_TEXT_CHARS: int = Field(default=5000, gt=0)
    MAX_TEXT_UTF8_BYTES: int = Field(default=5000, gt=0)
    AUDIO_STORAGE_DIR: Path = Path("storage/audio")
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    @field_validator("DATABASE_URL", "TEST_DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg scheme")
        return value

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_jwt_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 characters")
        return value

    def validate_runtime_configuration(self) -> None:
        if self.DATABASE_URL is None:
            raise RuntimeError("DATABASE_URL must be configured")
        if self.JWT_SECRET_KEY is None:
            raise RuntimeError("JWT_SECRET_KEY must be configured")

        if self.TTS_PROVIDER == "google":
            credentials = self.GOOGLE_APPLICATION_CREDENTIALS
            if credentials is None or not credentials.is_file():
                raise RuntimeError(
                    "Google TTS requires GOOGLE_APPLICATION_CREDENTIALS "
                    "to reference a readable credentials file"
                )
            try:
                with credentials.open("rb") as credential_file:
                    credential_file.read(1)
            except OSError as error:
                raise RuntimeError(
                    "Google TTS requires GOOGLE_APPLICATION_CREDENTIALS "
                    "to reference a readable credentials file"
                ) from error

    @property
    def provider_config_status(self) -> Literal["configured", "unconfigured"]:
        if self.TTS_PROVIDER == "fake":
            return "configured"
        credentials = self.GOOGLE_APPLICATION_CREDENTIALS
        if credentials is not None and credentials.is_file():
            return "configured"
        return "unconfigured"

    @property
    def resolved_audio_storage_dir(self) -> Path:
        if self.AUDIO_STORAGE_DIR.is_absolute():
            return self.AUDIO_STORAGE_DIR
        return BACKEND_DIR / self.AUDIO_STORAGE_DIR
