from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserRegisterRequest(StrictSchema):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLoginRequest(StrictSchema):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(StrictSchema):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserResponse(StrictSchema):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    email: EmailStr
    created_at: datetime
