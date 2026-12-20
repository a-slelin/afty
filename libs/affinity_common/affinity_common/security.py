"""JWT: выпуск и проверка токенов, роли/scope, FastAPI-зависимости для авторизации."""

import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis

from affinity_common import presence
from affinity_common.config import CommonSettings
from affinity_common.errors import Forbidden, Unauthorized

ROLE_USER = "user"
ROLE_ADMIN = "admin"
SCOPE_ADMIN = "admin"
SCOPE_DEBUG = "debug"

ACCESS = "access"
REFRESH = "refresh"


@dataclass(frozen=True)
class CurrentUser:
    id: str
    role: str
    scopes: frozenset[str]
    issued_at: int = 0

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN


def revoked_user_key(user_id: str) -> str:
    """Чёрный список: все access-токены пользователя, выпущенные до этой метки, недействительны."""
    return f"auth:revoked_user:{user_id}"


class TokenCodec:
    def __init__(self, secret: str, algorithm: str) -> None:
        self._secret = secret
        self._algorithm = algorithm

    def encode(self, user_id: str, token_type: str, ttl_seconds: int, **claims: Any) -> tuple[str, str]:
        """Возвращает (token, jti)."""
        now = int(time.time())
        jti = uuid.uuid4().hex
        payload = {
            "sub": user_id,
            "type": token_type,
            "iat": now,
            "exp": now + ttl_seconds,
            "jti": jti,
            # nonce гарантирует уникальность токенов, выпущенных в одну секунду
            "nonce": secrets.token_hex(4),
            **claims,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm), jti

    def decode(self, token: str, expected_type: str) -> dict[str, Any]:
        try:
            payload = jwt.decode(
                token, self._secret, algorithms=[self._algorithm],
                options={"require": ["sub", "type", "iat", "exp", "jti"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise Unauthorized("Срок действия токена истёк") from exc
        except jwt.PyJWTError as exc:
            raise Unauthorized("Недействительный токен") from exc
        if payload.get("type") != expected_type:
            raise Unauthorized("Неверный тип токена")
        return payload


_bearer = HTTPBearer(auto_error=False)

_SCOPE_DENIED = {
    SCOPE_ADMIN: "Недостаточно прав: раздел доступен только администратору",
    SCOPE_DEBUG: "Недостаточно прав: служебные эндпоинты отключены или недоступны вашей роли",
}


class AuthGuard:
    """Набор FastAPI-зависимостей для проверки access-токена в любом сервисе."""

    def __init__(self, settings: CommonSettings, redis: Redis) -> None:
        self._settings = settings
        self._redis = redis
        self.codec = TokenCodec(settings.jwt_secret, settings.jwt_algorithm)

    async def is_revoked(self, user_id: str, issued_at: int) -> bool:
        """Отозваны ли токены пользователя, выпущенные в issued_at (бан, удаление аккаунта)."""
        revoked_at = await self._redis.get(revoked_user_key(user_id))
        return revoked_at is not None and issued_at <= int(revoked_at)

    async def authenticate(self, token: str) -> CurrentUser:
        payload = self.codec.decode(token, ACCESS)
        user_id = str(payload["sub"])
        if await self.is_revoked(user_id, int(payload["iat"])):
            raise Unauthorized("Токен отозван")
        await presence.touch(self._redis, user_id, self._settings.presence_ttl_seconds)
        return CurrentUser(
            id=user_id,
            role=str(payload.get("role", ROLE_USER)),
            scopes=frozenset(payload.get("scopes", [])),
            issued_at=int(payload["iat"]),
        )

    async def current_user(
        self, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)
    ) -> CurrentUser:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise Unauthorized()
        return await self.authenticate(credentials.credentials)

    def require_scope(self, scope: str):
        async def dependency(user: CurrentUser = Depends(self.current_user)) -> CurrentUser:
            if scope not in user.scopes:
                raise Forbidden(_SCOPE_DENIED.get(scope, f"Недостаточно прав: нужен доступ «{scope}»"))
            return user

        return dependency

    async def internal(self, x_internal_token: str | None = Header(default=None)) -> None:
        """Проверка межсервисного вызова (/internal/*)."""
        if not x_internal_token or not secrets.compare_digest(x_internal_token, self._settings.internal_token):
            raise Forbidden("Только для межсервисных вызовов")
