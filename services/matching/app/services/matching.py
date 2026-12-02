import uuid
from datetime import UTC, datetime, timedelta

from affinity_common.errors import BadRequest, Conflict, Forbidden, NotFound
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.chat import ChatClient
from app.clients.profile import ProfileClient
from app.models import Like, Match
from app.repositories.matching import MatchingRepository
from app.schemas.matching import BlockOut, FeedCard, LikeRequest, LikeResult, Limits, MatchOut, SuperLikeOut
from app.services.limits import LIKE, SUPER, DailyLimits


def partner_of(match: Match, user_id: uuid.UUID) -> uuid.UUID:
    return match.user_b if match.user_a == user_id else match.user_a


class MatchingService:
    def __init__(
        self,
        session: AsyncSession,
        profiles: ProfileClient,
        limits: DailyLimits,
        chats: ChatClient,
        *,
        skip_hide_days: int = 7,
        default_super_message: str = "Привет! Мне очень понравилась твоя анкета ✨",
    ) -> None:
        self.session = session
        self.limits = limits
        self.chats = chats
        self.default_super_message = default_super_message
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

    async def like(self, user_id: uuid.UUID, data: LikeRequest) -> LikeResult:
        target = data.to_user
        if target == user_id:
            raise BadRequest("Нельзя лайкнуть самого себя")
        message = (data.message or "").strip() or None
        if data.is_super and not message:
            # Пользователь не захотел писать сам — отправляем сообщение-заглушку
            message = self.default_super_message
        if not data.is_super and message:
            raise BadRequest("Сообщение можно отправить только с супер-лайком")

        if await self.profiles.card(user_id) is None:
            raise Forbidden("Сначала заполните анкету — без неё нельзя ставить лайки")
        card = await self.profiles.card(target)
        if card is None or card.get("is_hidden"):
            raise NotFound("Анкета не найдена")
        if await self.repo.is_blocked_between(user_id, target):
            raise Forbidden("Пользователь недоступен")
        if await self.repo.get_like(user_id, target):
            raise Conflict("Вы уже лайкнули эту анкету")

        kind = SUPER if data.is_super else LIKE
        await self.limits.consume(kind, user_id)
        try:
            await self.repo.add_like(Like(from_user=user_id, to_user=target, is_super=data.is_super, message=message))
            await self.repo.delete_skip(user_id, target)
            match = None
            if await self.repo.get_like(target, user_id):
                compatibility = await self.profiles.compatibility(user_id, target)
                match = await self.repo.add_match(user_id, target, compatibility)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            await self.limits.refund(kind, user_id)
            raise Conflict("Вы уже лайкнули эту анкету") from exc
        except Exception:
            await self.session.rollback()
            await self.limits.refund(kind, user_id)
            raise

        if match is None and await self.repo.get_like(target, user_id):
            # Встречный лайк мог быть зафиксирован одновременно с нашим: ни одна из двух транзакций
            # не видела чужой лайк. После коммита он виден — мэтч создаётся здесь (вставка идемпотентна).
            compatibility = await self.profiles.compatibility(user_id, target)
            match = await self.repo.add_match(user_id, target, compatibility)
            await self.session.commit()
        if match is None:
            return LikeResult(matched=False, message=message)
        cards = await self.profiles.cards([target], user_id)
        return LikeResult(
            matched=True,
            message=message,
            match=MatchOut(
                id=match.id, user=cards.get(target), compatibility=match.compatibility, created_at=match.created_at
            ),
        )

    async def incoming_super_likes(self, user_id: uuid.UUID) -> list[SuperLikeOut]:
        likes = await self.repo.incoming_super_likes(user_id, self._skipped_after())
        blocked = await self.repo.blocked_either_way(user_id)
        likes = [like for like in likes if like.from_user not in blocked]
        cards = await self.profiles.cards([like.from_user for like in likes], user_id)
        return [
            SuperLikeOut(from_user=cards[like.from_user], message=like.message, created_at=like.created_at)
            for like in likes
            if like.from_user in cards
        ]

    async def get_limits(self, user_id: uuid.UUID) -> Limits:
        return Limits(
            likes_limit=self.limits.limits[LIKE],
            likes_left=await self.limits.left(LIKE, user_id),
            super_likes_limit=self.limits.limits[SUPER],
            super_likes_left=await self.limits.left(SUPER, user_id),
            skip_hide_days=self.skip_hide_days,
            super_like_default_message=self.default_super_message,
        )

    async def skip(self, user_id: uuid.UUID, target: uuid.UUID) -> None:
        if target == user_id:
            raise BadRequest("Нельзя пропустить самого себя")
        if await self.profiles.card(target) is None:
            raise NotFound("Анкета не найдена")
        await self.repo.add_skip(user_id, target)
        await self.session.commit()

    async def block(self, user_id: uuid.UUID, target: uuid.UUID) -> None:
        if target == user_id:
            raise BadRequest("Нельзя заблокировать самого себя")
        match = await self.repo.get_match_between(user_id, target)
        await self.repo.add_block(user_id, target)
        # После разблокировки знакомства начинаются с чистого листа.
        await self.repo.delete_match_between(user_id, target)
        await self.repo.delete_likes_between(user_id, target)
        await self.session.commit()
        if match is not None:
            await self.chats.delete_chat(match.id)

    async def unblock(self, user_id: uuid.UUID, target: uuid.UUID) -> None:
        await self.repo.remove_block(user_id, target)
        await self.session.commit()

    async def blocks(self, user_id: uuid.UUID) -> list[BlockOut]:
        blocks = await self.repo.blocks_by(user_id)
        cards = await self.profiles.cards([b.blocked_id for b in blocks])
        return [BlockOut(user_id=b.blocked_id, user=cards.get(b.blocked_id), created_at=b.created_at) for b in blocks]

    async def matches(self, user_id: uuid.UUID) -> list[MatchOut]:
        matches = await self.repo.matches_of(user_id)
        cards = await self.profiles.cards([partner_of(m, user_id) for m in matches], user_id)
        return [
            MatchOut(
                id=m.id,
                user=cards.get(partner_of(m, user_id)),
                compatibility=m.compatibility,
                created_at=m.created_at,
            )
            for m in matches
        ]

    async def get_match(self, match_id: uuid.UUID) -> Match:
        match = await self.repo.get_match(match_id)
        if match is None:
            raise NotFound("Мэтч не найден")
        return match

    async def delete_user(self, user_id: uuid.UUID) -> None:
        await self.repo.delete_user(user_id)
        await self.session.commit()
        await self.limits.reset(user_id)
