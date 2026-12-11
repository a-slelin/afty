"""Демо-лайки, супер-лайки, пропуски, блокировки, мэтчи (SEED_DEMO_DATA)

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-07
"""
from collections.abc import Sequence

import sqlalchemy as sa
from affinity_common.demo import build_dataset, seed_enabled
from affinity_common.demo.sql import insert_ignore
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "matching"
TS = sa.DateTime(timezone=True)

likes = sa.table(
    "likes", sa.column("id", sa.Uuid), sa.column("from_user", sa.Uuid), sa.column("to_user", sa.Uuid),
    sa.column("is_super", sa.Boolean), sa.column("message", sa.Text), sa.column("created_at", TS), schema=SCHEMA,
)
matches = sa.table(
    "matches", sa.column("id", sa.Uuid), sa.column("user_a", sa.Uuid), sa.column("user_b", sa.Uuid),
    sa.column("compatibility", sa.SmallInteger), sa.column("created_at", TS), schema=SCHEMA,
)
skips = sa.table(
    "skips", sa.column("from_user", sa.Uuid), sa.column("to_user", sa.Uuid), sa.column("created_at", TS),
    schema=SCHEMA,
)
blocks = sa.table(
    "blocks", sa.column("blocker_id", sa.Uuid), sa.column("blocked_id", sa.Uuid), sa.column("created_at", TS),
    schema=SCHEMA,
)


def upgrade() -> None:
    if not seed_enabled():
        return
    ds = build_dataset()
    insert_ignore(likes, [
        {"id": lk.id, "from_user": lk.from_user, "to_user": lk.to_user, "is_super": lk.is_super,
         "message": lk.message, "created_at": lk.created_at}
        for lk in ds.likes
    ])
    insert_ignore(matches, [
        {"id": m.id, "user_a": m.user_a, "user_b": m.user_b, "compatibility": m.compatibility,
         "created_at": m.created_at}
        for m in ds.matches
    ])
    insert_ignore(skips, [{"from_user": s.from_user, "to_user": s.to_user, "created_at": s.created_at} for s in ds.skips])
    insert_ignore(blocks, [
        {"blocker_id": b.blocker_id, "blocked_id": b.blocked_id, "created_at": b.created_at} for b in ds.blocks
    ])


def downgrade() -> None:
    ids = build_dataset().user_ids
    bind = op.get_bind()
    bind.execute(sa.delete(likes).where(likes.c.from_user.in_(ids) | likes.c.to_user.in_(ids)))
    bind.execute(sa.delete(matches).where(matches.c.user_a.in_(ids) | matches.c.user_b.in_(ids)))
    bind.execute(sa.delete(skips).where(skips.c.from_user.in_(ids) | skips.c.to_user.in_(ids)))
    bind.execute(sa.delete(blocks).where(blocks.c.blocker_id.in_(ids) | blocks.c.blocked_id.in_(ids)))
