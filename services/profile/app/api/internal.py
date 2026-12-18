import uuid

from affinity_common.errors import NotFound
from fastapi import APIRouter, Response, status

from app.deps import InternalDep, ProfileServiceDep
from app.schemas.profile import BanUpdate, Card, CardsRequest, CompatibilityOut, FeedRequest

router = APIRouter(prefix="/internal", tags=["internal"], dependencies=[InternalDep], include_in_schema=False)


@router.get("/profiles/{user_id}", response_model=Card)
async def get_card(user_id: uuid.UUID, service: ProfileServiceDep) -> Card:
    cards = await service.cards([user_id])
    if not cards:
        raise NotFound("Анкета не найдена")
    return cards[0]


@router.post("/profiles/cards", response_model=list[Card])
async def get_cards(data: CardsRequest, service: ProfileServiceDep) -> list[Card]:
    return await service.cards(data.user_ids, data.viewer_id)


@router.post("/feed", response_model=list[Card])
async def feed(data: FeedRequest, service: ProfileServiceDep) -> list[Card]:
    return await service.feed(data.user_id, data.exclude, data.limit)


@router.get("/compatibility", response_model=CompatibilityOut)
async def compatibility(a: uuid.UUID, b: uuid.UUID, service: ProfileServiceDep) -> CompatibilityOut:
    result = await service.compatibility_with(a, [b])
    return CompatibilityOut(compatibility=result.get(b))


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: uuid.UUID, service: ProfileServiceDep) -> Response:
    await service.delete_user(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/users/{user_id}/ban", status_code=status.HTTP_204_NO_CONTENT)
async def set_banned(user_id: uuid.UUID, data: BanUpdate, service: ProfileServiceDep) -> Response:
    """Вызывается auth-service при блокировке/разблокировке администратором."""
    await service.set_banned(user_id, data.banned)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
