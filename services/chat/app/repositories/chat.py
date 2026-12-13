import uuid
from datetime import datetime

from affinity_common.errors import NotFound
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chat, Message, Report
from app.models.chat import CHAT_ACTIVE, CHAT_ARCHIVED, REPORT_OPEN, ClearedChat


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, chat_id: uuid.UUID) -> Chat | None:
        return await self.session.get(Chat, chat_id)

    async def support_chat(self, owner: uuid.UUID) -> Chat:
        await self.session.execute(
            insert(Chat).values(support_user_id=owner).on_conflict_do_nothing(index_elements=["support_user_id"])
        )
        return (await self.session.scalars(select(Chat).where(Chat.support_user_id == owner).with_for_update())).one()

    async def support_inbox(self, limit: int, offset: int) -> list[Chat]:
        query = select(Chat).where(Chat.support_user_id.is_not(None), Chat.last_message_at.is_not(None))
        return list(await self.session.scalars(query.order_by(Chat.last_message_at.desc(), Chat.id).limit(limit).offset(offset)))

    async def delete_support(self, owner: uuid.UUID) -> None:
        await self.session.execute(delete(Chat).where(Chat.support_user_id == owner))

    async def cutoffs(self, user_id: uuid.UUID, chat_ids: list[uuid.UUID]) -> dict[uuid.UUID, datetime]:
        rows = await self.session.execute(select(ClearedChat.chat_id, ClearedChat.cleared_at).where(
            ClearedChat.user_id == user_id, ClearedChat.chat_id.in_(chat_ids)
        ))
        return dict(rows.all())

    async def clear(self, chat_id: uuid.UUID, user_id: uuid.UUID) -> None:
        cutoff = func.clock_timestamp()
        await self.session.execute(insert(ClearedChat).values(
            chat_id=chat_id, user_id=user_id, cleared_at=cutoff
        ).on_conflict_do_update(index_elements=["chat_id", "user_id"], set_={"cleared_at": cutoff}))

    async def lock(self, chat_id: uuid.UUID) -> Chat:
        chat = await self.session.get(Chat, chat_id, with_for_update=True, populate_existing=True)
        if chat is None:
            raise NotFound("Чат не найден")
        return chat

    async def get_or_create_for_matches(self, match_ids: list[uuid.UUID]) -> list[Chat]:
        if not match_ids:
            return []
        await self.session.execute(
            insert(Chat)
            .values([{"id": uuid.uuid4(), "match_id": m} for m in match_ids])
            .on_conflict_do_nothing(index_elements=["match_id"])
        )
        return await self.for_matches(match_ids)

    async def for_matches(self, match_ids: list[uuid.UUID]) -> list[Chat]:
        return list(await self.session.scalars(select(Chat).where(Chat.match_id.in_(match_ids))))

    async def add_message(self, message: Message) -> None:
        self.session.add(message)
        await self.session.flush()
        await self.session.refresh(message)

    async def messages(
        self, chat_id: uuid.UUID, before: datetime | None, limit: int,
        cutoff: datetime | None = None, after: datetime | None = None,
    ) -> list[Message]:
        query = select(Message).where(Message.chat_id == chat_id)
        if cutoff is not None:
            query = query.where(Message.sent_at > cutoff)
        if before is not None:
            query = query.where(Message.sent_at < before)
        if after is not None:
            query = query.where(Message.sent_at > after).order_by(Message.sent_at)
            return list(await self.session.scalars(query.limit(limit)))
        rows = list(await self.session.scalars(query.order_by(Message.sent_at.desc()).limit(limit)))
        rows.reverse()  # старые сверху
        return rows

    async def support_messages(
        self, owner: uuid.UUID, before: datetime | None, after: datetime | None, limit: int
    ) -> list[Message]:
        chat_id = await self.session.scalar(select(Chat.id).where(Chat.support_user_id == owner))
        if chat_id is None:
            return []
        return await self.messages(chat_id, before, limit, after=after)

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
                Chat.match_id.is_not(None),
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
