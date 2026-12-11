from affinity_common.config import CommonSettings


class Settings(CommonSettings):
    refresh_token_ttl_seconds: int = 30 * 24 * 60 * 60

    # Rate limiting входа: не более N попыток за окно
    login_rate_limit: int = 5
    login_rate_window_seconds: int = 300

    # Администратор создаётся при старте, если задан
    admin_email: str | None = None
    admin_password: str | None = None
    # Выдавать ли администратору scope 'debug' (служебные/debug-эндпоинты)
    debug_scope_enabled: bool = False


settings = Settings()
