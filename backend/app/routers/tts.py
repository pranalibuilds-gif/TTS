from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import RateLimitExceeded, SlidingWindowRateLimiter
from app.db.session import get_db
from app.dependencies import (
    get_audio_storage,
    get_current_user,
    get_rate_limiter,
    get_settings,
    get_tts_provider,
)
from app.models.user import User
from app.providers.base import (
    TTSProvider,
    TTSProviderUnavailableError,
    TTSQuotaExceededError,
    TTSValidationError,
)
from app.schemas.tts import (
    FavoriteRequest,
    GenerationListResponse,
    GenerationResponse,
    TTSRequest,
    VoiceListResponse,
    VoiceResponse,
)
from app.services.generation_errors import NotFoundError
from app.services.tts_service import (
    create_generation,
    delete_generation,
    get_user_generation,
    list_generations,
    toggle_favorite,
)
from app.storage.audio_storage import AudioPathError, LocalAudioStorage

router: APIRouter = APIRouter(prefix="/api", tags=["tts"])


@router.get("/voices", response_model=VoiceListResponse)
async def list_voices(
    _user: Annotated[User, Depends(get_current_user)],
    provider: Annotated[TTSProvider, Depends(get_tts_provider)],
    language: Annotated[str | None, Query(min_length=2, max_length=16)] = None,
) -> VoiceListResponse:
    voices = await provider.list_voices(language)
    return VoiceListResponse(
        provider_mode=provider.provider_name,
        voices=[VoiceResponse.model_validate(voice) for voice in voices],
    )


async def enforce_tts_rate_limit(
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
) -> None:
    client_ip = request.client.host if request.client is not None else "unknown"
    try:
        limiter.check(str(user.id), client_ip)
    except RateLimitExceeded as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="TTS request rate limit exceeded",
            headers={"Retry-After": str(error.retry_after)},
        ) from error


def provider_http_error(
    error: TTSValidationError | TTSQuotaExceededError | TTSProviderUnavailableError,
) -> HTTPException:
    if isinstance(error, TTSValidationError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )
    if isinstance(error, TTSQuotaExceededError):
        return HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
        )
    if isinstance(error, TTSProviderUnavailableError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        )
    raise AssertionError(f"Unmapped TTS provider error: {type(error).__name__}")


@router.post(
    "/tts",
    response_model=GenerationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_tts_rate_limit)],
)
async def create_tts_generation(
    payload: TTSRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[TTSProvider, Depends(get_tts_provider)],
    storage: Annotated[LocalAudioStorage, Depends(get_audio_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GenerationResponse:
    try:
        generation = await create_generation(
            db=db,
            provider=provider,
            storage=storage,
            settings=settings,
            user_id=user.id,
            text=payload.text,
            language_code=payload.language_code,
            voice_name=payload.voice_name,
        )
    except (TTSValidationError, TTSQuotaExceededError, TTSProviderUnavailableError) as error:
        raise provider_http_error(error) from error
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist generation",
        ) from error
    return GenerationResponse.model_validate(generation)


@router.get("/generations", response_model=GenerationListResponse)
async def get_generations(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    favorites_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> GenerationListResponse:
    generations, total = await list_generations(
        db,
        user.id,
        favorites_only=favorites_only,
        limit=limit,
        offset=offset,
    )
    return GenerationListResponse(
        generations=[GenerationResponse.model_validate(item) for item in generations],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/generations/{generation_id}/audio")
async def get_generation_audio(
    generation_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[LocalAudioStorage, Depends(get_audio_storage)],
) -> FileResponse:
    try:
        generation = await get_user_generation(db, user.id, generation_id)
        audio_path = storage.resolve_audio_path(generation.audio_rel_path)
    except NotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Generation not found",
        ) from error
    except AudioPathError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio file not found",
        ) from error

    if not audio_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio file not found")
    return FileResponse(
        audio_path,
        media_type="audio/mpeg",
        filename=f"tts-{generation_id}.mp3",
    )


@router.patch(
    "/generations/{generation_id}/favorite",
    response_model=GenerationResponse,
)
async def patch_generation_favorite(
    generation_id: UUID,
    payload: FavoriteRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GenerationResponse:
    try:
        generation = await toggle_favorite(db, user.id, generation_id, payload.is_favorite)
    except NotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Generation not found",
        ) from error
    return GenerationResponse.model_validate(generation)


@router.delete("/generations/{generation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_generation(
    generation_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[LocalAudioStorage, Depends(get_audio_storage)],
) -> Response:
    try:
        await delete_generation(db, storage, user.id, generation_id)
    except NotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Generation not found",
        ) from error
    except (AudioPathError, OSError) as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove audio artifact; generation retained",
        ) from error
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete generation; retry the request",
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
