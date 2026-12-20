"""Дневные лимиты лайков и супер-лайков (ФТ-3.6, §3.3): счётчики, 429, сброс в полночь по часовому поясу сервиса."""

import asyncio
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from affinity_common.errors import TooManyRequests

from conftest import load_module

limits_module = load_module("limits", "services/matching/app/services/limits.py")
DailyLimits, LIKE, SUPER = limits_module.DailyLimits, limits_module.LIKE, limits_module.SUPER


class FakeRedis:
    def __init__(self):
        self.data: dict[str, int] = {}
        self.ttl: dict[str, int] = {}

    async def incr(self, key):
        self.data[key] = self.data.get(key, 0) + 1
        return self.data[key]

    async def decr(self, key):
        self.data[key] = self.data.get(key, 0) - 1
        return self.data[key]

    async def expire(self, key, seconds):
        self.ttl[key] = seconds

    async def get(self, key):
        return self.data.get(key)

    async def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)


def make(likes=3, supers=1):
    redis = FakeRedis()
    return DailyLimits(redis, "Europe/Moscow", {LIKE: likes, SUPER: supers}), redis


def run(coro):
    return asyncio.run(coro)


def test_limit_is_consumed_and_remaining_is_reported():
    limits, _ = make(likes=3)
    user = uuid.uuid4()

    async def scenario():
        assert await limits.left(LIKE, user) == 3
        await limits.consume(LIKE, user)
        await limits.consume(LIKE, user)
        return await limits.left(LIKE, user)

    assert run(scenario()) == 1


def test_exceeding_limit_raises_429_and_does_not_go_negative():
    limits, _ = make(supers=1)
    user = uuid.uuid4()

    async def scenario():
        await limits.consume(SUPER, user)
        for _ in range(3):
            with pytest.raises(TooManyRequests) as exc:
                await limits.consume(SUPER, user)
            assert exc.value.status_code == 429 and "супер-лайков" in exc.value.detail
        return await limits.left(SUPER, user)

    assert run(scenario()) == 0


def test_like_and_super_like_counters_are_independent():
    limits, _ = make(likes=2, supers=1)
    user = uuid.uuid4()

    async def scenario():
        await limits.consume(SUPER, user)
        return await limits.left(LIKE, user), await limits.left(SUPER, user)

    assert run(scenario()) == (2, 0)


def test_limits_are_per_user():
    limits, _ = make(likes=1)
    first, second = uuid.uuid4(), uuid.uuid4()

    async def scenario():
        await limits.consume(LIKE, first)
        await limits.consume(LIKE, second)  # не должно бросить
        return await limits.left(LIKE, second)

    assert run(scenario()) == 0






