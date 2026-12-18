from affinity_common.app import create_service_app

from app.api import debug, internal, public
from app.config import settings
from app.deps import close_resources


async def on_startup() -> None:
    if len(settings.jwt_secret.encode()) < 32 or settings.jwt_secret.startswith("replace-with-"):
        raise RuntimeError("Set JWT_SECRET in .env to a random secret of at least 32 bytes")
    if len(settings.internal_token.encode()) < 32 or settings.internal_token.startswith("replace-with-"):
        raise RuntimeError("Set INTERNAL_TOKEN in .env to a random secret of at least 32 bytes")


def create_app():
    app = create_service_app(
        name="matching-service",
        prefix="matching",
        description="Лента, лайки и супер-лайки, мэтчи, совместимость, блокировки, дневные лимиты",
        on_startup=on_startup,
        on_shutdown=close_resources,
    )
    app.include_router(public.router)
    app.include_router(debug.router)
    app.include_router(internal.router)
    return app


app = create_app()
