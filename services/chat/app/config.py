from affinity_common.config import CommonSettings


class Settings(CommonSettings):
    # Автоархивация: чат без сообщений n дней переводится в 'archived'
    chat_archive_days: int = 7
    archive_check_interval_seconds: int = 3600

    message_max_length: int = 2000
    # Rate limiting отправки сообщений
    message_rate_limit: int = 30
    message_rate_window_seconds: int = 60
    # TTL флага «печатает…»
    typing_ttl_seconds: int = 5


settings = Settings()
