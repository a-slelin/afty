import uuid
from typing import Literal

from fastapi import APIRouter, Query

from app.deps import AdminDep, ChatServiceDep, DebugDep
from app.schemas.chat import ArchiveResult, ReportOut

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


debug_router = APIRouter(prefix="/chat/debug", tags=["debug"])


@debug_router.post("/archive-now", response_model=ArchiveResult)
async def archive_now(_: DebugDep, service: ChatServiceDep) -> ArchiveResult:
    """Запустить автоархивацию немедленно (scope 'debug')."""
    return ArchiveResult(archived=await service.archive_inactive())
