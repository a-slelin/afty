"""Демо-анкеты, фото, интересы, предпочтения, ответы теста (SEED_DEMO_DATA)

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-07
"""
import os
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from affinity_common.demo import build_dataset, seed_enabled
from affinity_common.demo.avatars import avatar_svg
from affinity_common.demo.sql import insert_ignore
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "profile"

profiles = sa.table(
    "profiles",
    sa.column("id", sa.Uuid), sa.column("user_id", sa.Uuid), sa.column("display_name", sa.String),
    sa.column("birth_date", sa.Date), sa.column("gender", sa.String), sa.column("city", sa.String),
    sa.column("bio", sa.Text), sa.column("is_hidden", sa.Boolean),
    sa.column("looking_for", sa.ARRAY(sa.String)), sa.column("created_at", sa.DateTime(timezone=True)),
    schema=SCHEMA,
)
photos = sa.table(
    "photos", sa.column("id", sa.Uuid), sa.column("profile_id", sa.Uuid), sa.column("url", sa.String),
    sa.column("position", sa.SmallInteger), schema=SCHEMA,
)
interests = sa.table("interests", sa.column("id", sa.Integer), sa.column("name", sa.String), schema=SCHEMA)
profile_interests = sa.table(
    "profile_interests", sa.column("profile_id", sa.Uuid), sa.column("interest_id", sa.Integer), schema=SCHEMA,
)
preferences = sa.table(
    "preferences", sa.column("profile_id", sa.Uuid), sa.column("min_age", sa.SmallInteger),
    sa.column("max_age", sa.SmallInteger), sa.column("gender", sa.String), sa.column("city", sa.String),
    schema=SCHEMA,
)
answers = sa.table(
    "compatibility_answers", sa.column("profile_id", sa.Uuid), sa.column("question_id", sa.SmallInteger),
    sa.column("answer", sa.SmallInteger), schema=SCHEMA,
)


def upgrade() -> None:
    if not seed_enabled():
        return
    ds = build_dataset()

    insert_ignore(profiles, [
        {
            "id": p.id, "user_id": p.user_id, "display_name": p.display_name, "birth_date": p.birth_date,
            "gender": p.gender, "city": p.city, "bio": p.bio, "is_hidden": p.is_hidden,
            "looking_for": p.looking_for, "created_at": p.created_at,
        }
        for p in ds.profiles
    ])
    insert_ignore(preferences, [
        {"profile_id": p.id, "min_age": p.pref_min, "max_age": p.pref_max, "gender": p.pref_gender,
         "city": p.pref_city}
        for p in ds.profiles
    ])
    insert_ignore(answers, [
        {"profile_id": p.id, "question_id": q, "answer": a}
        for p in ds.profiles if p.answers for q, a in p.answers.items()
    ])

    names = sorted({name for p in ds.profiles for name in p.interests})
    insert_ignore(interests, [{"name": n} for n in names])
    bind = op.get_bind()
    interest_ids = dict(bind.execute(sa.select(interests.c.name, interests.c.id).where(interests.c.name.in_(names))).all())
    insert_ignore(profile_interests, [
        {"profile_id": p.id, "interest_id": interest_ids[name]} for p in ds.profiles for name in p.interests
    ])

    # Фото: SVG-файлы в общий том с медиа (его раздаёт шлюз по /media/)
    media_root = Path(os.getenv("MEDIA_ROOT", "/data/media"))
    media_root.mkdir(parents=True, exist_ok=True)
    rows = []
    for p in ds.profiles:
        for photo in p.photos:
            (media_root / photo.filename).write_text(avatar_svg(photo.name, photo.variant), encoding="utf-8")
            rows.append({"id": photo.id, "profile_id": p.id, "url": photo.url, "position": photo.position})
    insert_ignore(photos, rows)


def downgrade() -> None:
    ds = build_dataset()
    # фото, интересы, предпочтения и ответы удаляются каскадом
    op.get_bind().execute(sa.delete(profiles).where(profiles.c.id.in_([p.id for p in ds.profiles])))
    media_root = Path(os.getenv("MEDIA_ROOT", "/data/media"))
    for p in ds.profiles:
        for photo in p.photos:
            (media_root / photo.filename).unlink(missing_ok=True)
