import uuid

from pydantic import BaseModel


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


class FeedCard(Card):
    # Если этот пользователь уже отправил вам супер-лайк — его сообщение видно сразу
    super_like_message: str | None = None
