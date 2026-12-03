from app.core.config import Settings
from app.providers.base import TTSProvider
from app.providers.fake_tts import FakeTTSProvider
from app.providers.google_tts import GoogleCloudTTSProvider


def get_tts_provider(settings: Settings) -> TTSProvider:
    if settings.TTS_PROVIDER == "fake":
        return FakeTTSProvider()
    credentials_path = settings.GOOGLE_APPLICATION_CREDENTIALS
    if credentials_path is None:
        raise RuntimeError("Google TTS requires GOOGLE_APPLICATION_CREDENTIALS")
    return GoogleCloudTTSProvider(credentials_path=credentials_path)
