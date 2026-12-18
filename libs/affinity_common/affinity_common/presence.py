"""Метка последней активности пользователя («был в сети»). Ключ общий для всех сервисов."""

import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from redis.asyncio import Redis

# Heartbeat клиента каждые 15 секунд; запас на задержки и несколько вкладок.
ONLINE_WINDOW_SECONDS = 45


def last_seen_key(user_id: str) -> str:
    return f"presence:last_seen:{user_id}"


def online_key(user_id: str) -> str:
    return f"presence:online:{user_id}"


async def touch(redis: Redis, user_id: str, ttl_seconds: int) -> None:
    # Две метки: история активности и короткоживущий онлайн-флаг.
    # Не удаляем их при закрытии одной вкладки: другие вкладки могут быть активны.
    async with redis.pipeline() as pipe:
        pipe.set(last_seen_key(user_id), int(time.time()), ex=ttl_seconds)
        pipe.set(online_key(user_id), "1", ex=ONLINE_WINDOW_SECONDS)
        await pipe.execute()


async def get_last_seen(redis: Redis, user_id: str) -> int | None:
    value = await redis.get(last_seen_key(user_id))
    return int(value) if value else None


async def get_activity(redis: Redis, user_id: str) -> tuple[int | None, bool]:
    seen, online = await redis.mget(last_seen_key(user_id), online_key(user_id))
    return (int(seen) if seen else None, online is not None)


def status_from_timestamp(ts: int | None, timezone: str, *, online: bool = False) -> str:
    """online / today / yesterday / long_ago; точное время передаётся отдельно."""
    if online:
        return "online"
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
