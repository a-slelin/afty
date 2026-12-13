import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime

from affinity_common.app import create_service_app

from app.api import admin, internal, public
from app.deps import close_resources, db, get_cleaner, guard, redis
from app.services.auth import AuthService
from app.config import settings

logger = logging.getLogger(__name__)
_expiry_task: asyncio.Task | None = None


async def release_expired_blocks() -> None:
    while True:
        try:
            async with db.sessionmaker() as session:
                service = AuthService(session, redis, settings, guard.codec, get_cleaner())
                for user_id in await service.users.expired_blocks(datetime.now(UTC)):
                    try:
                        await service.release_expired_block(user_id)
                    except Exception:
                        await session.rollback()
                        logger.exception("failed to unblock user %s", user_id)
        except Exception:
            logger.exception("failed to check expired blocks")
        await asyncio.sleep(15)


async def on_shutdown() -> None:
    if _expiry_task:
        _expiry_task.cancel()
        with suppress(asyncio.CancelledError):
            await _expiry_task
    await close_resources()


async def on_startup() -> None:
    global _expiry_task
    if len(settings.jwt_secret.encode()) < 32 or settings.jwt_secret.startswith("replace-with-"):
        raise RuntimeError("Set JWT_SECRET in .env to a random secret of at least 32 bytes")

    if len(settings.internal_token.encode()) < 32 or settings.internal_token.startswith(("replace-with-", "change-me")):
        raise RuntimeError("Set INTERNAL_TOKEN in .env to a random secret of at least 32 bytes")

    if bool(settings.admin_email) != bool(settings.admin_password):
        raise RuntimeError("Set both ADMIN_EMAIL and ADMIN_PASSWORD")
    if settings.admin_email and settings.admin_password:
        if not 12 <= len(settings.admin_password.encode()) <= 72 or settings.admin_password.startswith(("change-me", "replace-with-")):
            raise RuntimeError("Set a strong ADMIN_PASSWORD (12–72 bytes)")
        async with db.sessionmaker() as session:
            service = AuthService(session, redis, settings, guard.codec, get_cleaner())
            await service.ensure_admin(settings.admin_email.strip().lower(), settings.admin_password)
    _expiry_task = asyncio.create_task(release_expired_blocks())


def create_app():
    app = create_service_app(
        name="auth-service",
        prefix="auth",
        description="Регистрация, вход и JWT",
        on_startup=on_startup,
        on_shutdown=on_shutdown,
    )
    app.include_router(public.router)
    app.include_router(admin.router)
    app.include_router(admin.debug_router)
    app.include_router(internal.router)
    return app


app = create_app()
