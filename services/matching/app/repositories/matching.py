import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Block, Like, Skip


class MatchingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def seen_user_ids(self, user_id: uuid.UUID, skipped_after: datetime) -> set[uuid.UUID]:
        """Кого не показывать в ленте: лайкнутые, пропущенные после skipped_after, заблокированные (в обе стороны)."""
        liked = await self.session.scalars(select(Like.to_user).where(Like.from_user == user_id))
        skipped = await self.session.scalars(
            select(Skip.to_user).where(Skip.from_user == user_id, Skip.created_at > skipped_after)
        )
        return set(liked) | set(skipped) | await self.blocked_either_way(user_id)

    async def super_like_messages_from(self, senders: list[uuid.UUID], to_user: uuid.UUID) -> dict[uuid.UUID, str]:
        if not senders:
            return {}
        rows = await self.session.execute(
            select(Like.from_user, Like.message).where(
                Like.to_user == to_user, Like.is_super.is_(True), Like.from_user.in_(senders)
            )
        )
        return {from_user: message for from_user, message in rows}

    async def blocked_either_way(self, user_id: uuid.UUID) -> set[uuid.UUID]:
        by_me = await self.session.scalars(select(Block.blocked_id).where(Block.blocker_id == user_id))
        me_by = await self.session.scalars(select(Block.blocker_id).where(Block.blocked_id == user_id))
        return set(by_me) | set(me_by)
