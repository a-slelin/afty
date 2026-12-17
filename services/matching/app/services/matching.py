import json
import logging
import uuid
from datetime import UTC, datetime, timedelta

from affinity_common.errors import BadRequest, Conflict, Forbidden, NotFound
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.chat import ChatClient
from app.clients.profile import ProfileClient
from app.models import Like, Match
from app.repositories.matching import MatchingRepository
from app.schemas.matching import (
    BlockOut, FeedCard, LikeRequest, LikeResult, Limits, MatchOut, SuperLikeOut, IncomingLikeOut,
)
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

    async def _publish(self, users: list[uuid.UUID], event: dict) -> None:
        try:
            for user in users:
                await self.limits.redis.publish(f"chat:user:{user}", json.dumps(event, default=str, ensure_ascii=False))
        except RedisError:
            logging.getLogger(__name__).warning("matching notification failed", exc_info=True)

    def _skipped_after(self) -> datetime:
        """Пропуски старше этой отметки больше не скрывают анкету."""
        return datetime.now(UTC) - timedelta(days=self.skip_hide_days)

    @staticmethod
    def _feed_key(user_id: uuid.UUID, target: uuid.UUID) -> str:
        return f"matching:feed-shown:{user_id}:{target}"

    async def feed(self, user_id: uuid.UUID, limit: int) -> list[FeedCard]:
        exclude = await self.repo.seen_user_ids(user_id, self._skipped_after())
        exclude.add(user_id)
        cards = await self.profiles.feed(user_id, exclude, limit)
        # Действие из ленты разрешено для действительно выданной сервером анкеты.
        # Временные отметки хранятся в существующем Redis; схема PostgreSQL не меняется.
        if cards:
            async with self.limits.redis.pipeline(transaction=False) as pipe:
                for card in cards:
                    pipe.set(self._feed_key(user_id, card.user_id), "1", ex=86400)
                await pipe.execute()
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

        sender = await self.profiles.card(user_id)
        if sender is None:
            raise Forbidden("Сначала заполните анкету — без неё нельзя ставить лайки")
        card = await self.profiles.card(target)
        if card is None or card.get("is_hidden"):
            raise NotFound("Анкета не найдена")
        if await self.repo.is_blocked_between(user_id, target):
            raise Forbidden("Пользователь недоступен")
        if await self.repo.get_like(user_id, target):
            raise Conflict("Вы уже лайкнули эту анкету")

        reverse = await self.repo.get_like(target, user_id)
        if reverse is not None and not reverse.is_super:
            if not await self.limits.redis.exists(self._feed_key(user_id, target)):
                raise Forbidden("Ответить на обычный лайк можно только при встрече анкеты в ленте")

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
            await self._publish([target], {"type": "like", "from_user": str(user_id), "is_super": data.is_super,
                                           "sender_name": sender.get("display_name") if data.is_super else None})
            return LikeResult(matched=False, message=message)
        await self._publish([target], {"type": "match", "match_id": str(match.id), "from_user": str(user_id)})
        await self._publish([user_id], {"type": "matching_changed"})
        cards = await self.profiles.cards([target], user_id)
        return LikeResult(
            matched=True,
            message=message,
            match=MatchOut(
                id=match.id, user=cards.get(target), compatibility=match.compatibility, created_at=match.created_at
            ),
        )

    async def accept_super_like(self, user_id: uuid.UUID, target: uuid.UUID) -> LikeResult:
        incoming = await self.repo.incoming_likes(user_id, self._skipped_after(), super_only=True)
        if not any(like.from_user == target for like in incoming):
            raise Forbidden("Ответить из раздела лайков можно только на входящий супер-лайк")
        return await self.like(user_id, LikeRequest(to_user=target))

    async def incoming_super_likes(self, user_id: uuid.UUID) -> list[SuperLikeOut]:
        likes = await self.repo.incoming_likes(user_id, self._skipped_after(), super_only=True)
        blocked = await self.repo.blocked_either_way(user_id)
        likes = [like for like in likes if like.from_user not in blocked]
        cards = await self.profiles.cards([like.from_user for like in likes], user_id)
        return [
            SuperLikeOut(from_user=cards[like.from_user], message=like.message, created_at=like.created_at)
            for like in likes
            if like.from_user in cards and not cards[like.from_user].is_hidden
        ]

    async def incoming_likes(self, user_id: uuid.UUID) -> list[IncomingLikeOut]:
        likes = await self.repo.incoming_likes(user_id, self._skipped_after())
        blocked = await self.repo.blocked_either_way(user_id)
        likes = [like for like in likes if like.from_user not in blocked]
        cards = await self.profiles.cards([like.from_user for like in likes], user_id)
        return [IncomingLikeOut(id=like.id, from_user=cards[like.from_user], message=like.message,
            created_at=like.created_at, is_super=like.is_super, seen_at=like.seen_at)
            for like in likes if like.from_user in cards and not cards[like.from_user].is_hidden]

    async def mark_likes_seen(self, user_id: uuid.UUID, ids: list[uuid.UUID]) -> None:
        await self.repo.mark_likes_seen(user_id, ids)
        await self.session.commit()
        await self._publish([user_id], {"type": "likes_seen"})

    async def get_limits(self, user_id: uuid.UUID) -> Limits:
        return Limits(
            likes_limit=self.limits.limits[LIKE],
            likes_left=await self.limits.left(LIKE, user_id),
            super_likes_limit=self.limits.limits[SUPER],
            super_likes_left=await self.limits.left(SUPER, user_id),
            skip_hide_days=self.skip_hide_days,
            super_like_default_message=self.default_super_message,
        )

    async def skip(self, user_id: uuid.UUID, target: uuid.UUID) -> bool:
        if target == user_id:
            raise BadRequest("Нельзя пропустить самого себя")
        if await self.profiles.card(target) is None:
            raise NotFound("Анкета не найдена")
        reverse_like = await self.repo.get_like(target, user_id)
        missed = (reverse_like is not None and not await self.repo.is_blocked_between(user_id, target)
                  and await self.repo.get_like(user_id, target) is None)
        await self.repo.add_skip(user_id, target)
        await self.limits.redis.delete(self._feed_key(user_id, target))
        if missed and reverse_like is not None:
            await self.repo.mark_likes_seen(user_id, [reverse_like.id])
        await self.session.commit()
        await self._publish([user_id], {"type": "matching_changed"})
        return missed

    async def block(self, user_id: uuid.UUID, target: uuid.UUID) -> None:
        if target == user_id:
            raise BadRequest("Нельзя заблокировать самого себя")
        await self.repo.add_block(user_id, target)
        await self.session.commit()
        await self._publish([user_id, target], {"type": "matching_changed"})

    async def unblock(self, user_id: uuid.UUID, target: uuid.UUID) -> None:
        await self.repo.remove_block(user_id, target)
        await self.session.commit()
        await self._publish([user_id, target], {"type": "matching_changed"})

    async def blocks(self, user_id: uuid.UUID) -> list[BlockOut]:
        blocks = await self.repo.blocks_by(user_id)
        cards = await self.profiles.cards([b.blocked_id for b in blocks])
        return [BlockOut(user_id=b.blocked_id, user=cards.get(b.blocked_id), created_at=b.created_at) for b in blocks]

    async def matches(self, user_id: uuid.UUID) -> list[MatchOut]:
        matches = await self.repo.matches_of(user_id)
        blocked = await self.repo.blocked_either_way(user_id)
        matches = [m for m in matches if partner_of(m, user_id) not in blocked]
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
