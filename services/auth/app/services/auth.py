import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from affinity_common.errors import Conflict, Forbidden, NotFound, Unauthorized
from affinity_common.redis import rate_limit, reset_rate_limit
from affinity_common.security import ACCESS, REFRESH, ROLE_ADMIN, ROLE_USER, SCOPE_ADMIN, SCOPE_DEBUG, TokenCodec
from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models import RefreshToken, User
from app.repositories.users import RefreshTokenRepository, UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenPair
from app.services.passwords import hash_password, verify_password


def refresh_key(jti: str) -> str:
    return f"auth:refresh:{jti}"


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(self, session: AsyncSession, redis: Redis, settings: Settings, codec: TokenCodec) -> None:
        self.session = session
        self.redis = redis
        self.settings = settings
        self.codec = codec
        self.users = UserRepository(session)
        self.tokens = RefreshTokenRepository(session)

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

    async def login(self, data: LoginRequest, client_ip: str) -> TokenPair:
        rate_key = f"login:{client_ip}:{data.email.strip().lower()}"
        await rate_limit(
            self.redis,
            rate_key,
            self.settings.login_rate_limit,
            self.settings.login_rate_window_seconds,
            "Слишком много попыток входа",
        )
        user = await self.users.get_by_email(data.email.strip())
        if user is None or not await verify_password(data.password, user.password_hash):
            raise Unauthorized("Неверный email или пароль")
        if not user.is_active:
            raise Forbidden("Аккаунт заблокирован администратором")
        await reset_rate_limit(self.redis, rate_key)
        pair = TokenPair(access_token=self._issue_access(user), refresh_token=await self._issue_refresh(user))
        await self.session.commit()
        return pair

    async def refresh(self, refresh_token: str) -> str:
        payload = self.codec.decode(refresh_token, REFRESH)
        jti = payload["jti"]
        stored = await self.tokens.get(uuid.UUID(jti))
        if stored is None or stored.revoked or stored.token_hash != _hash_token(refresh_token):
            raise Unauthorized("Refresh-токен отозван")
        ttl = int((stored.expires_at - datetime.now(UTC)).total_seconds())
        if ttl <= 0:
            raise Unauthorized("Срок действия refresh-токена истёк")
        if not await self.redis.exists(refresh_key(jti)):
            await self.redis.set(refresh_key(jti), str(stored.user_id), ex=ttl)
        user = await self.users.get(stored.user_id)
        if user is None or not user.is_active:
            raise Unauthorized("Пользователь недоступен")
        return self._issue_access(user)

    async def logout(self, refresh_token: str) -> None:
        payload = self.codec.decode(refresh_token, REFRESH)
        jti = payload["jti"]
        stored = await self.tokens.get(uuid.UUID(jti))
        if stored is not None and stored.token_hash == _hash_token(refresh_token):
            stored.revoked = True
            await self.session.commit()
        await self.redis.delete(refresh_key(jti))

    async def get_user(self, user_id: str) -> User:
        user = await self.users.get(uuid.UUID(user_id))
        if user is None:
            raise NotFound("Пользователь не найден")
        return user

    def _scopes(self, user: User) -> list[str]:
        scopes = [ROLE_USER]
        if user.role == ROLE_ADMIN:
            scopes.append(SCOPE_ADMIN)
            if self.settings.debug_scope_enabled:
                scopes.append(SCOPE_DEBUG)
        return scopes

    def _issue_access(self, user: User) -> str:
        token, _ = self.codec.encode(
            str(user.id), ACCESS, self.settings.access_token_ttl_seconds, role=user.role, scopes=self._scopes(user)
        )
        return token

    async def _issue_refresh(self, user: User) -> str:
        ttl = self.settings.refresh_token_ttl_seconds
        token, jti = self.codec.encode(str(user.id), REFRESH, ttl)
        await self.tokens.add(
            RefreshToken(
                id=uuid.UUID(jti),
                user_id=user.id,
                token_hash=_hash_token(token),
                expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
            )
        )
        await self.redis.set(refresh_key(jti), str(user.id), ex=ttl)
        return token
