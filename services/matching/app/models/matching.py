import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, SmallInteger, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Like(Base):
    __tablename__ = "likes"
    __table_args__ = (UniqueConstraint("from_user", "to_user"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    from_user: Mapped[uuid.UUID] = mapped_column(nullable=False)
    to_user: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    is_super: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Заполняется только при is_super = true
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Match(Base):
    __tablename__ = "matches"
    # Пара хранится упорядоченно: user_a < user_b
    __table_args__ = (UniqueConstraint("user_a", "user_b"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_a: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_b: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    # % совместимости на момент мэтча
    compatibility: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Skip(Base):
    """«Пропустить» — анкета не показывается в ленте SKIP_HIDE_DAYS дней с даты created_at."""

    __tablename__ = "skips"

    from_user: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    to_user: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Block(Base):
    """Блокировка пользователя пользователем: пропадает из ленты, общение ограничено."""

    __tablename__ = "blocks"

    blocker_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    blocked_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
