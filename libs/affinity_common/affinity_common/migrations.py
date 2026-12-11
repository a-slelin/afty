"""Единый запуск Alembic-миграций для всех сервисов (async, своя схема, своя version_table)."""

import asyncio

from alembic import context
from sqlalchemy import MetaData, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool


def run_migrations(metadata: MetaData, schema: str, url: str) -> None:
    def include_name(name: str | None, type_: str, _parent: dict) -> bool:
        return type_ != "schema" or name == schema

    options = dict(
        target_metadata=metadata,
        version_table_schema=schema,
        include_schemas=True,
        include_name=include_name,
        compare_type=True,
    )

    if context.is_offline_mode():
        context.configure(url=url, literal_binds=True, **options)
        with context.begin_transaction():
            context.run_migrations()
        return

    def do_run(connection: Connection) -> None:
        context.configure(connection=connection, **options)
        with context.begin_transaction():
            context.run_migrations()

    async def run_online() -> None:
        engine = create_async_engine(url, poolclass=NullPool)
        async with engine.connect() as connection:
            # Схему обычно создаёт init-скрипт Postgres; создаём сами, только если её нет
            exists = await connection.scalar(
                text("SELECT 1 FROM pg_namespace WHERE nspname = :schema"), {"schema": schema}
            )
            if not exists:
                await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            await connection.commit()
            await connection.run_sync(do_run)
            await connection.commit()
        await engine.dispose()

    asyncio.run(run_online())
