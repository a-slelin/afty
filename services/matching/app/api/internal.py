import uuid

from fastapi import APIRouter

from app.deps import InternalDep, MatchingServiceDep
from app.schemas.matching import InternalMatch

router = APIRouter(prefix="/internal", tags=["internal"], dependencies=[InternalDep], include_in_schema=False)


@router.get("/matches/{match_id}", response_model=InternalMatch)
async def get_match(match_id: uuid.UUID, service: MatchingServiceDep) -> InternalMatch:
    match = await service.get_match(match_id)
    return InternalMatch(id=match.id, user_a=match.user_a, user_b=match.user_b, created_at=match.created_at)


@router.get("/users/{user_id}/matches", response_model=list[InternalMatch])
async def user_matches(user_id: uuid.UUID, service: MatchingServiceDep) -> list[InternalMatch]:
    matches = await service.repo.matches_of(user_id)
    return [InternalMatch(id=m.id, user_a=m.user_a, user_b=m.user_b, created_at=m.created_at) for m in matches]
