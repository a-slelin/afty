from affinity_common.app import create_service_app

from app.api.public import router
from app.deps import db


def create_app():
    app = create_service_app(
        name="auth-service",
        prefix="auth",
        description="Сервис авторизации",
        on_shutdown=db.dispose,
    )
    app.include_router(router)
    return app


app = create_app()
