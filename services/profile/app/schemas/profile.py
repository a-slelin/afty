import uuid
from datetime import date
from typing import Literal

from affinity_common.validation import ensure_adult
from pydantic import BaseModel, Field, field_validator, model_validator

Gender = Literal["male", "female"]
PreferredGender = Literal["male", "female", "any"]
# «Что ищу» — ключи вариантов, подписи на фронтенде
LookingFor = Literal["relationship", "dating", "friendship", "walks", "chatting", "travel", "sport", "undecided"]


class ProfileUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=50)
    birth_date: date
    gender: Gender
    city: str = Field(min_length=1, max_length=100)
    bio: str = Field(default="", max_length=500)
    interests: list[str] = Field(default_factory=list, max_length=10)

    _check_age = field_validator("birth_date")(ensure_adult)

    @field_validator("display_name", "city")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Поле не может быть пустым")
        return value

    @field_validator("interests")
    @classmethod
    def _normalize_interests(cls, values: list[str]) -> list[str]:
        result: list[str] = []
        for raw in values:
            tag = raw.strip().lower()
            if not tag:
                continue
            if len(tag) > 30:
                raise ValueError("Интерес не длиннее 30 символов")
            if tag not in result:
                result.append(tag)
        return result


class PhotoOut(BaseModel):
    id: uuid.UUID
    url: str
    position: int


class Preferences(BaseModel):
    min_age: int = Field(default=18, ge=18, le=100)
    max_age: int = Field(default=100, ge=18, le=100)
    gender: PreferredGender = "any"
    city: str | None = Field(default=None, max_length=100)

    @field_validator("city")
    @classmethod
    def _empty_city(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None

    @model_validator(mode="after")
    def _check_range(self) -> "Preferences":
        if self.min_age > self.max_age:
            raise ValueError("Минимальный возраст не может быть больше максимального")
        return self


class ProfileOut(BaseModel):
    user_id: uuid.UUID
    display_name: str
    birth_date: date
    age: int
    gender: str
    city: str
    bio: str
    interests: list[str]
    looking_for: list[str]
    photos: list[PhotoOut]
    preferences: Preferences
    is_hidden: bool
    test_completed: bool
    # Анкета попадает в ленту других, если есть фото, пройден тест и она не скрыта
    is_visible_in_feed: bool


class Visibility(BaseModel):
    is_hidden: bool


class BanUpdate(BaseModel):
    banned: bool


class LookingForUpdate(BaseModel):
    looking_for: list[LookingFor] = Field(max_length=8)

    @field_validator("looking_for")
    @classmethod
    def _unique(cls, values: list[str]) -> list[str]:
        values = list(dict.fromkeys(values))
        if "undecided" in values and len(values) > 1:
            raise ValueError("«Пока не знаю» нельзя сочетать с другими вариантами")
        return values


class ScaleOption(BaseModel):
    value: int
    label: str


class Question(BaseModel):
    id: int
    text: str
    options: list[ScaleOption]


class Answer(BaseModel):
    question_id: int
    answer: int = Field(ge=0, le=4, description="4 — да, 3 — скорее да, 2 — нейтрально, 1 — скорее нет, 0 — нет")


class TestAnswers(BaseModel):
    answers: list[Answer]


class Card(BaseModel):
    """Публичная карточка анкеты (лента, мэтчи, чат)."""

    user_id: uuid.UUID
    display_name: str
    age: int
    gender: str
    city: str
    bio: str
    interests: list[str]
    looking_for: list[str] = Field(default_factory=list)
    photos: list[str]
    is_hidden: bool = False
    compatibility: int | None = None


class CardsRequest(BaseModel):
    user_ids: list[uuid.UUID] = Field(max_length=500)
    viewer_id: uuid.UUID | None = None


class FeedRequest(BaseModel):
    user_id: uuid.UUID
    exclude: list[uuid.UUID] = Field(default_factory=list)
    limit: int = Field(default=10, ge=1, le=50)


class CompatibilityOut(BaseModel):
    compatibility: int | None
