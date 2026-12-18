"""Заменяем только старые демо-SVG на JPEG, не меняя схему и пользовательские фото."""
import os
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from affinity_common.demo import build_dataset
from affinity_common.demo.avatars import avatar_jpeg, avatar_svg

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

photos = sa.table("photos", sa.column("id", sa.Uuid()), sa.column("url", sa.String()), schema="profile")


def _replace(to_jpeg: bool) -> None:
    bind = op.get_bind()
    root = Path(os.getenv("MEDIA_ROOT", "/data/media"))
    root.mkdir(parents=True, exist_ok=True)
    for profile in build_dataset().profiles:
        for photo in profile.photos:
            stem = f"seed_{photo.id.hex}"
            source = f"/media/{stem}.{'svg' if to_jpeg else 'jpg'}"
            target = f"/media/{stem}.{'jpg' if to_jpeg else 'svg'}"
            row = bind.scalar(sa.select(photos.c.id).where(photos.c.id == photo.id, photos.c.url == source))
            if row is None:
                continue
            path = root / target.rsplit("/", 1)[-1]
            # Сначала атомарно создаём файл, потом меняем ссылку в транзакции.
            tmp = path.with_suffix(path.suffix + ".tmp")
            if to_jpeg:
                tmp.write_bytes(avatar_jpeg(photo.name, photo.variant))
            else:
                tmp.write_text(avatar_svg(photo.name, photo.variant), encoding="utf-8")
            tmp.replace(path)
            bind.execute(sa.update(photos).where(photos.c.id == row, photos.c.url == source).values(url=target))
    # Исходные файлы оставляем для кэшированных карточек и безопасного отката.
    try:
        import redis
        client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_timeout=3)
        for key in client.scan_iter("profile:card:*"):
            client.delete(key)
        client.close()
    except Exception as exc:
        print(f"profile cache not cleared: {exc}")


def upgrade() -> None:
    _replace(True)


def downgrade() -> None:
    _replace(False)
