"""5-балльная шкала ответов теста: прежнее «да» (1) становится 4

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-04
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE profile.compatibility_answers SET answer = 4 WHERE answer = 1")


def downgrade() -> None:
    op.execute("UPDATE profile.compatibility_answers SET answer = CASE WHEN answer >= 3 THEN 1 ELSE 0 END")
