import uuid
from datetime import datetime

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Block, Like, Match, Skip


def ordered_pair(a: uuid.UUID, b: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    return (a, b) if str(a) < str(b) else (b, a)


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

    async def get_like(self, from_user: uuid.UUID, to_user: uuid.UUID) -> Like | None:
        return await self.session.scalar(select(Like).where(Like.from_user == from_user, Like.to_user == to_user))

    async def add_like(self, like: Like) -> None:
        self.session.add(like)
        await self.session.flush()

    async def delete_skip(self, from_user: uuid.UUID, to_user: uuid.UUID) -> None:
        await self.session.execute(delete(Skip).where(Skip.from_user == from_user, Skip.to_user == to_user))

    async def incoming_likes(self, user_id: uuid.UUID, skipped_after: datetime, *, super_only: bool = False) -> list[Like]:
        """Лайки мне, на которые я ещё не ответил (ни лайком, ни недавним пропуском)."""
        my_likes = select(Like.to_user).where(Like.from_user == user_id)
        my_skips = select(Skip.to_user).where(Skip.from_user == user_id, Skip.created_at > skipped_after)
        query = (
            select(Like)
            .where(
                Like.to_user == user_id,
                Like.from_user.not_in(my_likes),
                Like.from_user.not_in(my_skips),
            )
            .order_by(Like.is_super.desc(), Like.created_at.desc(), Like.id.desc())
        )
        if super_only:
            query = query.where(Like.is_super.is_(True))
        return list(await self.session.scalars(query))

    async def mark_likes_seen(self, user_id: uuid.UUID, ids: list[uuid.UUID]) -> None:
        if ids:
            await self.session.execute(
                update(Like)
                .where(Like.to_user == user_id, Like.id.in_(ids), Like.seen_at.is_(None))
                .values(seen_at=func.clock_timestamp())
            )

    async def get_match_between(self, a: uuid.UUID, b: uuid.UUID) -> Match | None:
        user_a, user_b = ordered_pair(a, b)
        return await self.session.scalar(select(Match).where(Match.user_a == user_a, Match.user_b == user_b))

    async def add_match(self, a: uuid.UUID, b: uuid.UUID, compatibility: int | None) -> Match:
        user_a, user_b = ordered_pair(a, b)
        await self.session.execute(
            insert(Match)
            .values(id=uuid.uuid4(), user_a=user_a, user_b=user_b, compatibility=compatibility)
            .on_conflict_do_nothing(index_elements=["user_a", "user_b"])
        )
        match = await self.get_match_between(a, b)
        assert match is not None
        return match

    async def is_blocked_between(self, a: uuid.UUID, b: uuid.UUID) -> bool:
        found = await self.session.scalar(
            select(Block.blocker_id).where(
                or_(
                    and_(Block.blocker_id == a, Block.blocked_id == b),
                    and_(Block.blocker_id == b, Block.blocked_id == a),
                )
            )
        )
        return found is not None

    async def add_skip(self, from_user: uuid.UUID, to_user: uuid.UUID) -> None:
        # Повторный пропуск обновляет дату — отсчёт срока скрытия начинается заново
        await self.session.execute(
            insert(Skip)
            .values(from_user=from_user, to_user=to_user)
            .on_conflict_do_update(index_elements=["from_user", "to_user"], set_={"created_at": func.now()})
        )

    async def delete_likes_between(self, a: uuid.UUID, b: uuid.UUID) -> None:
        await self.session.execute(
            delete(Like).where(
                or_(and_(Like.from_user == a, Like.to_user == b), and_(Like.from_user == b, Like.to_user == a))
            )
        )

    async def delete_match_between(self, a: uuid.UUID, b: uuid.UUID) -> None:
        user_a, user_b = ordered_pair(a, b)
        await self.session.execute(delete(Match).where(Match.user_a == user_a, Match.user_b == user_b))

    async def add_block(self, blocker: uuid.UUID, blocked: uuid.UUID) -> None:
        await self.session.execute(
            insert(Block).values(blocker_id=blocker, blocked_id=blocked).on_conflict_do_nothing()
        )

    async def remove_block(self, blocker: uuid.UUID, blocked: uuid.UUID) -> None:
        await self.session.execute(delete(Block).where(Block.blocker_id == blocker, Block.blocked_id == blocked))

    async def blocks_by(self, blocker: uuid.UUID) -> list[Block]:
        query = select(Block).where(Block.blocker_id == blocker).order_by(Block.created_at.desc())
        return list(await self.session.scalars(query))

    async def matches_of(self, user_id: uuid.UUID) -> list[Match]:
        query = (
            select(Match).where(or_(Match.user_a == user_id, Match.user_b == user_id)).order_by(Match.created_at.desc())
        )
        return list(await self.session.scalars(query))

    async def get_match(self, match_id: uuid.UUID) -> Match | None:
        return await self.session.get(Match, match_id)

    async def delete_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(delete(Like).where(or_(Like.from_user == user_id, Like.to_user == user_id)))
        await self.session.execute(delete(Skip).where(or_(Skip.from_user == user_id, Skip.to_user == user_id)))
        await self.session.execute(
            delete(Block).where(or_(Block.blocker_id == user_id, Block.blocked_id == user_id))
        )
        await self.session.execute(delete(Match).where(or_(Match.user_a == user_id, Match.user_b == user_id)))
