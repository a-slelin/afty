from typing import Annotated

from affinity_common.db import Database
from affinity_common.http import InternalClient
from affinity_common.redis import make_redis
from affinity_common.security import AuthGuard, CurrentUser
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.chat import ChatClient
from app.clients.profile import ProfileClient
from app.config import settings
from app.services.limits import LIKE, SUPER, DailyLimits
from app.services.matching import MatchingService


db = Database(settings.database_url)
redis = make_redis(settings.redis_url)
guard = AuthGuard(settings, redis)
profile_http = InternalClient(
    settings.profile_service_url, settings.internal_token, settings.internal_timeout_seconds, "profile"
)

chat_http = InternalClient(
    settings.chat_service_url, settings.internal_token, settings.internal_timeout_seconds, "chat"
)


def get_profile_client() -> ProfileClient:
    return ProfileClient(profile_http)


def get_limits() -> DailyLimits:
    return DailyLimits(
        redis, settings.app_timezone, {LIKE: settings.daily_like_limit, SUPER: settings.daily_super_like_limit}
    )


SessionDep = Annotated[AsyncSession, Depends(db.session)]
CurrentUserDep = Annotated[CurrentUser, Depends(guard.current_user)]
InternalDep = Depends(guard.internal)


def get_matching_service(
    session: SessionDep,
    profiles: Annotated[ProfileClient, Depends(get_profile_client)],
    limits: Annotated[DailyLimits, Depends(get_limits)],
) -> MatchingService:
    return MatchingService(
        session, profiles, limits, ChatClient(chat_http),
        skip_hide_days=settings.skip_hide_days,
        default_super_message=settings.super_like_default_message,
    )


MatchingServiceDep = Annotated[MatchingService, Depends(get_matching_service)]


async def close_resources() -> None:
    await profile_http.close()
    await chat_http.close()
    await redis.aclose()
    await db.dispose()
