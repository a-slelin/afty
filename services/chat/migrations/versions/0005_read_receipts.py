"""Граница прочтения сообщений участником диалога."""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "read_receipts",
        sa.Column("chat_id", sa.Uuid(), sa.ForeignKey("chat.chats.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_read_message_id", sa.Uuid(), nullable=False),
        schema="chat",
    )
    # Историческая граница для существующих чатов. Нулевой UUID — служебная
    # запись, не аккаунт; применяется только до первого личного прочтения.
    op.execute("""
        INSERT INTO chat.read_receipts (chat_id, user_id, last_read_at, last_read_message_id)
        SELECT DISTINCT ON (chat_id) chat_id, '00000000-0000-0000-0000-000000000000'::uuid, sent_at, id
        FROM chat.messages ORDER BY chat_id, sent_at DESC, id DESC
    """)


def downgrade() -> None:
    op.drop_table("read_receipts", schema="chat")
