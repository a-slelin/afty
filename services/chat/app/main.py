from affinity_common.app import create_service_app


def create_app():
    return create_service_app(
        name="chat-service",
        prefix="chat",
        description="Чаты и сообщения",
    )


app = create_app()
