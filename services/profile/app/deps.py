from typing import Annotated

from affinity_common.db import Database
from affinity_common.redis import make_redis
from affinity_common.security import AuthGuard, CurrentUser
from fastapi import Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.profiles import ProfileService


db = Database(settings.database_url)
redis = make_redis(settings.redis_url)
guard = AuthGuard(settings, redis)


def get_redis() -> Redis:
    return redis


SessionDep = Annotated[AsyncSession, Depends(db.session)]
CurrentUserDep = Annotated[CurrentUser, Depends(guard.current_user)]


def get_profile_service(session: SessionDep, redis: Annotated[Redis, Depends(get_redis)]) -> ProfileService:
    return ProfileService(session, redis)


ProfileServiceDep = Annotated[ProfileService, Depends(get_profile_service)]


async def close_resources() -> None:
    await redis.aclose()
    await db.dispose()
