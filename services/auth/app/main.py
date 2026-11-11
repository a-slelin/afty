from affinity_common.app import create_service_app


def create_app():
    return create_service_app(
        name="auth-service",
        prefix="auth",
        description="Сервис авторизации",
    )


app = create_app()
