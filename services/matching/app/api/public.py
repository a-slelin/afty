import uuid

from fastapi import APIRouter, Query

from app.deps import CurrentUserDep, MatchingServiceDep
from app.schemas.matching import FeedCard, LikeRequest, LikeResult, Limits, SuperLikeOut

router = APIRouter(prefix="/matching", tags=["matching"])


@router.get("/feed", response_model=list[FeedCard])
async def feed(
    user: CurrentUserDep, service: MatchingServiceDep, limit: int = Query(default=10, ge=1, le=50)
) -> list[FeedCard]:
    """Лента анкет с учётом предпочтений: без лайкнутых, заблокированных и пропущенных за последние 7 дней."""
    return await service.feed(uuid.UUID(user.id), limit)


@router.post("/likes", response_model=LikeResult)
async def like(data: LikeRequest, user: CurrentUserDep, service: MatchingServiceDep) -> LikeResult:
    """«Нравится» или супер-лайк (is_super=true, message — по желанию). При взаимности создаётся мэтч."""
    return await service.like(uuid.UUID(user.id), data)

@router.get("/super-likes/incoming", response_model=list[SuperLikeOut])
async def incoming_super_likes(user: CurrentUserDep, service: MatchingServiceDep) -> list[SuperLikeOut]:
    """Супер-лайки с сообщением, видимые ещё до мэтча."""
    return await service.incoming_super_likes(uuid.UUID(user.id))

@router.get("/limits", response_model=Limits)
async def limits(user: CurrentUserDep, service: MatchingServiceDep) -> Limits:
    return await service.get_limits(uuid.UUID(user.id))
