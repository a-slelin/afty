from typing import Annotated

from affinity_common.db import Database
from affinity_common.http import InternalClient
from affinity_common.redis import make_redis
from affinity_common.security import AuthGuard, CurrentUser
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.profile import ProfileClient
from app.config import settings
from app.services.matching import MatchingService


db = Database(settings.database_url)
redis = make_redis(settings.redis_url)
guard = AuthGuard(settings, redis)
profile_http = InternalClient(
    settings.profile_service_url, settings.internal_token, settings.internal_timeout_seconds, "profile"
)


def get_profile_client() -> ProfileClient:
    return ProfileClient(profile_http)


SessionDep = Annotated[AsyncSession, Depends(db.session)]
CurrentUserDep = Annotated[CurrentUser, Depends(guard.current_user)]


def get_matching_service(
    session: SessionDep,
    profiles: Annotated[ProfileClient, Depends(get_profile_client)],
) -> MatchingService:
    return MatchingService(session, profiles, skip_hide_days=settings.skip_hide_days)


MatchingServiceDep = Annotated[MatchingService, Depends(get_matching_service)]


async def close_resources() -> None:
    await profile_http.close()
    await redis.aclose()
    await db.dispose()
