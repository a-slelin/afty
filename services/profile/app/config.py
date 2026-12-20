from affinity_common.config import CommonSettings


class Settings(CommonSettings):
    media_root: str = "/data/media"
    # Префикс URL, по которому шлюз раздаёт загруженные фото
    media_url_prefix: str = "/media"
    max_photo_size_bytes: int = 5 * 1024 * 1024
    max_photos: int = 3
    # Минимальный размер фото в пикселях
    min_photo_width: int = 540
    min_photo_height: int = 540

    # Кэш анкеты по id и кэш списка кандидатов ленты (инвалидация при редактировании)
    card_cache_ttl_seconds: int = 300
    candidates_cache_ttl_seconds: int = 60
    max_candidates: int = 500


settings = Settings()
