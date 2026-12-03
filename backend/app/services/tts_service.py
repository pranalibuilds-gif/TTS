import unicodedata
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.generation import Generation
from app.providers.base import TTSProvider, TTSValidationError
from app.services.generation_errors import NotFoundError
from app.storage.audio_storage import LocalAudioStorage

_ALLOWED_CONTROLS = {"\n", "\r", "\t"}


def normalize_and_validate_text(text: str, settings: Settings) -> tuple[str, int, int]:
    if any(
        unicodedata.category(character) == "Cc" and character not in _ALLOWED_CONTROLS
        for character in text
    ):
        raise TTSValidationError("Text contains unsupported control characters")
    normalized_text = text.strip()
    if not normalized_text:
        raise TTSValidationError("Text must not be empty")

    char_count = len(normalized_text)
    utf8_byte_count = len(normalized_text.encode("utf-8"))
    if char_count > settings.MAX_TEXT_CHARS:
        raise TTSValidationError(f"Text exceeds the {settings.MAX_TEXT_CHARS}-character limit")
    if utf8_byte_count > settings.MAX_TEXT_UTF8_BYTES:
        raise TTSValidationError(
            f"Text exceeds the {settings.MAX_TEXT_UTF8_BYTES}-byte UTF-8 limit"
        )
    return normalized_text, char_count, utf8_byte_count


async def create_generation(
    db: AsyncSession,
    provider: TTSProvider,
    storage: LocalAudioStorage,
    settings: Settings,
    user_id: UUID,
    text: str,
    language_code: str,
    voice_name: str,
) -> Generation:
    normalized_text, char_count, utf8_byte_count = normalize_and_validate_text(text, settings)
    available_voices = await provider.list_voices(language_code)
    if not any(voice.voice_name == voice_name for voice in available_voices):
        raise TTSValidationError("The selected voice is not supported for this language")

    audio_bytes = await provider.synthesize(normalized_text, language_code, voice_name)
    generation_id = uuid4()
    generation = Generation(
        id=generation_id,
        user_id=user_id,
        text=normalized_text,
        char_count=char_count,
        utf8_byte_count=utf8_byte_count,
        language_code=language_code,
        voice_name=voice_name,
        provider_mode=provider.provider_name,
        audio_rel_path="",
        file_size_bytes=0,
    )

    audio_rel_path, file_size_bytes = storage.save_audio(
        user_id,
        generation_id,
        audio_bytes,
    )
    generation.audio_rel_path = audio_rel_path
    generation.file_size_bytes = file_size_bytes
    db.add(generation)
    try:
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        storage.delete_audio(audio_rel_path)
        raise
    await db.refresh(generation)
    return generation


async def list_generations(
    db: AsyncSession,
    user_id: UUID,
    favorites_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Generation], int]:
    filters = [Generation.user_id == user_id]
    if favorites_only:
        filters.append(Generation.is_favorite.is_(True))

    total = await db.scalar(select(func.count()).select_from(Generation).where(*filters))
    result = await db.scalars(
        select(Generation)
        .where(*filters)
        .order_by(Generation.created_at.desc(), Generation.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result), int(total or 0)


async def get_user_generation(
    db: AsyncSession,
    user_id: UUID,
    generation_id: UUID,
) -> Generation:
    generation = await db.scalar(
        select(Generation).where(
            Generation.id == generation_id,
            Generation.user_id == user_id,
        )
    )
    if generation is None:
        raise NotFoundError("Generation not found")
    return generation


async def toggle_favorite(
    db: AsyncSession,
    user_id: UUID,
    generation_id: UUID,
    is_favorite: bool,
) -> Generation:
    generation = await get_user_generation(db, user_id, generation_id)
    generation.is_favorite = is_favorite
    await db.commit()
    await db.refresh(generation)
    return generation


async def delete_generation(
    db: AsyncSession,
    storage: LocalAudioStorage,
    user_id: UUID,
    generation_id: UUID,
) -> None:
    generation = await get_user_generation(db, user_id, generation_id)
    storage.delete_audio(generation.audio_rel_path)
    await db.delete(generation)
    try:
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        raise
