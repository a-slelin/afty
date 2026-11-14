"""«Что ищу»: profiles.looking_for

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-04
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "profiles",
        sa.Column("looking_for", sa.ARRAY(sa.String(length=32)), server_default="{}", nullable=False),
        schema="profile",
    )


def downgrade() -> None:
    op.drop_column("profiles", "looking_for", schema="profile")
