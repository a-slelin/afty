import uuid

from fastapi import APIRouter

from app.deps import CurrentUserDep, ProfileServiceDep
from app.schemas.profile import ProfileOut, ProfileUpdate


router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.get("/me", response_model=ProfileOut)
async def get_me(user: CurrentUserDep, service: ProfileServiceDep) -> ProfileOut:
    return await service.get_me(uuid.UUID(user.id))



@router.put("/me", response_model=ProfileOut)
async def put_me(data: ProfileUpdate, user: CurrentUserDep, service: ProfileServiceDep) -> ProfileOut:
    return await service.upsert_me(uuid.UUID(user.id), data)
