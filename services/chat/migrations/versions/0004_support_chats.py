"""Диалоги поддержки и личная граница удалённой переписки."""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("chats", "match_id", nullable=True, schema="chat")
    op.add_column("chats", sa.Column("support_user_id", sa.Uuid()), schema="chat")
    op.create_unique_constraint("uq_chats_support_user", "chats", ["support_user_id"], schema="chat")
    op.create_check_constraint("ck_chat_kind", "chats", "(match_id IS NULL) <> (support_user_id IS NULL)", schema="chat")
    op.create_table(
        "cleared_chats",
        sa.Column("chat_id", sa.Uuid(), sa.ForeignKey("chat.chats.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=False),
        schema="chat",
    )


def downgrade() -> None:
    op.drop_table("cleared_chats", schema="chat")
    op.execute("DELETE FROM chat.chats WHERE match_id IS NULL")
    op.drop_constraint("ck_chat_kind", "chats", schema="chat")
    op.drop_column("chats", "support_user_id", schema="chat")
    op.alter_column("chats", "match_id", nullable=False, schema="chat")
