import uuid
from datetime import date, datetime
from typing import Literal

from affinity_common.validation import ensure_adult
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=64)
    birth_date: date
    consent: bool = Field(description="Согласие на обработку персональных данных")

    _check_age = field_validator("birth_date")(ensure_adult)

    @field_validator("password")
    @classmethod
    def _password_bytes(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Пароль слишком длинный")
        return value

    @field_validator("consent")
    @classmethod
    def _consent_given(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Необходимо согласие на обработку персональных данных")
        return value


class RegisterResponse(BaseModel):
    user_id: uuid.UUID


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=128)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str


class RefreshRequest(BaseModel):
    refresh_token: str


class AccessToken(BaseModel):
    access_token: str


class MeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: str
    consent_at: datetime
    created_at: datetime


class BlockRequest(BaseModel):
    duration: Literal["day", "week", "permanent"] = "permanent"


class UserAdminView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: str
    is_active: bool
    blocked_until: datetime | None
    created_at: datetime


class InternalUser(BaseModel):
    id: uuid.UUID
    role: str
    is_active: bool
