from affinity_common.config import CommonSettings


class Settings(CommonSettings):
    # Дневные лимиты (сбрасываются в полночь по APP_TIMEZONE)
    daily_like_limit: int = 20
    daily_super_like_limit: int = 1
    super_like_message_max_length: int = 500
    # Сообщение-заглушка, если супер-лайк отправлен без текста
    super_like_default_message: str = "Привет! Мне очень понравилась твоя анкета ✨"
    # Пропущенная анкета снова появляется в ленте через n дней
    skip_hide_days: int = 7


settings = Settings()
