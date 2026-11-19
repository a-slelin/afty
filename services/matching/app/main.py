from affinity_common.app import create_service_app


def create_app():
    return create_service_app(
        name="matching-service",
        prefix="matching",
        description="Лента, лайки и супер-лайки, мэтчи, совместимость, блокировки, дневные лимиты",
    )


app = create_app()
