import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.profile import ProfileClient
from app.repositories.matching import MatchingRepository
from app.schemas.matching import FeedCard


class MatchingService:
    def __init__(self, session: AsyncSession, profiles: ProfileClient, *, skip_hide_days: int = 7) -> None:
        self.repo = MatchingRepository(session)
        self.profiles = profiles
        self.skip_hide_days = skip_hide_days

    def _skipped_after(self) -> datetime:
        """Пропуски старше этой отметки больше не скрывают анкету."""
        return datetime.now(UTC) - timedelta(days=self.skip_hide_days)

    async def feed(self, user_id: uuid.UUID, limit: int) -> list[FeedCard]:
        exclude = await self.repo.seen_user_ids(user_id, self._skipped_after())
        exclude.add(user_id)
        cards = await self.profiles.feed(user_id, exclude, limit)
        messages = await self.repo.super_like_messages_from([c.user_id for c in cards], user_id)
        return [FeedCard(**c.model_dump(), super_like_message=messages.get(c.user_id)) for c in cards]
