import uuid

from fastapi import APIRouter, Query, Response, status

from app.deps import CurrentUserDep, MatchingServiceDep
from app.schemas.matching import BlockOut, BlockRequest, FeedCard, LikeRequest, LikeResult, Limits, MatchOut, SkipRequest, SuperLikeOut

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


@router.post("/skips", status_code=status.HTTP_204_NO_CONTENT)
async def skip(data: SkipRequest, user: CurrentUserDep, service: MatchingServiceDep) -> Response:
    """«Пропустить»: анкета скрывается из ленты на SKIP_HIDE_DAYS дней."""
    await service.skip(uuid.UUID(user.id), data.to_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.post("/blocks", status_code=status.HTTP_204_NO_CONTENT)
async def block(data: BlockRequest, user: CurrentUserDep, service: MatchingServiceDep) -> Response:
    await service.block(uuid.UUID(user.id), data.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/blocks", response_model=list[BlockOut])
async def blocks(user: CurrentUserDep, service: MatchingServiceDep) -> list[BlockOut]:
    return await service.blocks(uuid.UUID(user.id))

@router.delete("/blocks/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unblock(user_id: uuid.UUID, user: CurrentUserDep, service: MatchingServiceDep) -> Response:
    await service.unblock(uuid.UUID(user.id), user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/matches", response_model=list[MatchOut])
async def matches(user: CurrentUserDep, service: MatchingServiceDep) -> list[MatchOut]:
    return await service.matches(uuid.UUID(user.id))
