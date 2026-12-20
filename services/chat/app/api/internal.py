import uuid

from fastapi import APIRouter, Response, status

from app.deps import ChatServiceDep, InternalDep

router = APIRouter(prefix="/internal", tags=["internal"], dependencies=[InternalDep], include_in_schema=False)


@router.delete("/chats/by-match/{match_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(match_id: uuid.UUID, service: ChatServiceDep) -> Response:
    """Служебное удаление переписки; личная блокировка этот маршрут не вызывает."""
    await service.delete_chat_by_match(match_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: uuid.UUID, service: ChatServiceDep) -> Response:
    await service.delete_user(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
