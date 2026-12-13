import uuid
from datetime import datetime

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chat, Message, Report
from app.models.chat import CHAT_ACTIVE, CHAT_ARCHIVED, REPORT_OPEN


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, chat_id: uuid.UUID) -> Chat | None:
        return await self.session.get(Chat, chat_id)

    async def get_or_create_for_matches(self, match_ids: list[uuid.UUID]) -> list[Chat]:
        if not match_ids:
            return []
        await self.session.execute(
            insert(Chat)
            .values([{"id": uuid.uuid4(), "match_id": m} for m in match_ids])
            .on_conflict_do_nothing(index_elements=["match_id"])
        )
        return list(await self.session.scalars(select(Chat).where(Chat.match_id.in_(match_ids))))

    async def add_message(self, message: Message) -> None:
        self.session.add(message)
        await self.session.flush()
        await self.session.refresh(message)

    async def messages(self, chat_id: uuid.UUID, before: datetime | None, limit: int) -> list[Message]:
        query = select(Message).where(Message.chat_id == chat_id)
        if before is not None:
            query = query.where(Message.sent_at < before)
        rows = list(await self.session.scalars(query.order_by(Message.sent_at.desc()).limit(limit)))
        rows.reverse()  # старые сверху
        return rows

    async def last_messages(self, chat_ids: list[uuid.UUID]) -> dict[uuid.UUID, Message]:
        if not chat_ids:
            return {}
        query = (
            select(Message)
            .where(Message.chat_id.in_(chat_ids))
            .distinct(Message.chat_id)
            .order_by(Message.chat_id, Message.sent_at.desc())
        )
        return {m.chat_id: m for m in await self.session.scalars(query)}

    async def archive_inactive(self, threshold: datetime) -> int:
        result = await self.session.execute(
            update(Chat)
            .where(
                Chat.status == CHAT_ACTIVE,
                func.coalesce(Chat.last_message_at, Chat.created_at) < threshold,
            )
            .values(status=CHAT_ARCHIVED)
        )
        return result.rowcount or 0

    async def delete_by_matches(self, match_ids: list[uuid.UUID]) -> None:
        if match_ids:
            await self.session.execute(delete(Chat).where(Chat.match_id.in_(match_ids)))

    async def delete_messages_by_sender(self, sender_id: uuid.UUID) -> None:
        await self.session.execute(delete(Message).where(Message.sender_id == sender_id))


class ReportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, report: Report) -> Report:
        self.session.add(report)
        await self.session.flush()
        await self.session.refresh(report)
        return report

    async def lock(self, report_id: uuid.UUID) -> Report | None:
        return await self.session.get(Report, report_id, with_for_update=True, populate_existing=True)

    async def list(self, status: str | None, limit: int, offset: int) -> list[Report]:
        query = select(Report).order_by(Report.created_at.desc()).limit(limit).offset(offset)
        if status:
            query = query.where(Report.status == status)
        return list(await self.session.scalars(query))

    async def has_open(self, reporter_id: uuid.UUID, target_id: uuid.UUID) -> bool:
        found = await self.session.scalar(
            select(Report.id).where(
                Report.reporter_id == reporter_id, Report.target_id == target_id, Report.status == REPORT_OPEN
            )
        )
        return found is not None

    async def delete_for_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(
            delete(Report).where(or_(Report.reporter_id == user_id, Report.target_id == user_id))
        )
