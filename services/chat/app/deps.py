"""Синглтоны сервиса и FastAPI-зависимости. В тестах подменяются через app.dependency_overrides."""

from typing import Annotated

from affinity_common.db import Database
from affinity_common.http import InternalClient
from affinity_common.redis import make_redis
from affinity_common.security import SCOPE_ADMIN, SCOPE_DEBUG, AuthGuard, CurrentUser
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.services import AuthClient, MatchingClient, ProfileClient
from app.config import settings
from app.services.chat import ChatService

db = Database(settings.database_url)
redis = make_redis(settings.redis_url)
guard = AuthGuard(settings, redis)


def _client(url: str, name: str) -> InternalClient:
    return InternalClient(url, settings.internal_token, settings.internal_timeout_seconds, name)


matching_http = _client(settings.matching_service_url, "matching")
profile_http = _client(settings.profile_service_url, "profile")
auth_http = _client(settings.auth_service_url, "auth")

SessionDep = Annotated[AsyncSession, Depends(db.session)]
CurrentUserDep = Annotated[CurrentUser, Depends(guard.current_user)]
AdminDep = Annotated[CurrentUser, Depends(guard.require_scope(SCOPE_ADMIN))]
DebugDep = Annotated[CurrentUser, Depends(guard.require_scope(SCOPE_DEBUG))]
InternalDep = Depends(guard.internal)


def make_chat_service(session: AsyncSession) -> ChatService:
    return ChatService(
        session,
        redis,
        settings,
        MatchingClient(matching_http),
        ProfileClient(profile_http),
        AuthClient(auth_http),
    )


def get_chat_service(session: SessionDep) -> ChatService:
    return make_chat_service(session)


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]


async def close_resources() -> None:
    for client in (matching_http, profile_http, auth_http):
        await client.close()
    await redis.aclose()
    await db.dispose()
