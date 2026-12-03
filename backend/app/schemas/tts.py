from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TTSRequest(StrictSchema):
    text: str
    language_code: str = Field(min_length=2, max_length=16)
    voice_name: str = Field(min_length=1, max_length=100)


class FavoriteRequest(StrictSchema):
    is_favorite: bool


class VoiceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    voice_name: str
    display_name: str
    language_code: str
    language_name: str
    gender: str


class VoiceListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_mode: Literal["fake", "google"]
    voices: list[VoiceResponse]


class GenerationResponse(StrictSchema):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    text: str
    char_count: int
    utf8_byte_count: int
    language_code: str
    voice_name: str
    provider_mode: Literal["fake", "google"]
    file_size_bytes: int
    is_favorite: bool
    created_at: datetime


class GenerationListResponse(StrictSchema):
    generations: list[GenerationResponse]
    total: int
    limit: int
    offset: int
