import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PresenceStatus = Literal["today", "yesterday", "long_ago"]


class Card(BaseModel):
    user_id: uuid.UUID
    display_name: str
    age: int
    gender: str
    city: str
    bio: str
    interests: list[str]
    looking_for: list[str] = []
    photos: list[str]
    compatibility: int | None = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chat_id: uuid.UUID
    sender_id: uuid.UUID
    text: str
    sent_at: datetime


class SendMessage(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ChatOut(BaseModel):
    id: uuid.UUID
    match_id: uuid.UUID
    status: str
    last_message_at: datetime | None
    partner_id: uuid.UUID
    partner: Card | None
    # «был в сети»: сегодня / вчера / давно
    partner_status: PresenceStatus
    last_message: MessageOut | None = None


class SupportThread(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str | None = None
    last_message: MessageOut | None = None


class PresenceOut(BaseModel):
    user_id: uuid.UUID
    status: PresenceStatus
    last_seen_at: datetime | None


class TypingOut(BaseModel):
    typing: bool


class ReportRequest(BaseModel):
    target_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Опишите причину жалобы (минимум 3 символа)")
        return value


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reporter_id: uuid.UUID
    target_id: uuid.UUID
    reason: str
    status: str
    created_at: datetime
    # Имена из анкет — заполняются в списке жалоб администратора
    reporter_name: str | None = None
    target_name: str | None = None


class ArchiveResult(BaseModel):
    archived: int
