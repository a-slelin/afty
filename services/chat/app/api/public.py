import uuid
from datetime import datetime

from fastapi import APIRouter, Query, status

from app.deps import ChatServiceDep, CurrentUserDep
from app.schemas.chat import ChatOut, MessageOut, SendMessage

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/chats", response_model=list[ChatOut])
async def list_chats(user: CurrentUserDep, service: ChatServiceDep) -> list[ChatOut]:
    """Чаты по всем мэтчам пользователя."""
    return await service.list_chats(uuid.UUID(user.id))


@router.post("/chats/by-match/{match_id}", response_model=ChatOut)
async def chat_by_match(match_id: uuid.UUID, user: CurrentUserDep, service: ChatServiceDep) -> ChatOut:
    """Открыть (создать при необходимости) чат по мэтчу."""
    return await service.chat_by_match(uuid.UUID(user.id), match_id)


@router.get("/chats/{chat_id}", response_model=ChatOut)
async def get_chat(chat_id: uuid.UUID, user: CurrentUserDep, service: ChatServiceDep) -> ChatOut:
    return await service.get_chat(uuid.UUID(user.id), chat_id)


@router.get("/chats/{chat_id}/messages", response_model=list[MessageOut])
async def history(
    chat_id: uuid.UUID,
    user: CurrentUserDep,
    service: ChatServiceDep,
    before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[MessageOut]:
    """История сообщений (старые сверху). Для подгрузки — before = sent_at самого старого."""
    return await service.history(uuid.UUID(user.id), chat_id, before, limit)


@router.post("/chats/{chat_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
async def send(chat_id: uuid.UUID, data: SendMessage, user: CurrentUserDep, service: ChatServiceDep) -> MessageOut:
    """Отправка через REST (альтернатива WebSocket)."""
    return await service.send(uuid.UUID(user.id), chat_id, data.text)
