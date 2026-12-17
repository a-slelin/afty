import uuid

from fastapi import APIRouter, Response, status

from app.deps import InternalDep, MatchingServiceDep
from app.schemas.matching import InternalMatch

router = APIRouter(prefix="/internal", tags=["internal"], dependencies=[InternalDep], include_in_schema=False)


@router.get("/matches/{match_id}", response_model=InternalMatch)
async def get_match(match_id: uuid.UUID, service: MatchingServiceDep) -> InternalMatch:
    match = await service.get_match(match_id)
    return InternalMatch(id=match.id, user_a=match.user_a, user_b=match.user_b, created_at=match.created_at,
        blocked=await service.repo.is_blocked_between(match.user_a, match.user_b))


@router.get("/users/{user_id}/matches", response_model=list[InternalMatch])
async def user_matches(user_id: uuid.UUID, service: MatchingServiceDep) -> list[InternalMatch]:
    matches = await service.repo.matches_of(user_id)
    blocked = await service.repo.blocked_either_way(user_id)
    return [InternalMatch(id=m.id, user_a=m.user_a, user_b=m.user_b, created_at=m.created_at,
        blocked=(m.user_b if m.user_a == user_id else m.user_a) in blocked) for m in matches]


@router.get("/blocks/between")
async def blocked_between(a: uuid.UUID, b: uuid.UUID, service: MatchingServiceDep) -> dict[str, bool]:
    """Заблокировал ли один из пользователей другого (в любую сторону). Нужен profile-service."""
    return {"blocked": await service.repo.is_blocked_between(a, b)}


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: uuid.UUID, service: MatchingServiceDep) -> Response:
    await service.delete_user(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
