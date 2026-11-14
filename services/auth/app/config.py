from affinity_common.config import CommonSettings


class Settings(CommonSettings):
    refresh_token_ttl_seconds: int = 30 * 24 * 60 * 60
    login_rate_limit: int = 5
    login_rate_window_seconds: int = 300
    debug_scope_enabled: bool = False


settings = Settings()
