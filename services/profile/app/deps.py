"""Синглтоны сервиса и FastAPI-зависимости. В тестах подменяются через app.dependency_overrides."""

from typing import Annotated

from affinity_common.db import Database
from affinity_common.http import InternalClient
from affinity_common.redis import make_redis
from affinity_common.security import AuthGuard, CurrentUser
from fastapi import Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.matching import MatchingClient
from app.config import settings
from app.services.profiles import ProfileService
from app.services.storage import PhotoStorage

db = Database(settings.database_url)
redis = make_redis(settings.redis_url)
guard = AuthGuard(settings, redis)
storage = PhotoStorage(
    settings.media_root, settings.media_url_prefix, settings.min_photo_width, settings.min_photo_height
)


matching_http = InternalClient(
    settings.matching_service_url, settings.internal_token, settings.internal_timeout_seconds, "matching"
)


def get_matching_client() -> MatchingClient:
    return MatchingClient(matching_http)


def get_redis() -> Redis:
    return redis


def get_storage() -> PhotoStorage:
    return storage


SessionDep = Annotated[AsyncSession, Depends(db.session)]
CurrentUserDep = Annotated[CurrentUser, Depends(guard.current_user)]
InternalDep = Depends(guard.internal)


def get_profile_service(
    session: SessionDep,
    redis: Annotated[Redis, Depends(get_redis)],
    storage: Annotated[PhotoStorage, Depends(get_storage)],
    matching: Annotated[MatchingClient, Depends(get_matching_client)],
) -> ProfileService:
    return ProfileService(session, redis, settings, storage, matching)


ProfileServiceDep = Annotated[ProfileService, Depends(get_profile_service)]


async def close_resources() -> None:
    await matching_http.close()
    await redis.aclose()
    await db.dispose()
