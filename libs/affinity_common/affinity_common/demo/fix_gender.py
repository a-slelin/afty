"""Адресное исправление демоданных afty 68968d9. По умолчанию только просмотр."""

import argparse
import asyncio
import os
from collections import Counter
from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from affinity_common.demo import Dataset, build_dataset
from affinity_common.demo.gender_data import CHANGES, ROWS
from affinity_common.redis import make_redis

SELECT = {
    "profile": "SELECT user_id AS actor, gender AS extra, bio AS value FROM profile.profiles WHERE id = :id",
    "matching": """
        SELECT from_user AS actor, to_user AS extra, message AS value, is_super
        FROM matching.likes WHERE id = :id
    """,
    "chat": "SELECT sender_id AS actor, chat_id AS extra, text AS value FROM chat.messages WHERE id = :id",
}
UPDATE = {
    "profile": """
        UPDATE profile.profiles SET bio = :new
        WHERE id = :id AND user_id = :actor AND gender = :extra AND bio = :old
    """,
    "matching": """
        UPDATE matching.likes SET message = :new
        WHERE id = :id AND from_user = :actor AND to_user = :extra AND is_super IS TRUE AND message = :old
    """,
    "chat": """
        UPDATE chat.messages SET text = :new
        WHERE id = :id AND sender_id = :actor AND chat_id = :extra AND text = :old
    """,
}
READY = "подходит"
DONE = "уже исправлено"
MISSING = "нет записи"
EDITED = "изменено вручную"
UNKNOWN = "не подтверждены участники"
UPDATED = "обновлено"


@dataclass(frozen=True)
class Change:
    id: UUID
    actor: UUID
    extra: str | UUID
    old: str
    new: str


def changes_for(service: str) -> list[Change]:
    if len(CHANGES) != 16 or len(ROWS) != 55 or len({UUID(row[1]) for row in ROWS}) != 55:
        raise ValueError("Повреждён список исправлений")
    return [
        Change(UUID(key), UUID(actor), extra if service == "profile" else UUID(extra), *CHANGES[number])
        for group, key, actor, extra, number in ROWS if group == service
    ]


async def connect(stack: AsyncExitStack, service: str) -> AsyncConnection:
    base = make_url(os.environ["DATABASE_URL"])
    if base.host != "postgres" or base.database != os.environ["POSTGRES_DB"]:
        raise ValueError("Запустите команду в локальном Compose проекта afty")
    url = base.set(username=f"{service}_svc", password=os.environ[f"{service.upper()}_DB_PASSWORD"])
    engine = create_async_engine(url, hide_parameters=True)
    stack.push_async_callback(engine.dispose)
    return await stack.enter_async_context(engine.begin())


class Participants:
    """Сверяем ID и пол с исходным набором, а не с именем или текстом."""

    def __init__(self, dataset: Dataset, connections: dict[str, AsyncConnection], apply: bool):
        self.db = connections
        self.lock = " FOR SHARE" if apply else ""
        self.profiles = {p.user_id: (p.id, p.gender) for p in dataset.profiles}
        self.matches = {m.id: (m.user_a, m.user_b) for m in dataset.matches}
        self.chats = {c.id: c.match_id for c in dataset.chats}
        self.verified: dict[UUID, bool] = {}

    async def profile(self, user_id: UUID) -> bool:
        if user_id not in self.verified:
            query = text("SELECT id, gender FROM profile.profiles WHERE user_id = :user" + self.lock)
            row = (await self.db["profile"].execute(query, {"user": user_id})).one_or_none()
            self.verified[user_id] = row is not None and tuple(row) == self.profiles.get(user_id)
        return self.verified[user_id]

    async def confirmed(self, service: str, change: Change) -> bool:
        if service == "profile":
            return self.profiles.get(change.actor) == (change.id, change.extra)
        if not isinstance(change.extra, UUID):
            return False
        if service == "matching":
            return await self.profile(change.actor) and await self.profile(change.extra)
        query = text("SELECT match_id FROM chat.chats WHERE id = :chat" + self.lock)
        match = await self.db["chat"].scalar(query, {"chat": change.extra})
        if not match or match != self.chats.get(change.extra):
            return False
        query = text("SELECT user_a, user_b FROM matching.matches WHERE id = :match" + self.lock)
        pair = (await self.db["matching"].execute(query, {"match": match})).one_or_none()
        if pair is None or tuple(pair) != self.matches.get(match) or change.actor not in tuple(pair):
            return False
        return await self.profile(pair.user_a) and await self.profile(pair.user_b)


async def classify(service: str, change: Change, participants: Participants) -> str:
    row = (await participants.db[service].execute(text(SELECT[service]), {"id": change.id})).one_or_none()
    if row is None:
        return MISSING
    if row.actor != change.actor or row.extra != change.extra or (service == "matching" and not row.is_super):
        return UNKNOWN
    if not await participants.confirmed(service, change):
        return UNKNOWN
    if row.value == change.new:
        return DONE
    return READY if row.value == change.old else EDITED


async def invalidate(users: list[UUID]) -> None:
    try:
        async with make_redis(os.environ["REDIS_URL"]) as redis:
            await redis.delete(*(f"profile:card:{user_id}" for user_id in users))
            await redis.incr("profile:candidates:generation")
    except (RedisError, OSError, ValueError, KeyError):
        print("Redis недоступен. Новые описания могут появиться с задержкой.")


async def process(service: str, dataset: Dataset, apply: bool) -> Counter:
    counts = Counter()
    updated = []
    async with AsyncExitStack() as stack:
        # Соединение записи открываем последним, чтобы зафиксировать изменения до снятия блокировок чтения.
        dependencies = {"profile": (), "matching": ("profile",), "chat": ("profile", "matching")}
        connections = {role: await connect(stack, role) for role in (*dependencies[service], service)}
        participants = Participants(dataset, connections, apply)
        for change in changes_for(service):
            state = await classify(service, change, participants)
            counts[state] += 1
            if apply and state == READY:
                result = await connections[service].execute(text(UPDATE[service]), vars(change))
                if result.rowcount == 1:
                    updated.append(change.actor)
                else:
                    counts[READY] -= 1
                    state = await classify(service, change, participants)
                    if state == READY:
                        raise RuntimeError("Конфликт записи. Повторите просмотр")
                    counts[state] += 1
            if state not in (READY, DONE):
                print(f"{service} {change.id} — {state}")
    counts[UPDATED] = len(updated)
    if updated and service == "profile":
        await invalidate(updated)
    return counts


async def run(apply: bool) -> None:
    dataset = build_dataset(datetime(2026, 12, 13, 18, tzinfo=UTC))
    print("Применение" if apply else "Предварительный просмотр")
    completed = []
    for service in SELECT:
        try:
            counts = await process(service, dataset, apply)
        except Exception as exc:
            done = ", ".join(completed) or "нет"
            raise SystemExit(
                f"Сбой в {service} ({type(exc).__name__}). Завершённые группы: {done}. "
                "Перед повторным применением выполните просмотр."
            ) from None
        completed.append(service)
        summary = ", ".join(f"{key} — {counts[key]}" for key in (READY, UPDATED, DONE, MISSING, EDITED, UNKNOWN))
        print(f"{service}: {summary}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Записать только подтверждённые замены")
    asyncio.run(run(parser.parse_args().apply))
