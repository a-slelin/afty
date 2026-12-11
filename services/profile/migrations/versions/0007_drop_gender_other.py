"""Пол «другой» убран: предпочтение 'other' -> 'any', демо-анкеты получают пол из набора

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-12
"""
from collections.abc import Sequence

import sqlalchemy as sa
from affinity_common.demo import build_dataset, seed_enabled
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE profile.preferences SET gender = 'any' WHERE gender NOT IN ('male', 'female', 'any')")
    if seed_enabled():
        profiles = sa.table(
            "profiles", sa.column("user_id", sa.Uuid), sa.column("gender", sa.String), schema="profile"
        )
        bind = op.get_bind()
        stale = set(bind.scalars(sa.select(profiles.c.user_id).where(profiles.c.gender.not_in(["male", "female"]))))
        for p in build_dataset().profiles:
            if p.user_id in stale:
                bind.execute(sa.update(profiles).where(profiles.c.user_id == p.user_id).values(gender=p.gender))
    # Анкеты настоящих пользователей не трогаем: пол за человека не выбираем.
    # Такая анкета показывается с пометкой «пол не указан», пока владелец не выберет его в форме.


def downgrade() -> None:
    pass
