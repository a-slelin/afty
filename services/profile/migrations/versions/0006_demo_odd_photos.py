"""Демо-фото нестандартных размеров (JPEG): вытянутые вверх/вбок, панорамы, минимальный размер

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-07
"""
import os
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from affinity_common.demo import build_dataset, seed_enabled
from affinity_common.demo.raster import photo_jpeg
from affinity_common.demo.sql import insert_ignore
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

photos = sa.table(
    "photos", sa.column("id", sa.Uuid), sa.column("profile_id", sa.Uuid), sa.column("url", sa.String),
    sa.column("position", sa.SmallInteger), schema="profile",
)
profiles = sa.table("profiles", sa.column("id", sa.Uuid), schema="profile")


def upgrade() -> None:
    if not seed_enabled():
        return
    ds = build_dataset()
    raster = ds.raster_photos
    # анкеты могли быть удалены вместе с аккаунтом — добавляем фото только существующим
    existing = set(op.get_bind().scalars(
        sa.select(profiles.c.id).where(profiles.c.id.in_({r.profile_id for r in raster}))
    ))
    media_root = Path(os.getenv("MEDIA_ROOT", "/data/media"))
    media_root.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in raster:
        if r.profile_id not in existing:
            continue
        (media_root / r.filename).write_bytes(photo_jpeg(r.filename, r.width, r.height))
        rows.append({"id": r.id, "profile_id": r.profile_id, "url": r.url, "position": r.position})
    insert_ignore(photos, rows)
    user_ids = [p.user_id for p in ds.profiles if p.id in existing]
    _drop_card_cache(user_ids)


def _drop_card_cache(user_ids: list) -> None:
    """Карточки анкет кэшируются в Redis на 5 минут — сбрасываем, чтобы новые фото были видны сразу."""
    try:
        import redis

        client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_timeout=3)
        if user_ids:
            client.delete(*[f"profile:card:{u}" for u in user_ids])
        for key in client.scan_iter("profile:candidates:*"):
            client.delete(key)
    except Exception as exc:  # noqa: BLE001
        print(f"profile cache not cleared: {exc}")


def downgrade() -> None:
    raster = build_dataset().raster_photos
    op.get_bind().execute(sa.delete(photos).where(photos.c.id.in_([r.id for r in raster])))
    media_root = Path(os.getenv("MEDIA_ROOT", "/data/media"))
    for r in raster:
        (media_root / r.filename).unlink(missing_ok=True)
