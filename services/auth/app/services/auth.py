import asyncio
import hashlib
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta

from affinity_common.errors import Conflict, Forbidden, NotFound, Unauthorized
from affinity_common.redis import rate_limit, reset_rate_limit
from affinity_common.security import (
    ACCESS,
    REFRESH,
    ROLE_ADMIN,
    ROLE_USER,
    SCOPE_ADMIN,
    SCOPE_DEBUG,
    TokenCodec,
    revoked_user_key,
)
from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.services import UserDataSync
from app.config import Settings
from app.models import RefreshToken, User
from app.repositories.users import RefreshTokenRepository, UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenPair
from app.services.passwords import hash_password, verify_password

logger = logging.getLogger(__name__)


def refresh_key(jti: str) -> str:
    return f"auth:refresh:{jti}"


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        redis: Redis,
        settings: Settings,
        codec: TokenCodec,
        cleaner: UserDataSync,
    ) -> None:
        self.session = session
        self.redis = redis
        self.settings = settings
        self.codec = codec
        self.cleaner = cleaner
        self.users = UserRepository(session)
        self.tokens = RefreshTokenRepository(session)

    # --- регистрация и вход ---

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
        # Выдача токенов и блокировка аккаунта сериализованы по одной записи.
        user = await self.users.lock(user.id)
        if user is None:
            raise Unauthorized("Пользователь недоступен")
        await self._release_if_expired(user)
        if not user.is_active:
            raise Forbidden("Аккаунт заблокирован администратором")
        # Успешный вход не должен «съедать» попытки: лимит — на подбор пароля
        await reset_rate_limit(self.redis, rate_key)
        # iat и метка отзыва имеют точность до секунды. Не выдаём уже отозванный токен.
        revoked = await self.redis.get(revoked_user_key(str(user.id)))
        while revoked is not None and int(revoked) == int(time.time()):
            await asyncio.sleep(max(0.001, int(revoked) + 1 - time.time()))
        pair = TokenPair(access_token=self._issue_access(user), refresh_token=await self._issue_refresh(user))
        await self.session.commit()
        return pair

    async def refresh(self, refresh_token: str) -> str:
        payload = self.codec.decode(refresh_token, REFRESH)
        jti = payload["jti"]
        user = await self.users.lock(uuid.UUID(payload["sub"]))
        if user is None or not user.is_active:
            raise Unauthorized("Пользователь недоступен")
        stored = await self.tokens.get(uuid.UUID(jti))
        if stored is None or stored.revoked or stored.token_hash != _hash_token(refresh_token):
            raise Unauthorized("Refresh-токен отозван")
        ttl = int((stored.expires_at - datetime.now(UTC)).total_seconds())
        if ttl <= 0:
            raise Unauthorized("Срок действия refresh-токена истёк")
        if not await self.redis.exists(refresh_key(jti)):
            await self.redis.set(refresh_key(jti), str(stored.user_id), ex=ttl)
        return self._issue_access(user)

    async def logout(self, refresh_token: str) -> None:
        payload = self.codec.decode(refresh_token, REFRESH)
        jti = payload["jti"]
        stored = await self.tokens.get(uuid.UUID(jti))
        if stored is not None and stored.token_hash == _hash_token(refresh_token):
            stored.revoked = True
            await self.session.commit()
        await self.redis.delete(refresh_key(jti))

    # --- аккаунт ---

    async def get_user(self, user_id: str) -> User:
        user = await self.users.get(uuid.UUID(user_id))
        if user is None:
            raise NotFound("Пользователь не найден")
        return user

    async def delete_account(self, user_id: str) -> None:
        user = await self.get_user(user_id)
        # Сначала удаляем данные в остальных сервисах: при сбое аккаунт остаётся, удаление можно повторить
        await self.cleaner.delete_user_data(user_id)
        await self._revoke_all_sessions(user)
        await self.users.delete(user)
        await self.session.commit()
        logger.info("user %s deleted", user_id)

    # --- администрирование ---

    async def release_expired_block(self, user_id: uuid.UUID) -> None:
        # Повторно проверяем срок под блокировкой: администратор мог успеть продлить бан.
        user = await self.users.lock(user_id)
        if user:
            await self._release_if_expired(user)
        await self.session.commit()

    async def _release_if_expired(self, user: User) -> None:
        if user.blocked_until and user.blocked_until <= datetime.now(UTC):
            await self._change_block(user, active=True)

    async def set_active(self, admin_id: str, user_id: uuid.UUID, active: bool, duration: str = "permanent") -> User:
        if str(user_id) == admin_id:
            raise Conflict("Нельзя заблокировать самого себя")
        user = await self.users.lock(user_id)
        if user is None:
            raise NotFound("Пользователь не найден")
        await self._change_block(user, active, duration)
        await self.session.commit()
        return user

    async def _change_block(self, user: User, active: bool, duration: str = "permanent") -> None:
        days = {"day": 1, "week": 7, "permanent": None}[duration]
        user.blocked_until = datetime.now(UTC) + timedelta(days=days) if not active and days else None
        user.is_active = active
        # Сначала profile-service: если он недоступен, бан не применится частично
        await self.cleaner.set_banned(str(user.id), banned=not active)
        if not active:
            await self._revoke_all_sessions(user)

    async def ensure_admin(self, email: str, password: str) -> None:
        user = await self.users.get_by_email(email)
        if user is None:
            user = User(
                email=email.lower(),
                password_hash=await hash_password(password),
                role=ROLE_ADMIN,
                consent_at=datetime.now(UTC),
            )
            await self.users.add(user)
            logger.info("admin %s created", email)
        elif user.role != ROLE_ADMIN:
            raise Conflict("ADMIN_EMAIL уже принадлежит обычному пользователю")
        await self.session.commit()

    # --- внутреннее ---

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

    async def _revoke_all_sessions(self, user: User) -> None:
        """Отзывает refresh-токены и вносит пользователя в чёрный список access-токенов."""
        for jti in await self.tokens.active_ids_for_user(user.id, datetime.now(UTC)):
            await self.redis.delete(refresh_key(jti.hex))
        await self.tokens.revoke_all_for_user(user.id)
        await self.redis.set(
            revoked_user_key(str(user.id)), int(time.time()), ex=self.settings.access_token_ttl_seconds + 60
        )
