import uuid

from affinity_common.interests import INTERESTS
from fastapi import APIRouter, File, Response, UploadFile, status

from app.config import settings
from app.deps import CurrentUserDep, ProfileServiceDep
from app.schemas.profile import (
    Card,
    LookingForUpdate,
    PhotoOut,
    Preferences,
    ProfileOut,
    ProfileUpdate,
    Question,
    TestAnswers,
    Visibility,
)
from app.services.questionnaire import QUESTIONS, SCALE

router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.get("/interests")
async def interest_catalog(_: CurrentUserDep) -> list[str]:
    return sorted(INTERESTS)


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


@router.get("/me/preferences", response_model=Preferences)
async def get_preferences(user: CurrentUserDep, service: ProfileServiceDep) -> Preferences:
    return await service.get_preferences(uuid.UUID(user.id))


@router.put("/me/preferences", response_model=Preferences)
async def put_preferences(data: Preferences, user: CurrentUserDep, service: ProfileServiceDep) -> Preferences:
    return await service.set_preferences(uuid.UUID(user.id), data)


@router.put("/me/visibility", response_model=ProfileOut)
async def put_visibility(data: Visibility, user: CurrentUserDep, service: ProfileServiceDep) -> ProfileOut:
    """Скрытие анкеты из выдачи."""
    return await service.set_hidden(uuid.UUID(user.id), data.is_hidden)


@router.put("/me/looking-for", response_model=ProfileOut)
async def put_looking_for(data: LookingForUpdate, user: CurrentUserDep, service: ProfileServiceDep) -> ProfileOut:
    """«Что ищу»: отношения, дружба, прогулки и т. п. (можно несколько)."""
    return await service.set_looking_for(uuid.UUID(user.id), data.looking_for)


@router.get("/test/questions", response_model=list[Question])
async def get_questions(_: CurrentUserDep) -> list[Question]:
    return [Question(**q, options=SCALE) for q in QUESTIONS]


@router.get("/me/test", response_model=TestAnswers)
async def get_test(user: CurrentUserDep, service: ProfileServiceDep) -> TestAnswers:
    return await service.get_answers(uuid.UUID(user.id))


@router.put("/me/test", response_model=TestAnswers)
async def put_test(data: TestAnswers, user: CurrentUserDep, service: ProfileServiceDep) -> TestAnswers:
    return await service.save_answers(uuid.UUID(user.id), data)


@router.get("/{user_id}", response_model=Card)
async def get_profile(user_id: uuid.UUID, user: CurrentUserDep, service: ProfileServiceDep) -> Card:
    """Публичная анкета с % совместимости с текущим пользователем."""
    return await service.card(user_id, uuid.UUID(user.id))
