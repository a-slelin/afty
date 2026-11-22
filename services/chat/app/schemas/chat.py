import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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


class PresenceOut(BaseModel):
    user_id: uuid.UUID
    status: PresenceStatus
    last_seen_at: datetime | None


class TypingOut(BaseModel):
    typing: bool
