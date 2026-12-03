from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings

password_hash = PasswordHash.recommended()
_DUMMY_PASSWORD_HASH = password_hash.hash("unusable-password-for-timing-equalization")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(user_id: UUID, settings: Settings) -> str:
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    secret = settings.JWT_SECRET_KEY
    if secret is None:
        raise RuntimeError("JWT_SECRET_KEY must be configured")

    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": expires_at},
        secret.get_secret_value(),
        algorithm="HS256",
    )


def decode_access_token(token: str, settings: Settings) -> UUID:
    secret = settings.JWT_SECRET_KEY
    if secret is None:
        raise RuntimeError("JWT_SECRET_KEY must be configured")

    payload = jwt.decode(
        token,
        secret.get_secret_value(),
        algorithms=["HS256"],
        options={"require": ["exp", "sub"]},
    )
    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise jwt.InvalidTokenError("Token subject must be a UUID")
    try:
        return UUID(subject)
    except ValueError as error:
        raise jwt.InvalidTokenError("Token subject must be a UUID") from error
