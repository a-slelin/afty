import uuid

from fastapi import APIRouter, Response, status

from app.deps import DebugDep, MatchingServiceDep

router = APIRouter(prefix="/matching/debug", tags=["debug"])


@router.delete("/limits/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def reset_limits(user_id: uuid.UUID, _: DebugDep, service: MatchingServiceDep) -> Response:
    """Сбросить дневные лимиты пользователя (scope 'debug')."""
    await service.limits.reset(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
