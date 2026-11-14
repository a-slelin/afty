from affinity_common.app import create_service_app


def create_app():
    return create_service_app(
        name="profile-service",
        prefix="profiles",
        description="Анкеты, фото, интересы, предпочтения, тест совместимости",
    )


app = create_app()
