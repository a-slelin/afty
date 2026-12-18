import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class Card(BaseModel):
    """Карточка анкеты из profile-service."""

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
    is_hidden: bool = False


class FeedCard(Card):
    # Если этот пользователь уже отправил вам супер-лайк — его сообщение видно сразу
    super_like_message: str | None = None


class LikeRequest(BaseModel):
    to_user: uuid.UUID
    is_super: bool = False
    message: str | None = Field(
        default=None, max_length=500, description="Только для супер-лайка; если пусто — подставится сообщение-заглушка"
    )

class MatchOut(BaseModel):
    id: uuid.UUID
    user: Card | None
    compatibility: int | None
    created_at: datetime

class LikeResult(BaseModel):
    matched: bool
    match: MatchOut | None = None
    # Сообщение, которое ушло с супер-лайком (в т. ч. заглушка)
    message: str | None = None

class SuperLikeOut(BaseModel):
    from_user: Card
    message: str | None
    created_at: datetime

class IncomingLikeOut(SuperLikeOut):
    id: uuid.UUID
    is_super: bool
    seen_at: datetime | None


class SeenLikesRequest(BaseModel):
    ids: list[uuid.UUID] = Field(max_length=1000)


class SkipResult(BaseModel):
    missed_match: bool


class Limits(BaseModel):
    likes_limit: int
    likes_left: int
    super_likes_limit: int
    super_likes_left: int
    # Через сколько дней пропущенная анкета вернётся в ленту
    skip_hide_days: int = 7
    # Текст, который уйдёт с супер-лайком, если не написать своё сообщение
    super_like_default_message: str = ""


class SkipRequest(BaseModel):
    to_user: uuid.UUID

class BlockRequest(BaseModel):
    user_id: uuid.UUID

class BlockOut(BaseModel):
    user_id: uuid.UUID
    # Карточка заблокированного (None, если анкета удалена)
    user: Card | None = None
    created_at: datetime


class InternalMatch(BaseModel):
    id: uuid.UUID
    user_a: uuid.UUID
    user_b: uuid.UUID
    created_at: datetime
    blocked: bool = False
