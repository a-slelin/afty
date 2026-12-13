"""Доставка событий чата через Redis pub/sub: канал на пользователя, работает при нескольких инстансах."""

import json
import uuid

from redis.asyncio import Redis


def user_channel(user_id: uuid.UUID | str) -> str:
    return f"chat:user:{user_id}"


def typing_key(chat_id: uuid.UUID | str, user_id: uuid.UUID | str) -> str:
    return f"chat:typing:{chat_id}:{user_id}"


class EventBus:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def publish(self, user_ids: list[uuid.UUID | str], event: dict) -> None:
        payload = json.dumps(event, default=str, ensure_ascii=False)
        for user_id in user_ids:
            await self.redis.publish(user_channel(user_id), payload)
