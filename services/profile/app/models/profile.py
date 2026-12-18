import uuid
from datetime import date, datetime

from sqlalchemy import ARRAY, Boolean, Column, Date, DateTime, ForeignKey, Integer, SmallInteger, String, Table, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

profile_interests = Table(
    "profile_interests",
    Base.metadata,
    Column("profile_id", ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True),
    Column("interest_id", ForeignKey("interests.id", ondelete="CASCADE"), primary_key=True),
)


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Ссылка на auth.users.id по значению, без FK между сервисами
    user_id: Mapped[uuid.UUID] = mapped_column(unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)
    birth_date: Mapped[date] = mapped_column(Date, nullable=False)
    gender: Mapped[str] = mapped_column(String(16), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # Забанен администратором (не путать с is_hidden — это выбор самого пользователя)
    is_banned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # «Что ищу»: ключи из LOOKING_FOR (отношения, дружба, прогулки…)
    looking_for: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), nullable=False, default=list, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    photos: Mapped[list["Photo"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="Photo.position"
    )
    interests: Mapped[list["Interest"]] = relationship(secondary=profile_interests, order_by="Interest.name")
    preference: Mapped["Preference | None"] = relationship(cascade="all, delete-orphan", uselist=False)
    answers: Mapped[list["CompatibilityAnswer"]] = relationship(
        cascade="all, delete-orphan", order_by="CompatibilityAnswer.question_id"
    )


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    profile: Mapped[Profile] = relationship(back_populates="photos")


class Interest(Base):
    __tablename__ = "interests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)


class Preference(Base):
    __tablename__ = "preferences"

    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    min_age: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=18)
    max_age: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=100)
    # 'male' | 'female' | 'any'
    gender: Mapped[str] = mapped_column(String(16), nullable=False, default="any")
    # None — любой город
    city: Mapped[str | None] = mapped_column(String(100))


class CompatibilityAnswer(Base):
    __tablename__ = "compatibility_answers"

    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    answer: Mapped[int] = mapped_column(SmallInteger, nullable=False)
