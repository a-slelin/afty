"""Метка последней активности пользователя («был в сети»). Ключ общий для всех сервисов."""

import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from redis.asyncio import Redis


def last_seen_key(user_id: str) -> str:
    return f"presence:last_seen:{user_id}"


async def touch(redis: Redis, user_id: str, ttl_seconds: int) -> None:
    await redis.set(last_seen_key(user_id), int(time.time()), ex=ttl_seconds)


async def get_last_seen(redis: Redis, user_id: str) -> int | None:
    value = await redis.get(last_seen_key(user_id))
    return int(value) if value else None


def status_from_timestamp(ts: int | None, timezone: str) -> str:
    """'today' | 'yesterday' | 'long_ago' — «сегодня», «вчера», «давно»."""
    if ts is None:
        return "long_ago"
    tz = ZoneInfo(timezone)
    seen = datetime.fromtimestamp(ts, tz).date()
    today = datetime.now(tz).date()
    if seen >= today:
        return "today"
    if seen == today - timedelta(days=1):
        return "yesterday"
    return "long_ago"
