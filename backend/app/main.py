from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.providers.factory import get_tts_provider
from app.storage.audio_storage import LocalAudioStorage


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        app_settings.validate_runtime_configuration()
        database_url = app_settings.DATABASE_URL
        if database_url is None:
            raise RuntimeError("DATABASE_URL must be configured")
        tts_provider = get_tts_provider(app_settings)
        engine: AsyncEngine = create_async_engine(
            database_url,
            pool_pre_ping=True,
        )
        application.state.settings = app_settings
        application.state.engine = engine
        application.state.session_factory = async_sessionmaker(
            engine,
            expire_on_commit=False,
        )
        application.state.tts_provider = tts_provider
        application.state.audio_storage = LocalAudioStorage.from_settings(app_settings)
        application.state.rate_limiter = SlidingWindowRateLimiter(limit=10, window_seconds=60)
        try:
            yield
        finally:
            try:
                await anyio.to_thread.run_sync(tts_provider.close)
            finally:
                await engine.dispose()

    application = FastAPI(title="Text-to-Speech API", lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from app.routers.auth import router as auth_router
    from app.routers.health import router as health_router
    from app.routers.tts import router as tts_router

    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(tts_router)
    return application


app = create_app()

__all__ = ["app", "create_app"]
