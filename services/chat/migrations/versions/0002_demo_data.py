"""Демо-чаты, сообщения, жалобы и статусы «был в сети» (SEED_DEMO_DATA)

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-07
"""
import os
from collections.abc import Sequence

import sqlalchemy as sa
from affinity_common.demo import build_dataset, seed_enabled
from affinity_common.demo.sql import insert_ignore
from affinity_common.presence import last_seen_key
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "chat"
TS = sa.DateTime(timezone=True)

chats = sa.table(
    "chats", sa.column("id", sa.Uuid), sa.column("match_id", sa.Uuid), sa.column("status", sa.String),
    sa.column("last_message_at", TS), sa.column("created_at", TS), schema=SCHEMA,
)
messages = sa.table(
    "messages", sa.column("id", sa.Uuid), sa.column("chat_id", sa.Uuid), sa.column("sender_id", sa.Uuid),
    sa.column("text", sa.Text), sa.column("sent_at", TS), schema=SCHEMA,
)
reports = sa.table(
    "reports", sa.column("id", sa.Uuid), sa.column("reporter_id", sa.Uuid), sa.column("target_id", sa.Uuid),
    sa.column("reason", sa.Text), sa.column("status", sa.String), sa.column("created_at", TS), schema=SCHEMA,
)


def upgrade() -> None:
    if not seed_enabled():
        return
    ds = build_dataset()
    insert_ignore(chats, [
        {"id": c.id, "match_id": c.match_id, "status": c.status, "last_message_at": c.last_message_at,
         "created_at": c.created_at}
        for c in ds.chats
    ])
    insert_ignore(messages, [
        {"id": m.id, "chat_id": m.chat_id, "sender_id": m.sender_id, "text": m.text, "sent_at": m.sent_at}
        for m in ds.messages
    ])
    insert_ignore(reports, [
        {"id": r.id, "reporter_id": r.reporter_id, "target_id": r.target_id, "reason": r.reason,
         "status": r.status, "created_at": r.created_at}
        for r in ds.reports
    ])
    _seed_presence(ds.presence)


def _seed_presence(presence: dict) -> None:
    """«Был в сети» хранится в Redis — заполняем, если он доступен (не критично для миграции)."""
    try:
        import redis

        client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_timeout=3)
        ttl = int(os.getenv("PRESENCE_TTL_SECONDS", str(60 * 60 * 24 * 30)))
        with client.pipeline() as pipe:
            for user_id, at in presence.items():
                pipe.set(last_seen_key(str(user_id)), int(at.timestamp()), ex=ttl)
            pipe.execute()
    except Exception as exc:  # noqa: BLE001
        print(f"demo presence skipped: {exc}")


def downgrade() -> None:
    ds = build_dataset()
    bind = op.get_bind()
    bind.execute(sa.delete(chats).where(chats.c.id.in_([c.id for c in ds.chats])))  # сообщения — каскадом
    bind.execute(sa.delete(reports).where(reports.c.id.in_([r.id for r in ds.reports])))
