import uuid

from affinity_common.errors import Forbidden
from affinity_common.security import ROLE_ADMIN
from fastapi import APIRouter, Response

from app.deps import AuthServiceDep, InternalDep
from app.schemas.auth import BlockRequest, InternalUser

router = APIRouter(prefix="/internal", tags=["internal"], dependencies=[InternalDep], include_in_schema=False)


@router.get("/users/{user_id}", response_model=InternalUser)
async def get_user(user_id: uuid.UUID, service: AuthServiceDep) -> InternalUser:
    user = await service.get_user(str(user_id))
    return InternalUser(id=user.id, role=user.role, is_active=user.is_active)


@router.post("/users/{user_id}/block", status_code=204)
async def block_user(user_id: uuid.UUID, admin_id: uuid.UUID, data: BlockRequest, service: AuthServiceDep) -> Response:
    """Решение по жалобе из chat-service использует те же правила, что и блокировка из списка пользователей."""
    admin = await service.get_user(str(admin_id))
    if not admin.is_active or admin.role != ROLE_ADMIN:
        raise Forbidden("Требуются права администратора")
    await service.set_active(str(admin_id), user_id, active=False, duration=data.duration)
    return Response(status_code=204)
