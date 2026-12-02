"""Демо-пользователи (SEED_DEMO_DATA)

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-07
"""
from collections.abc import Sequence

import bcrypt
import sqlalchemy as sa
from affinity_common.demo import PASSWORD, build_dataset, seed_enabled
from affinity_common.demo.sql import insert_ignore
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

users = sa.table(
    "users",
    sa.column("id", sa.Uuid),
    sa.column("email", sa.String),
    sa.column("password_hash", sa.String),
    sa.column("role", sa.String),
    sa.column("is_active", sa.Boolean),
    sa.column("consent_at", sa.DateTime(timezone=True)),
    sa.column("created_at", sa.DateTime(timezone=True)),
    schema="auth",
)


def upgrade() -> None:
    if not seed_enabled():
        return
    ds = build_dataset()
    # у всех демо-пользователей один пароль — хэшируем один раз
    password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt()).decode()
    insert_ignore(users, [
        {
            "id": u.id,
            "email": u.email,
            "password_hash": password_hash,
            "role": u.role,
            "is_active": u.is_active,
            "consent_at": u.created_at,
            "created_at": u.created_at,
        }
        for u in ds.users
    ])


def downgrade() -> None:
    ids = build_dataset().user_ids
    op.get_bind().execute(sa.delete(users).where(users.c.id.in_(ids)))
