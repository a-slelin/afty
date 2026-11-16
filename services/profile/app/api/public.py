import uuid

from fastapi import APIRouter, File, Response, UploadFile, status

from app.config import settings

from app.deps import CurrentUserDep, ProfileServiceDep
from app.schemas.profile import PhotoOut, ProfileOut, ProfileUpdate


router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.get("/me", response_model=ProfileOut)
async def get_me(user: CurrentUserDep, service: ProfileServiceDep) -> ProfileOut:
    return await service.get_me(uuid.UUID(user.id))



@router.put("/me", response_model=ProfileOut)
async def put_me(data: ProfileUpdate, user: CurrentUserDep, service: ProfileServiceDep) -> ProfileOut:
    return await service.upsert_me(uuid.UUID(user.id), data)


@router.post("/me/photos", response_model=PhotoOut, status_code=status.HTTP_201_CREATED)
async def upload_photo(user: CurrentUserDep, service: ProfileServiceDep, file: UploadFile = File(...)) -> PhotoOut:
    # Читаем на байт больше лимита, чтобы отличить «ровно лимит» от «больше»
    content = await file.read(settings.max_photo_size_bytes + 1)
    return await service.add_photo(uuid.UUID(user.id), content)


@router.delete("/me/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_photo(photo_id: uuid.UUID, user: CurrentUserDep, service: ProfileServiceDep) -> Response:
    await service.delete_photo(uuid.UUID(user.id), photo_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
