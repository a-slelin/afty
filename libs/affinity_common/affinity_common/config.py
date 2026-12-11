from pydantic_settings import BaseSettings, SettingsConfigDict


class CommonSettings(BaseSettings):
    """Настройки, общие для всех сервисов. Читаются из переменных окружения (.env)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://affinity:affinity@localhost:5432/affinity"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = 15 * 60

    # Общий секрет для межсервисных вызовов /internal/*
    internal_token: str = "change-me-internal"
    internal_timeout_seconds: float = 5.0

    auth_service_url: str = "http://auth:8000"
    profile_service_url: str = "http://profile:8000"
    matching_service_url: str = "http://matching:8000"
    chat_service_url: str = "http://chat:8000"

    # Часовой пояс для «сегодня / вчера» и суточных лимитов
    app_timezone: str = "Europe/Moscow"

    # TTL метки «был в сети»
    presence_ttl_seconds: int = 60 * 60 * 24 * 30
