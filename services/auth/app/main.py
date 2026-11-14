from affinity_common.app import create_service_app

from app.api.public import router
from app.deps import close_resources
from app.config import settings


async def on_startup() -> None:
    if len(settings.jwt_secret.encode()) < 32 or settings.jwt_secret.startswith("replace-with-"):
        raise RuntimeError("Set JWT_SECRET in .env to a random secret of at least 32 bytes")


def create_app():
    app = create_service_app(
        name="auth-service",
        prefix="auth",
        description="Регистрация, вход и JWT",
        on_startup=on_startup,
        on_shutdown=close_resources,
    )
    app.include_router(router)
    return app


app = create_app()
