import asyncio
import contextlib

from affinity_common.app import create_service_app

from app.api import admin, internal, public
from app.config import settings
from app.deps import close_resources
from app.ws import handler
from app.workers.archiver import run_archiver

_background: list[asyncio.Task] = []


async def on_startup() -> None:
    if len(settings.jwt_secret.encode()) < 32 or settings.jwt_secret.startswith("replace-with-"):
        raise RuntimeError("Set JWT_SECRET in .env to a random secret of at least 32 bytes")
    if len(settings.internal_token.encode()) < 32 or settings.internal_token.startswith("replace-with-"):
        raise RuntimeError("Set INTERNAL_TOKEN in .env to a random secret of at least 32 bytes")

    _background.append(asyncio.create_task(run_archiver()))


async def on_shutdown() -> None:
    for task in _background:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    _background.clear()
    await close_resources()


def create_app():
    app = create_service_app(
        name="chat-service",
        prefix="chat",
        description="Чаты, сообщения, WebSocket и статусы активности",
        on_startup=on_startup,
        on_shutdown=on_shutdown,
    )
    app.include_router(public.router)
    app.include_router(admin.router)
    app.include_router(admin.debug_router)
    app.include_router(internal.router)
    app.include_router(handler.router)
    return app


app = create_app()
