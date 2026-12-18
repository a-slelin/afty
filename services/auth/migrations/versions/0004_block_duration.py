"""Срок административной блокировки. У прежних блокировок срока нет."""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("blocked_until", sa.DateTime(timezone=True)), schema="auth")
    op.create_index("ix_auth_users_blocked_until", "users", ["blocked_until"], schema="auth")


def downgrade() -> None:
    op.drop_column("users", "blocked_until", schema="auth")
