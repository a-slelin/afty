from datetime import UTC, datetime

from affinity_common.errors import Conflict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories.users import UserRepository
from app.schemas.auth import RegisterRequest
from app.services.passwords import hash_password


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)

    async def register(self, data: RegisterRequest) -> User:
        email = data.email.lower()
        if await self.users.get_by_email(email):
            raise Conflict("Пользователь с таким email уже существует")
        user = User(
            email=email,
            password_hash=await hash_password(data.password),
            role="user",
            consent_at=datetime.now(UTC),
        )
        try:
            await self.users.add(user)
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            if await self.users.get_by_email(email):
                raise Conflict("Пользователь с таким email уже существует")
            raise
        return user
