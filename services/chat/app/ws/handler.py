"""WebSocket /chat/ws?token=<access_token>.

Клиент -> сервер:
  {"type": "message", "chat_id": "...", "text": "..."}
  {"type": "typing",  "chat_id": "..."}
  {"type": "ping"}
Сервер -> клиент:
  {"type": "message", "chat_id": "...", "message": {...}, "sender_name": "..."}
  {"type": "typing",  "chat_id": "...", "user_id": "...", "ttl": 5}
  {"type": "read_receipt", "chat_id": "...", "reader_id": "...", "receipt": {"id": "...", "sent_at": "..."}}
  {"type": "support_read_receipt", "user_id": "...", "reader_role": "user|admin", "receipt": {...}}
  {"type": "support", "user_id": "...", "message_id": "...", "sender_id": "..."}
  {"type": "like"} | {"type": "match"} | {"type": "read"} | {"type": "matching_changed"} | {"type": "likes_seen"}
  {"type": "pong"} | {"type": "error", "detail": "...", "request": {...}}
"""

import asyncio
import contextlib
import json
import logging
import uuid

from affinity_common import presence
from affinity_common.errors import AppError
from affinity_common.security import ACCESS, SCOPE_ADMIN
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import settings
from app.deps import db, guard, make_chat_service, redis
from app.services.events import user_channel

logger = logging.getLogger(__name__)

router = APIRouter()

WS_UNAUTHORIZED = 4401


@router.websocket("/chat/ws")
async def chat_ws(websocket: WebSocket, token: str = "") -> None:
    try:
        user = await guard.authenticate(token)
    except AppError:
        await websocket.close(code=WS_UNAUTHORIZED)
        return
    user_id = uuid.UUID(user.id)
    await websocket.accept()

    pubsub = redis.pubsub()
    channels = [user_channel(user_id)]
    if SCOPE_ADMIN in user.scopes:
        channels.append(user_channel("support-admins"))
    await pubsub.subscribe(*channels)
    forward = asyncio.create_task(_forward_events(websocket, pubsub, token))
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                guard.codec.decode(token, ACCESS)
            except AppError:
                await websocket.close(code=WS_UNAUTHORIZED)
                break
            if await guard.is_revoked(user.id, user.issued_at):
                await websocket.close(code=WS_UNAUTHORIZED)
                break
            await presence.touch(redis, user.id, settings.presence_ttl_seconds)
            await _handle_client_event(websocket, user_id, raw)
    except WebSocketDisconnect:
        pass
    finally:
        forward.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await forward
        await pubsub.unsubscribe(*channels)
        await pubsub.aclose()


async def _forward_events(websocket: WebSocket, pubsub, token: str) -> None:
    async for item in pubsub.listen():
        if item.get("type") == "message":
            # Вкладка может только читать сообщения. Проверяем отзыв и срок токена также перед доставкой.
            try:
                await guard.authenticate(token)
            except AppError:
                await websocket.close(code=WS_UNAUTHORIZED)
                return
            await websocket.send_text(item["data"])


async def _handle_client_event(websocket: WebSocket, user_id: uuid.UUID, raw: str) -> None:
    try:
        event = json.loads(raw)
        kind = event.get("type")
        if kind == "ping":
            await websocket.send_json({"type": "pong"})
            return
        chat_id = uuid.UUID(str(event.get("chat_id")))
        async with db.sessionmaker() as session:
            service = make_chat_service(session)
            if kind == "message":
                # Само сообщение придёт обоим участникам через pub/sub
                text = event.get("text")
                if not isinstance(text, str):
                    raise ValueError("invalid message text")
                await service.send(user_id, chat_id, text)
            elif kind == "typing":
                await service.set_typing(user_id, chat_id)
            else:
                raise ValueError("unknown event type")
    except WebSocketDisconnect:
        raise
    except AppError as exc:
        await websocket.send_json({"type": "error", "error": exc.code, "detail": exc.detail})
    except (ValueError, AttributeError, TypeError):
        await websocket.send_json({"type": "error", "error": "bad_request", "detail": "Некорректное событие"})
