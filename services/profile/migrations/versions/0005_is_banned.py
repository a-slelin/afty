"""Бан администратором: profiles.is_banned

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-07
"""
from collections.abc import Sequence

import sqlalchemy as sa
from affinity_common.demo import build_dataset, seed_enabled
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "profiles",
        sa.Column("is_banned", sa.Boolean(), server_default="false", nullable=False),
        schema="profile",
    )
    if seed_enabled():
        # Забаненный демо-пользователь раньше был просто скрыт — переводим на новый флаг
        banned = [p.user_id for p in build_dataset().profiles if p.is_banned]
        profiles = sa.table(
            "profiles", sa.column("user_id", sa.Uuid), sa.column("is_hidden", sa.Boolean),
            sa.column("is_banned", sa.Boolean), schema="profile",
        )
        op.get_bind().execute(
            sa.update(profiles).where(profiles.c.user_id.in_(banned)).values(is_banned=True, is_hidden=False)
        )


def downgrade() -> None:
    op.drop_column("profiles", "is_banned", schema="profile")
