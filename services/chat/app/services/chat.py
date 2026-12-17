import logging
import uuid
from datetime import UTC, datetime, timedelta

from affinity_common import presence
from affinity_common.errors import BadRequest, Conflict, Forbidden, NotFound
from affinity_common.redis import rate_limit
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.services import AuthClient, MatchInfo, MatchingClient, ProfileClient
from app.config import Settings
from app.models import Chat, Message, Report
from app.models.chat import CHAT_ACTIVE, REPORT_OPEN, REPORT_RESOLVED
from app.repositories.chat import ChatRepository, ReportRepository
from app.schemas.chat import Card, ChatOut, MessageOut, PresenceOut, ReadBoundary, ReportOut, SupportThread
from app.services.events import EventBus, typing_key


logger = logging.getLogger(__name__)

# Общая отметка команды поддержки, отдельно от пользователя и исторической границы.
SUPPORT_READER = uuid.UUID(int=1)


class ChatService:
    def __init__(
        self,
        session: AsyncSession,
        redis: Redis,
        settings: Settings,
        matching: MatchingClient,
        profiles: ProfileClient,
        auth: AuthClient,
    ) -> None:
        self.session = session
        self.redis = redis
        self.settings = settings
        self.matching = matching
        self.profiles = profiles
        self.auth = auth
        self.chats = ChatRepository(session)
        self.reports = ReportRepository(session)
        self.events = EventBus(redis)

    # --- доступ к чату ---

    async def _chat_for_user(self, chat_id: uuid.UUID, user_id: uuid.UUID) -> tuple[Chat, MatchInfo]:
        """Чат доступен, только если мэтч существует (проверка через matching-service) и пользователь в нём."""
        chat = await self.chats.get(chat_id)
        if chat is None or chat.match_id is None:
            raise NotFound("Чат не найден")
        match = await self.matching.get_match(chat.match_id)
        if match is None or not match.has(user_id):
            raise Forbidden("Чат недоступен")
        return chat, match

    def _status(self, ts: int | None, online: bool = False) -> str:
        return presence.status_from_timestamp(ts, self.settings.app_timezone, online=online)

    async def admin_profile(self, user_id: uuid.UUID) -> Card | None:
        return (await self.profiles.cards([user_id])).get(user_id)

    async def list_chats(self, user_id: uuid.UUID, *, include_cleared: bool = False) -> list[ChatOut]:
        matches = await self.matching.user_matches(user_id)
        if not matches:
            return []
        if not include_cleared:
            # Блокировка скрывает диалог, но не удаляет его и историю.
            matches = [m for m in matches if not m.blocked]
        if not matches:
            return []
        match_ids = [m.id for m in matches]
        if include_cleared:
            # Просмотр администратором не создаёт диалоги для новых мэтчей.
            chats = await self.chats.for_matches(match_ids)
        else:
            chats = await self.chats.get_or_create_for_matches(match_ids)
            await self.session.commit()
        by_match = {m.id: m for m in matches}
        if not include_cleared:
            cutoffs = await self.chats.cutoffs(user_id, [c.id for c in chats])
            chats = [c for c in chats if c.id not in cutoffs or (c.last_message_at and c.last_message_at > cutoffs[c.id])]
        partners = [by_match[c.match_id].partner_of(user_id) for c in chats]
        cards = await self.profiles.cards(partners, user_id)
        last = await self.chats.last_messages([c.id for c in chats])
        unread = await self.chats.unread_counts(user_id, [c.id for c in chats]) if not include_cleared else {}
        result = []
        for chat, partner_id in zip(chats, partners):
            ts, online = (None, False) if by_match[chat.match_id].blocked else await presence.get_activity(self.redis, str(partner_id))
            result.append(
                ChatOut(
                    id=chat.id,
                    match_id=chat.match_id,
                    status=chat.status,
                    last_message_at=chat.last_message_at,
                    created_at=by_match[chat.match_id].created_at,
                    unread_count=unread.get(chat.id, 0),
                    partner_id=partner_id,
                    partner=cards.get(partner_id),
                    partner_status=self._status(ts, online),
                    partner_last_seen_at=datetime.fromtimestamp(ts, UTC) if ts is not None else None,
                    last_message=MessageOut.model_validate(last[chat.id]) if chat.id in last else None,
                )
            )
        result.sort(key=lambda c: (c.last_message_at or c.created_at, c.id), reverse=True)
        return result

    async def chat_by_match(self, user_id: uuid.UUID, match_id: uuid.UUID) -> ChatOut:
        match = await self.matching.get_match(match_id)
        if match is None or not match.has(user_id):
            raise NotFound("Мэтч не найден")
        if match.blocked:
            raise Forbidden("Пользователь недоступен")
        (chat,) = await self.chats.get_or_create_for_matches([match_id])
        await self.session.commit()
        return await self.get_chat(user_id, chat.id)

    async def get_chat(self, user_id: uuid.UUID, chat_id: uuid.UUID) -> ChatOut:
        chat, match = await self._chat_for_user(chat_id, user_id)
        partner_id = match.partner_of(user_id)
        cards = {} if match.blocked else await self.profiles.cards([partner_id], user_id)
        last = await self.chats.last_messages([chat.id])
        preview = last.get(chat.id)
        cutoff = (await self.chats.cutoffs(user_id, [chat.id])).get(chat.id)
        if preview and cutoff and preview.sent_at <= cutoff:
            preview = None
        ts, online = (None, False) if match.blocked else await presence.get_activity(self.redis, str(partner_id))
        # Только личная отметка собеседника: историческая служебная граница
        # миграции не является подтверждением реального прочтения.
        boundary = None if match.blocked else await self.chats.read_boundary(chat.id, partner_id)
        return ChatOut(
            id=chat.id,
            match_id=chat.match_id,
            status="blocked" if match.blocked else chat.status,
            partner_read=ReadBoundary(sent_at=boundary[0], id=boundary[1]) if boundary else None,
            created_at=match.created_at,
            unread_count=(await self.chats.unread_counts(user_id, [chat.id])).get(chat.id, 0),
            last_message_at=preview.sent_at if preview else None,
            partner_id=partner_id,
            partner=cards.get(partner_id),
            partner_status=self._status(ts, online),
            partner_last_seen_at=datetime.fromtimestamp(ts, UTC) if ts is not None else None,
            last_message=MessageOut.model_validate(preview) if preview else None,
        )

    # --- сообщения ---

    async def history(
        self, user_id: uuid.UUID, chat_id: uuid.UUID, before: datetime | None, limit: int, *,
        after: datetime | None = None, include_cleared: bool = False,
        before_id: uuid.UUID | None = None, after_id: uuid.UUID | None = None,
    ) -> list[MessageOut]:
        await self._chat_for_user(chat_id, user_id)
        cutoffs = {} if include_cleared else await self.chats.cutoffs(user_id, [chat_id])
        rows = await self.chats.messages(chat_id, before, limit, cutoff=cutoffs.get(chat_id), after=after,
                                         before_id=before_id, after_id=after_id)
        return [MessageOut.model_validate(m) for m in rows]

    async def clear_chat(self, user_id: uuid.UUID, chat_id: uuid.UUID) -> None:
        await self._chat_for_user(chat_id, user_id)
        await self.chats.lock(chat_id)
        await self.chats.clear(chat_id, user_id)
        await self.session.commit()
        try:
            await self.events.publish([user_id], {"type": "read", "chat_id": str(chat_id)})
        except RedisError:
            logger.warning("clear notification failed", exc_info=True)

    async def mark_read(self, user_id: uuid.UUID, message_id: uuid.UUID, chat_id: uuid.UUID | None = None) -> None:
        partner_id = None
        support = chat_id is None
        if support:
            chat_id = await self.chats.support_id(user_id)
            if chat_id is None:
                raise NotFound("Чат поддержки не найден")
        else:
            _, match = await self._chat_for_user(chat_id, user_id)
            if not match.blocked:
                partner_id = match.partner_of(user_id)
        boundary = await self.chats.mark_read(chat_id, user_id, message_id)
        await self.session.commit()
        if boundary is None:
            return  # Старое или повторное подтверждение не двигает границу.
        try:
            await self.events.publish([user_id], {"type": "read", "chat_id": str(chat_id)})
            if support:
                await self._publish_support_read(user_id, "user", boundary)
            elif partner_id is not None:
                receipt = ReadBoundary(sent_at=boundary[0], id=boundary[1])
                await self.events.publish([partner_id], {
                    "type": "read_receipt", "chat_id": str(chat_id),
                    "reader_id": str(user_id), "receipt": receipt.model_dump(mode="json"),
                })
        except RedisError:
            logger.warning("read notification failed", exc_info=True)

    async def total_unread(self, user_id: uuid.UUID) -> int:
        matches = await self.matching.user_matches(user_id)
        chats = await self.chats.for_matches([m.id for m in matches if not m.blocked])
        return sum((await self.chats.unread_counts(user_id, [c.id for c in chats])).values())

    async def support_unread(self, user_id: uuid.UUID) -> int:
        chat_id = await self.chats.support_id(user_id)
        return (await self.chats.unread_counts(user_id, [chat_id])).get(chat_id, 0) if chat_id else 0

    async def _message_text(self, user_id: uuid.UUID, text: str) -> str:
        text = text.strip()
        if not text:
            raise BadRequest("Пустое сообщение")
        if len(text) > self.settings.message_max_length:
            raise BadRequest("Сообщение слишком длинное")
        await rate_limit(
            self.redis,
            f"message:{user_id}",
            self.settings.message_rate_limit,
            self.settings.message_rate_window_seconds,
        )
        return text

    async def _store_message(self, chat: Chat, sender: uuid.UUID, text: str) -> MessageOut:
        message = Message(chat_id=chat.id, sender_id=sender, text=text, sent_at=func.clock_timestamp())
        await self.chats.add_message(message)
        chat.last_message_at = message.sent_at
        await self.session.commit()
        return MessageOut.model_validate(message)

    async def send(self, user_id: uuid.UUID, chat_id: uuid.UUID, text: str) -> MessageOut:
        text = await self._message_text(user_id, text)
        _, match = await self._chat_for_user(chat_id, user_id)
        chat = await self.chats.lock(chat_id)
        if await self.matching.is_blocked_between(user_id, match.partner_of(user_id)):
            raise Forbidden("Пользователь недоступен")
        if chat.status != CHAT_ACTIVE:
            raise Conflict("Чат в архиве из-за долгой неактивности — доступен только для чтения")
        out = await self._store_message(chat, user_id, text)
        # Имя берём из profile-service; сбой обогащения не отменяет сохранённое сообщение.
        sender_name = None
        try:
            sender = (await self.profiles.cards([user_id], match.partner_of(user_id))).get(user_id)
            if sender:
                sender_name = sender.display_name
        except Exception:
            logger.warning("message sender lookup failed for %s", user_id, exc_info=True)
        try:
            await self.redis.delete(typing_key(chat.id, user_id))
            await self.events.publish(
                [match.user_a, match.user_b], {"type": "message", "chat_id": str(chat.id), "message": out.model_dump(), "sender_name": sender_name}
            )
        except RedisError:
            logger.warning("message notification failed for %s", chat.id, exc_info=True)
        return out

    # В поддержке владелец определяется токеном пользователя либо защищённым маршрутом администратора.
    async def require_support_owner(self, owner: uuid.UUID) -> None:
        if not await self.auth.user_exists(owner):
            raise NotFound("Пользователь не найден")

    async def support_inbox(self, limit: int, offset: int) -> list[SupportThread]:
        chats = await self.chats.support_inbox(limit, offset)
        cards = await self.profiles.cards([c.support_user_id for c in chats])
        last = await self.chats.last_messages([c.id for c in chats])
        return [SupportThread(
            id=c.id, user_id=c.support_user_id,
            display_name=cards[c.support_user_id].display_name if c.support_user_id in cards else None,
            last_message=MessageOut.model_validate(last[c.id]) if c.id in last else None,
        ) for c in chats]

    async def support_read_boundary(self, owner: uuid.UUID, *, admin: bool = False) -> ReadBoundary | None:
        chat_id = await self.chats.support_id(owner)
        if chat_id is None:
            return None
        reader = owner if admin else SUPPORT_READER
        boundary = await self.chats.read_boundary(chat_id, reader)
        return ReadBoundary(sent_at=boundary[0], id=boundary[1]) if boundary else None

    async def _publish_support_read(self, owner: uuid.UUID, role: str,
                                    boundary: tuple[datetime, uuid.UUID]) -> None:
        receipt = ReadBoundary(sent_at=boundary[0], id=boundary[1])
        await self.events.publish([owner, "support-admins"], {
            "type": "support_read_receipt", "user_id": str(owner), "reader_role": role,
            "receipt": receipt.model_dump(mode="json"),
        })

    async def mark_support_admin_read(self, owner: uuid.UUID, message_id: uuid.UUID) -> None:
        chat_id = await self.chats.support_id(owner)
        if chat_id is None:
            raise NotFound("Чат поддержки не найден")
        boundary = await self.chats.mark_read(chat_id, SUPPORT_READER, message_id)
        await self.session.commit()
        if boundary is not None:
            try:
                await self._publish_support_read(owner, "admin", boundary)
            except RedisError:
                logger.warning("support read notification failed", exc_info=True)

    async def support_history(self, owner: uuid.UUID, before: datetime | None, after: datetime | None,
                              limit: int, before_id: uuid.UUID | None = None,
                              after_id: uuid.UUID | None = None) -> list[MessageOut]:
        rows = await self.chats.support_messages(owner, before, after, limit, before_id, after_id)
        return [MessageOut.model_validate(m) for m in rows]

    async def support_send(self, owner: uuid.UUID, sender: uuid.UUID, text: str) -> MessageOut:
        text = await self._message_text(sender, text)
        chat = await self.chats.support_chat(owner)
        out = await self._store_message(chat, sender, text)
        try:
            await self.events.publish([owner, "support-admins"], {"type": "support", "user_id": str(owner), "message_id": str(out.id), "sender_id": str(sender)})
        except RedisError:
            # Сообщение уже сохранено. Клиент получит его при следующей синхронизации.
            logger.warning("support notification failed for %s", chat.id, exc_info=True)
        return out

    # --- «печатает…» ---

    async def set_typing(self, user_id: uuid.UUID, chat_id: uuid.UUID) -> None:
        chat, match = await self._chat_for_user(chat_id, user_id)
        if await self.matching.is_blocked_between(user_id, match.partner_of(user_id)):
            raise Forbidden("Пользователь недоступен")
        await self.redis.set(typing_key(chat.id, user_id), 1, ex=self.settings.typing_ttl_seconds)
        await self.events.publish(
            [match.partner_of(user_id)],
            {"type": "typing", "chat_id": str(chat.id), "user_id": str(user_id), "ttl": self.settings.typing_ttl_seconds},
        )

    async def is_partner_typing(self, user_id: uuid.UUID, chat_id: uuid.UUID) -> bool:
        chat, match = await self._chat_for_user(chat_id, user_id)
        return bool(await self.redis.exists(typing_key(chat.id, match.partner_of(user_id))))

    # --- «был в сети» ---

    async def presence(self, viewer_id: uuid.UUID, user_id: uuid.UUID) -> PresenceOut:
        if viewer_id != user_id:
            matches = await self.matching.user_matches(viewer_id)
            if not any(not m.blocked and m.partner_of(viewer_id) == user_id for m in matches):
                raise Forbidden("Статус пользователя недоступен")
        ts, online = await presence.get_activity(self.redis, str(user_id))
        return PresenceOut(
            user_id=user_id,
            status=self._status(ts, online),
            last_seen_at=datetime.fromtimestamp(ts, UTC) if ts else None,
        )

    async def delete_chat_by_match(self, match_id: uuid.UUID) -> None:
        await self.chats.delete_by_matches([match_id])
        await self.session.commit()

    async def report(self, reporter_id: uuid.UUID, target_id: uuid.UUID, reason: str) -> ReportOut:
        if reporter_id == target_id:
            raise BadRequest("Нельзя пожаловаться на самого себя")
        if not await self.auth.user_exists(target_id):
            raise NotFound("Пользователь не найден")
        if await self.reports.has_open(reporter_id, target_id):
            raise Conflict("Вы уже пожаловались на этого пользователя — жалоба на рассмотрении")
        report = await self.reports.add(Report(reporter_id=reporter_id, target_id=target_id, reason=reason.strip()))
        await self.session.commit()
        return ReportOut.model_validate(report)

    async def archive_inactive(self) -> int:
        threshold = datetime.now(UTC) - timedelta(days=self.settings.chat_archive_days)
        count = await self.chats.archive_inactive(threshold)
        await self.session.commit()
        if count:
            logger.info("archived %s inactive chats", count)
        return count

    async def list_reports(self, status: str | None, limit: int, offset: int) -> list[ReportOut]:
        reports = await self.reports.list(status, limit, offset)
        user_ids = list({r.reporter_id for r in reports} | {r.target_id for r in reports})
        cards = await self.profiles.cards(user_ids)
        result = []
        for report in reports:
            out = ReportOut.model_validate(report)
            reporter, target = cards.get(report.reporter_id), cards.get(report.target_id)
            out.reporter_name = reporter.display_name if reporter else None
            out.target_name = target.display_name if target else None
            result.append(out)
        return result

    async def resolve_report(self, report_id: uuid.UUID) -> ReportOut:
        return await self.decide_report(report_id, REPORT_RESOLVED)

    async def decide_report(
        self, report_id: uuid.UUID, decision: str, admin_id: str | None = None, duration: str | None = None
    ) -> ReportOut:
        report = await self.reports.lock(report_id)
        if report is None:
            raise NotFound("Жалоба не найдена")
        if report.status != REPORT_OPEN:
            if report.status != decision:
                raise Conflict("По жалобе уже принято решение")
            return ReportOut.model_validate(report)
        if decision == "blocked":
            if not admin_id or not duration:
                raise BadRequest("Для блокировки нужны администратор и срок")
            await self.auth.block_user(report.target_id, admin_id, duration)
        report.status = decision
        await self.session.commit()
        return ReportOut.model_validate(report)

    async def delete_user(self, user_id: uuid.UUID) -> None:
        matches = await self.matching.user_matches(user_id)
        await self.chats.delete_by_matches([m.id for m in matches])
        await self.chats.delete_support(user_id)
        await self.chats.delete_messages_by_sender(user_id)
        await self.reports.delete_for_user(user_id)
        await self.session.commit()
