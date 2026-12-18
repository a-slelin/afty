from redis.asyncio import Redis

from affinity_common.errors import TooManyRequests


def make_redis(url: str) -> Redis:
    return Redis.from_url(url, decode_responses=True)


def _wait_text(seconds: int) -> str:
    if seconds >= 60:
        return f"{-(-seconds // 60)} мин"
    return f"{max(seconds, 1)} с"


async def rate_limit(
    redis: Redis, key: str, limit: int, window_seconds: int, detail: str = "Слишком много запросов"
) -> None:
    """Фиксированное окно: не более limit событий за window_seconds, иначе 429."""
    full_key = f"ratelimit:{key}"
    count = await redis.incr(full_key)
    ttl = await redis.ttl(full_key)
    if count == 1 or ttl < 0:
        await redis.expire(full_key, window_seconds)
        ttl = window_seconds
    if count > limit:
        raise TooManyRequests(f"{detail}, попробуйте через {_wait_text(ttl)}")


async def reset_rate_limit(redis: Redis, key: str) -> None:
    await redis.delete(f"ratelimit:{key}")
