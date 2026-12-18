import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Query, Response

from app.deps import AdminDep, ChatServiceDep, DebugDep
from app.schemas.chat import (
    ArchiveResult, Card, ChatOut, MessageOut, ReportOut, SendMessage, SupportThread, ReadRequest,
    ReadBoundary,
)

router = APIRouter(prefix="/chat/admin", tags=["admin"])


@router.get("/reports", response_model=list[ReportOut])
async def list_reports(
    _: AdminDep,
    service: ChatServiceDep,
    status: Literal["open", "resolved", "rejected", "blocked"] | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ReportOut]:
    return await service.list_reports(status, limit, offset)


@router.post("/reports/{report_id}/resolve", response_model=ReportOut)
async def resolve_report(report_id: uuid.UUID, _: AdminDep, service: ChatServiceDep) -> ReportOut:
    return await service.resolve_report(report_id)


@router.post("/reports/{report_id}/reject")
async def reject_report(report_id: uuid.UUID, _: AdminDep, service: ChatServiceDep) -> ReportOut:
    return await service.decide_report(report_id, "rejected")


@router.post("/reports/{report_id}/block")
async def block_report(report_id: uuid.UUID, duration: Literal["day", "week", "permanent"],
                       admin: AdminDep, service: ChatServiceDep) -> ReportOut:
    return await service.decide_report(report_id, "blocked", admin.id, duration)


@router.get("/users/{user_id}/profile")
async def profile(user_id: uuid.UUID, _: AdminDep, service: ChatServiceDep) -> Card | None:
    return await service.admin_profile(user_id)


@router.get("/users/{user_id}/chats")
async def chats(user_id: uuid.UUID, _: AdminDep, service: ChatServiceDep) -> list[ChatOut]:
    return await service.list_chats(user_id, include_cleared=True)


@router.get("/users/{user_id}/chats/{chat_id}/messages")
async def messages(user_id: uuid.UUID, chat_id: uuid.UUID, _: AdminDep, service: ChatServiceDep,
                   before: datetime | None = None, limit: int = Query(50, ge=1, le=200),
                   before_id: uuid.UUID | None = None) -> list[MessageOut]:
    return await service.history(user_id, chat_id, before, limit, include_cleared=True, before_id=before_id)


@router.get("/support")
async def support_inbox(_: AdminDep, service: ChatServiceDep, limit: int = Query(50, ge=1, le=200),
                        offset: int = Query(0, ge=0)) -> list[SupportThread]:
    return await service.support_inbox(limit, offset)


@router.get("/support/{user_id}/messages")
async def support_history(user_id: uuid.UUID, _: AdminDep, service: ChatServiceDep,
                          before: datetime | None = None, after: datetime | None = None,
                          limit: int = Query(50, ge=1, le=200), before_id: uuid.UUID | None = None,
                          after_id: uuid.UUID | None = None) -> list[MessageOut]:
    return await service.support_history(user_id, before, after, limit, before_id, after_id)


@router.get("/support/{user_id}/read", response_model=ReadBoundary | None)
async def support_read_boundary(user_id: uuid.UUID, _: AdminDep, service: ChatServiceDep) -> ReadBoundary | None:
    return await service.support_read_boundary(user_id, admin=True)


@router.post("/support/{user_id}/read", status_code=204)
async def mark_support_read(user_id: uuid.UUID, data: ReadRequest, _: AdminDep, service: ChatServiceDep) -> Response:
    await service.mark_support_admin_read(user_id, data.message_id)
    return Response(status_code=204)


@router.post("/support/{user_id}/messages", status_code=201)
async def reply(user_id: uuid.UUID, data: SendMessage, admin: AdminDep, service: ChatServiceDep) -> MessageOut:
    await service.require_support_owner(user_id)
    return await service.support_send(user_id, uuid.UUID(admin.id), data.text)


debug_router = APIRouter(prefix="/chat/debug", tags=["debug"])


@debug_router.post("/archive-now", response_model=ArchiveResult)
async def archive_now(_: DebugDep, service: ChatServiceDep) -> ArchiveResult:
    """Запустить автоархивацию немедленно (scope 'debug')."""
    return ArchiveResult(archived=await service.archive_inactive())
