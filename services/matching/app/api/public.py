import uuid

from fastapi import APIRouter, Query

from app.deps import CurrentUserDep, MatchingServiceDep
from app.schemas.matching import FeedCard

router = APIRouter(prefix="/matching", tags=["matching"])


@router.get("/feed", response_model=list[FeedCard])
async def feed(
    user: CurrentUserDep, service: MatchingServiceDep, limit: int = Query(default=10, ge=1, le=50)
) -> list[FeedCard]:
    """Лента анкет с учётом предпочтений: без лайкнутых, заблокированных и пропущенных за последние 7 дней."""
    return await service.feed(uuid.UUID(user.id), limit)
