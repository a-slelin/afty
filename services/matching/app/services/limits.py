"""Дневные лимиты лайков и супер-лайков (счётчики в Redis, сброс в полночь по APP_TIMEZONE)."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from affinity_common.errors import TooManyRequests
from redis.asyncio import Redis

LIKE = "like"
SUPER = "super"


class DailyLimits:
    def __init__(self, redis: Redis, timezone: str, limits: dict[str, int]) -> None:
        self.redis = redis
        self.tz = ZoneInfo(timezone)
        self.limits = limits

    def _key(self, kind: str, user_id: uuid.UUID) -> str:
        day = datetime.now(self.tz).strftime("%Y-%m-%d")
        return f"matching:limit:{kind}:{user_id}:{day}"

    async def consume(self, kind: str, user_id: uuid.UUID) -> None:
        key = self._key(kind, user_id)
        used = await self.redis.incr(key)
        if used == 1:
            await self.redis.expire(key, 2 * 24 * 60 * 60)
        if used > self.limits[kind]:
            await self.redis.decr(key)
            name = "супер-лайков" if kind == SUPER else "лайков"
            raise TooManyRequests(f"Дневной лимит {name} исчерпан")

    async def refund(self, kind: str, user_id: uuid.UUID) -> None:
        await self.redis.decr(self._key(kind, user_id))

    async def left(self, kind: str, user_id: uuid.UUID) -> int:
        used = int(await self.redis.get(self._key(kind, user_id)) or 0)
        return max(self.limits[kind] - used, 0)

    async def reset(self, user_id: uuid.UUID) -> None:
        await self.redis.delete(*(self._key(kind, user_id) for kind in self.limits))
