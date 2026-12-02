"""Синглтоны сервиса и FastAPI-зависимости. В тестах подменяются через app.dependency_overrides."""

from typing import Annotated

from affinity_common.db import Database
from affinity_common.http import InternalClient
from affinity_common.redis import make_redis
from affinity_common.security import SCOPE_ADMIN, SCOPE_DEBUG, AuthGuard, CurrentUser
from fastapi import Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.services import UserDataSync
from app.config import settings
from app.services.auth import AuthService

db = Database(settings.database_url)
redis = make_redis(settings.redis_url)
guard = AuthGuard(settings, redis)


def _client(url: str, name: str) -> InternalClient:
    return InternalClient(url, settings.internal_token, settings.internal_timeout_seconds, name)


chat_client = _client(settings.chat_service_url, "chat")
matching_client = _client(settings.matching_service_url, "matching")
profile_client = _client(settings.profile_service_url, "profile")


def get_redis() -> Redis:
    return redis


def get_cleaner() -> UserDataSync:
    return UserDataSync(chat_client, matching_client, profile_client)


SessionDep = Annotated[AsyncSession, Depends(db.session)]
CurrentUserDep = Annotated[CurrentUser, Depends(guard.current_user)]
AdminDep = Annotated[CurrentUser, Depends(guard.require_scope(SCOPE_ADMIN))]
DebugDep = Annotated[CurrentUser, Depends(guard.require_scope(SCOPE_DEBUG))]
InternalDep = Depends(guard.internal)


def get_auth_service(
    session: SessionDep,
    redis: Annotated[Redis, Depends(get_redis)],
    cleaner: Annotated[UserDataSync, Depends(get_cleaner)],
) -> AuthService:
    return AuthService(session, redis, settings, guard.codec, cleaner)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def close_resources() -> None:
    for client in (chat_client, matching_client, profile_client):
        await client.close()
    await redis.aclose()
    await db.dispose()
