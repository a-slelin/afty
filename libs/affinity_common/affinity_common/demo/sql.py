"""Помощники для миграций с демо-данными."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert


def insert_ignore(table: sa.TableClause, rows: list[dict], chunk: int = 500) -> None:
    """INSERT ... ON CONFLICT DO NOTHING пачками — миграция не падает на уже существующих данных."""
    bind = op.get_bind()
    for start in range(0, len(rows), chunk):
        part = rows[start : start + chunk]
        if part:
            bind.execute(insert(table).values(part).on_conflict_do_nothing())
