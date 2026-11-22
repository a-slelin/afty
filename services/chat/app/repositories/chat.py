import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chat, Message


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

    async def delete_by_matches(self, match_ids: list[uuid.UUID]) -> None:
        if match_ids:
            await self.session.execute(delete(Chat).where(Chat.match_id.in_(match_ids)))
