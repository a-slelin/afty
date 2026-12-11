import uuid

from fastapi import APIRouter

from app.deps import AuthServiceDep, InternalDep
from app.schemas.auth import InternalUser

router = APIRouter(prefix="/internal", tags=["internal"], dependencies=[InternalDep], include_in_schema=False)


@router.get("/users/{user_id}", response_model=InternalUser)
async def get_user(user_id: uuid.UUID, service: AuthServiceDep) -> InternalUser:
    user = await service.get_user(str(user_id))
    return InternalUser(id=user.id, role=user.role, is_active=user.is_active)
