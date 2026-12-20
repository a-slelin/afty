"""Фоновая автоархивация чатов без активности CHAT_ARCHIVE_DAYS дней."""

import asyncio
import logging

from app.config import settings
from app.deps import db, make_chat_service

logger = logging.getLogger(__name__)


async def run_archiver() -> None:
    while True:
        try:
            async with db.sessionmaker() as session:
                await make_chat_service(session).archive_inactive()
        except Exception:
            logger.exception("archiver iteration failed")
        await asyncio.sleep(settings.archive_check_interval_seconds)
