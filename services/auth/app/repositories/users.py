import uuid
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken, User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def lock(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id, with_for_update=True, populate_existing=True)

    async def expired_blocks(self, now: datetime) -> list[uuid.UUID]:
        return list(await self.session.scalars(
            select(User.id).where(User.blocked_until <= now).order_by(User.blocked_until).limit(100)
        ))

    async def get_by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(func.lower(User.email) == email.lower()))

    async def add(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        return user

    async def delete(self, user: User) -> None:
        await self.session.delete(user)

    async def search(self, email: str | None, limit: int, offset: int) -> list[User]:
        query = select(User).order_by(User.created_at.desc()).limit(limit).offset(offset)
        if email:
            query = query.where(User.email.ilike(f"%{email}%"))
        return list(await self.session.scalars(query))


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, token: RefreshToken) -> None:
        self.session.add(token)
        await self.session.flush()

    async def get(self, token_id: uuid.UUID) -> RefreshToken | None:
        return await self.session.get(RefreshToken, token_id)

    async def active_ids_for_user(self, user_id: uuid.UUID, now: datetime) -> list[uuid.UUID]:
        query = select(RefreshToken.id).where(
            RefreshToken.user_id == user_id, RefreshToken.revoked.is_(False), RefreshToken.expires_at > now
        )
        return list(await self.session.scalars(query))

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(update(RefreshToken).where(RefreshToken.user_id == user_id).values(revoked=True))

    async def delete_expired(self, now: datetime) -> None:
        await self.session.execute(delete(RefreshToken).where(RefreshToken.expires_at < now))
