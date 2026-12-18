"""Состояние просмотра входящих лайков."""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("likes", sa.Column("seen_at", sa.DateTime(timezone=True)), schema="matching")
    op.execute("UPDATE matching.likes SET seen_at = CURRENT_TIMESTAMP WHERE seen_at IS NULL")


def downgrade() -> None:
    op.drop_column("likes", "seen_at", schema="matching")
