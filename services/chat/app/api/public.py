import uuid
from datetime import datetime

from fastapi import APIRouter, Query, Response, status

from app.deps import ChatServiceDep, CurrentUserDep
from app.schemas.chat import (
    ChatOut, MessageOut, PresenceOut, ReportOut, ReportRequest, SendMessage, TypingOut,
    ReadRequest, ReadBoundary,
)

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


@router.delete("/chats/{chat_id}", status_code=204)
async def clear_chat(chat_id: uuid.UUID, user: CurrentUserDep, service: ChatServiceDep) -> Response:
    await service.clear_chat(uuid.UUID(user.id), chat_id)
    return Response(status_code=204)


@router.get("/chats/{chat_id}/messages", response_model=list[MessageOut])
async def history(
    chat_id: uuid.UUID,
    user: CurrentUserDep,
    service: ChatServiceDep,
    before: datetime | None = None,
    after: datetime | None = None,
    before_id: uuid.UUID | None = None,
    after_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[MessageOut]:
    """История сообщений (старые сверху). Для подгрузки — before = sent_at самого старого."""
    return await service.history(uuid.UUID(user.id), chat_id, before, limit, after=after,
                                 before_id=before_id, after_id=after_id)


@router.post("/chats/{chat_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
async def send(chat_id: uuid.UUID, data: SendMessage, user: CurrentUserDep, service: ChatServiceDep) -> MessageOut:
    """Отправка через REST (альтернатива WebSocket). Собеседник получит событие по WebSocket."""
    return await service.send(uuid.UUID(user.id), chat_id, data.text)


@router.post("/chats/{chat_id}/typing", status_code=status.HTTP_204_NO_CONTENT)
async def typing(chat_id: uuid.UUID, user: CurrentUserDep, service: ChatServiceDep) -> Response:
    await service.set_typing(uuid.UUID(user.id), chat_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/chats/{chat_id}/typing", response_model=TypingOut)
async def is_typing(chat_id: uuid.UUID, user: CurrentUserDep, service: ChatServiceDep) -> TypingOut:
    """Печатает ли собеседник прямо сейчас."""
    return TypingOut(typing=await service.is_partner_typing(uuid.UUID(user.id), chat_id))


@router.get("/presence/{user_id}", response_model=PresenceOut)
async def get_presence(user_id: uuid.UUID, user: CurrentUserDep, service: ChatServiceDep) -> PresenceOut:
    """Онлайн и последняя активность доступного собеседника."""
    return await service.presence(uuid.UUID(user.id), user_id)


@router.post("/reports", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
async def report(data: ReportRequest, user: CurrentUserDep, service: ChatServiceDep) -> ReportOut:
    return await service.report(uuid.UUID(user.id), data.target_id, data.reason)


@router.get("/support/messages")
async def support_messages(user: CurrentUserDep, service: ChatServiceDep, before: datetime | None = None,
                           after: datetime | None = None, limit: int = Query(50, ge=1, le=200),
                           before_id: uuid.UUID | None = None, after_id: uuid.UUID | None = None) -> list[MessageOut]:
    return await service.support_history(uuid.UUID(user.id), before, after, limit, before_id, after_id)


@router.post("/support/messages", status_code=201)
async def send_support(data: SendMessage, user: CurrentUserDep, service: ChatServiceDep) -> MessageOut:
    owner = uuid.UUID(user.id)
    return await service.support_send(owner, owner, data.text)


@router.post("/chats/{chat_id}/read", status_code=204)
async def mark_read(chat_id: uuid.UUID, data: ReadRequest, user: CurrentUserDep, service: ChatServiceDep) -> Response:
    await service.mark_read(uuid.UUID(user.id), data.message_id, chat_id)
    return Response(status_code=204)


@router.get("/support/read", response_model=ReadBoundary | None)
async def support_read_boundary(user: CurrentUserDep, service: ChatServiceDep) -> ReadBoundary | None:
    return await service.support_read_boundary(uuid.UUID(user.id))


@router.post("/support/read", status_code=204)
async def mark_support_read(data: ReadRequest, user: CurrentUserDep, service: ChatServiceDep) -> Response:
    await service.mark_read(uuid.UUID(user.id), data.message_id)
    return Response(status_code=204)


@router.get("/support/unread")
async def support_unread(user: CurrentUserDep, service: ChatServiceDep) -> dict[str, int]:
    return {"unread_count": await service.support_unread(uuid.UUID(user.id))}


@router.get("/unread")
async def total_unread(user: CurrentUserDep, service: ChatServiceDep) -> dict[str, int]:
    return {"unread_count": await service.total_unread(uuid.UUID(user.id))}
