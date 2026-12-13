import uuid

from fastapi import APIRouter, Query

from app.deps import AdminDep, AuthServiceDep, DebugDep
from app.schemas.auth import BlockRequest, UserAdminView

router = APIRouter(prefix="/auth/admin", tags=["admin"])


@router.get("/users", response_model=list[UserAdminView])
async def list_users(
    _: AdminDep,
    service: AuthServiceDep,
    email: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[UserAdminView]:
    users = await service.users.search(email, limit, offset)
    return [UserAdminView.model_validate(u) for u in users]


@router.post("/users/{user_id}/block", response_model=UserAdminView)
async def block_user(
    user_id: uuid.UUID, admin: AdminDep, service: AuthServiceDep, data: BlockRequest | None = None
) -> UserAdminView:
    user = await service.set_active(admin.id, user_id, active=False, duration=data.duration if data else "permanent")
    return UserAdminView.model_validate(user)


@router.post("/users/{user_id}/unblock", response_model=UserAdminView)
async def unblock_user(user_id: uuid.UUID, admin: AdminDep, service: AuthServiceDep) -> UserAdminView:
    user = await service.set_active(admin.id, user_id, active=True)
    return UserAdminView.model_validate(user)


debug_router = APIRouter(prefix="/auth/debug", tags=["debug"])


@debug_router.get("/whoami")
async def whoami(user: DebugDep) -> dict:
    """Содержимое access-токена текущего пользователя (scope 'debug')."""
    return {"user_id": user.id, "role": user.role, "scopes": sorted(user.scopes)}
