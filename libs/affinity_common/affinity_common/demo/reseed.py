"""Повторная заливка демо-данных в работающий стенд.

Миграции наполняют базу один раз, при первом запуске. Дальше демо-данные «стареют»: чаты уходят в архив,
лайки и супер-лайки расходуются при ручных проверках, удалённые аккаунты не возвращаются. Эта команда
возвращает набор в исходное состояние со свежими датами:

    docker compose exec profile python -m affinity_common.demo.reseed

Что происходит:
  * всё, что связано с демо-пользователями (анкеты, фото, лайки, мэтчи, чаты, жалобы, блокировки), удаляется
    и создаётся заново — в том числе аккаунты, удалённые или заблокированные во время проверок;
  * пароль демо-аккаунтов снова demo12345, дневные лимиты и счётчики попыток входа сброшены;
  * пользователи, зарегистрированные вручную, и администратор не затрагиваются (кроме их лайков, мэтчей
    и переписки с демо-пользователями — эти связи удаляются вместе с демо-данными).

Запускается в контейнере profile: у него смонтирован том с фото. К схемам остальных сервисов команда
подключается под их ролями — пароли берутся из тех же переменных .env (AUTH_DB_PASSWORD и т. д.).
Флаг --clear только удаляет демо-данные, ничего не создавая.
"""

import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.ext.asyncio import create_async_engine

from affinity_common.demo import PASSWORD, Dataset, build_dataset
from affinity_common.demo.avatars import avatar_jpeg
from affinity_common.presence import last_seen_key

# bcrypt-хеш общего пароля демо-аккаунтов (PASSWORD). Пароль публичный, поэтому хеш можно хранить в коде —
# так команде не нужен bcrypt в образе profile-service.
PASSWORD_HASH = "$2b$12$BRkz.sxBfXycvcZlLg6km.O9WvW1HedOEmnSol/7yGll4YS9S4Z7W"

TS = sa.DateTime(timezone=True)

users = sa.table(
    "users", sa.column("id", sa.Uuid), sa.column("email", sa.String), sa.column("password_hash", sa.String),
    sa.column("role", sa.String), sa.column("is_active", sa.Boolean), sa.column("consent_at", TS),
    sa.column("created_at", TS), schema="auth",
)
profiles = sa.table(
    "profiles", sa.column("id", sa.Uuid), sa.column("user_id", sa.Uuid), sa.column("display_name", sa.String),
    sa.column("birth_date", sa.Date), sa.column("gender", sa.String), sa.column("city", sa.String),
    sa.column("bio", sa.Text), sa.column("is_hidden", sa.Boolean), sa.column("is_banned", sa.Boolean),
    sa.column("looking_for", sa.ARRAY(sa.String)), sa.column("created_at", TS), schema="profile",
)
photos = sa.table(
    "photos", sa.column("id", sa.Uuid), sa.column("profile_id", sa.Uuid), sa.column("url", sa.String),
    sa.column("position", sa.SmallInteger), schema="profile",
)
interests = sa.table("interests", sa.column("id", sa.Integer), sa.column("name", sa.String), schema="profile")
profile_interests = sa.table(
    "profile_interests", sa.column("profile_id", sa.Uuid), sa.column("interest_id", sa.Integer), schema="profile",
)
preferences = sa.table(
    "preferences", sa.column("profile_id", sa.Uuid), sa.column("min_age", sa.SmallInteger),
    sa.column("max_age", sa.SmallInteger), sa.column("gender", sa.String), sa.column("city", sa.String),
    schema="profile",
)
answers = sa.table(
    "compatibility_answers", sa.column("profile_id", sa.Uuid), sa.column("question_id", sa.SmallInteger),
    sa.column("answer", sa.SmallInteger), schema="profile",
)
likes = sa.table(
    "likes", sa.column("id", sa.Uuid), sa.column("from_user", sa.Uuid), sa.column("to_user", sa.Uuid),
    sa.column("is_super", sa.Boolean), sa.column("message", sa.Text), sa.column("created_at", TS), schema="matching",
)
matches = sa.table(
    "matches", sa.column("id", sa.Uuid), sa.column("user_a", sa.Uuid), sa.column("user_b", sa.Uuid),
    sa.column("compatibility", sa.SmallInteger), sa.column("created_at", TS), schema="matching",
)
skips = sa.table(
    "skips", sa.column("from_user", sa.Uuid), sa.column("to_user", sa.Uuid), sa.column("created_at", TS),
    schema="matching",
)
blocks = sa.table(
    "blocks", sa.column("blocker_id", sa.Uuid), sa.column("blocked_id", sa.Uuid), sa.column("created_at", TS),
    schema="matching",
)
chats = sa.table(
    "chats", sa.column("id", sa.Uuid), sa.column("match_id", sa.Uuid), sa.column("status", sa.String),
    sa.column("last_message_at", TS), sa.column("created_at", TS), schema="chat",
)
messages = sa.table(
    "messages", sa.column("id", sa.Uuid), sa.column("chat_id", sa.Uuid), sa.column("sender_id", sa.Uuid),
    sa.column("text", sa.Text), sa.column("sent_at", TS), schema="chat",
)
reports = sa.table(
    "reports", sa.column("id", sa.Uuid), sa.column("reporter_id", sa.Uuid), sa.column("target_id", sa.Uuid),
    sa.column("reason", sa.Text), sa.column("status", sa.String), sa.column("created_at", TS), schema="chat",
)


def _insert(bind: Connection, table: sa.TableClause, rows: list[dict], chunk: int = 500) -> None:
    for start in range(0, len(rows), chunk):
        part = rows[start : start + chunk]
        if part:
            bind.execute(insert(table).values(part).on_conflict_do_nothing())


def _media_root() -> Path:
    return Path(os.getenv("MEDIA_ROOT", "/data/media"))


def _unlink_media(urls: list[str]) -> None:
    root = _media_root()
    for url in urls:
        name = url.rsplit("/", 1)[-1]
        if name:
            (root / name).unlink(missing_ok=True)


# ---------- auth ----------

def reseed_auth(bind: Connection, ds: Dataset, clear_only: bool) -> str:
    # refresh-токены удаляются каскадом вместе с пользователем
    bind.execute(sa.delete(users).where(users.c.id.in_(ds.user_ids)))
    # email мог быть занят заново зарегистрированным аккаунтом — демо-логины должны оставаться рабочими
    bind.execute(sa.delete(users).where(users.c.email.in_([u.email for u in ds.users])))
    if clear_only:
        return "демо-пользователи удалены"
    _insert(bind, users, [
        {"id": u.id, "email": u.email, "password_hash": PASSWORD_HASH, "role": u.role, "is_active": u.is_active,
         "consent_at": u.created_at, "created_at": u.created_at}
        for u in ds.users
    ])
    return f"пользователей: {len(ds.users)} (пароль {PASSWORD})"


# ---------- profile ----------

def reseed_profile(bind: Connection, ds: Dataset, clear_only: bool) -> str:
    from affinity_common.demo.raster import photo_jpeg  # нужен Pillow — он есть в образе profile-service

    # фото демо-анкет, в том числе загруженные вручную во время проверок, убираем с диска
    old_urls = list(bind.scalars(
        sa.select(photos.c.url).join(profiles, profiles.c.id == photos.c.profile_id)
        .where(profiles.c.user_id.in_(ds.user_ids))
    ))
    # фото, интересы, предпочтения и ответы теста удаляются каскадом
    bind.execute(sa.delete(profiles).where(profiles.c.user_id.in_(ds.user_ids)))
    _unlink_media(old_urls)
    if clear_only:
        return "демо-анкеты и их фото удалены"

    _insert(bind, profiles, [
        {"id": p.id, "user_id": p.user_id, "display_name": p.display_name, "birth_date": p.birth_date,
         "gender": p.gender, "city": p.city, "bio": p.bio, "is_hidden": p.is_hidden, "is_banned": p.is_banned,
         "looking_for": p.looking_for, "created_at": p.created_at}
        for p in ds.profiles
    ])
    _insert(bind, preferences, [
        {"profile_id": p.id, "min_age": p.pref_min, "max_age": p.pref_max, "gender": p.pref_gender, "city": p.pref_city}
        for p in ds.profiles
    ])
    _insert(bind, answers, [
        {"profile_id": p.id, "question_id": q, "answer": a}
        for p in ds.profiles if p.answers for q, a in p.answers.items()
    ])
    names = sorted({name for p in ds.profiles for name in p.interests})
    _insert(bind, interests, [{"name": n} for n in names])
    interest_ids = dict(bind.execute(sa.select(interests.c.name, interests.c.id).where(interests.c.name.in_(names))).all())
    _insert(bind, profile_interests, [
        {"profile_id": p.id, "interest_id": interest_ids[name]} for p in ds.profiles for name in p.interests
    ])

    root = _media_root()
    root.mkdir(parents=True, exist_ok=True)
    rows = []
    for p in ds.profiles:
        for photo in p.photos:
            filename = photo.filename.removesuffix(".svg") + ".jpg"
            (root / filename).write_bytes(avatar_jpeg(photo.name, photo.variant))
            rows.append({"id": photo.id, "profile_id": p.id, "url": f"/media/{filename}", "position": photo.position})
    for r in ds.raster_photos:
        (root / r.filename).write_bytes(photo_jpeg(r.filename, r.width, r.height))
        rows.append({"id": r.id, "profile_id": r.profile_id, "url": r.url, "position": r.position})
    _insert(bind, photos, rows)
    return f"анкет: {len(ds.profiles)}, фото: {len(rows)}"


# ---------- matching ----------

def reseed_matching(bind: Connection, ds: Dataset, clear_only: bool) -> str:
    ids = ds.user_ids
    bind.execute(sa.delete(likes).where(likes.c.from_user.in_(ids) | likes.c.to_user.in_(ids)))
    bind.execute(sa.delete(matches).where(matches.c.user_a.in_(ids) | matches.c.user_b.in_(ids)))
    bind.execute(sa.delete(skips).where(skips.c.from_user.in_(ids) | skips.c.to_user.in_(ids)))
    bind.execute(sa.delete(blocks).where(blocks.c.blocker_id.in_(ids) | blocks.c.blocked_id.in_(ids)))
    if clear_only:
        return "лайки, мэтчи, пропуски и блокировки демо-пользователей удалены"
    _insert(bind, likes, [
        {"id": lk.id, "from_user": lk.from_user, "to_user": lk.to_user, "is_super": lk.is_super,
         "message": lk.message, "created_at": lk.created_at}
        for lk in ds.likes
    ])
    _insert(bind, matches, [
        {"id": m.id, "user_a": m.user_a, "user_b": m.user_b, "compatibility": m.compatibility, "created_at": m.created_at}
        for m in ds.matches
    ])
    _insert(bind, skips, [{"from_user": s.from_user, "to_user": s.to_user, "created_at": s.created_at} for s in ds.skips])
    _insert(bind, blocks, [
        {"blocker_id": b.blocker_id, "blocked_id": b.blocked_id, "created_at": b.created_at} for b in ds.blocks
    ])
    supers = sum(1 for lk in ds.likes if lk.is_super)
    return (f"лайков: {len(ds.likes)} (из них супер-лайков: {supers}), мэтчей: {len(ds.matches)}, "
            f"пропусков: {len(ds.skips)}, блокировок: {len(ds.blocks)}")


# ---------- chat ----------

def reseed_chat(bind: Connection, ds: Dataset, clear_only: bool) -> str:
    ids = ds.user_ids
    # чаты демо-набора и все чаты, где писал демо-пользователь (мэтчи, созданные во время проверок)
    touched = sa.select(messages.c.chat_id).where(messages.c.sender_id.in_(ids))
    bind.execute(sa.delete(chats).where(chats.c.id.in_([c.id for c in ds.chats]) | chats.c.id.in_(touched)))
    bind.execute(sa.delete(chats).where(chats.c.match_id.in_([m.id for m in ds.matches])))
    bind.execute(sa.delete(messages).where(messages.c.sender_id.in_(ids)))
    bind.execute(sa.delete(reports).where(reports.c.reporter_id.in_(ids) | reports.c.target_id.in_(ids)))
    if clear_only:
        return "чаты, сообщения и жалобы демо-пользователей удалены"
    _insert(bind, chats, [
        {"id": c.id, "match_id": c.match_id, "status": c.status, "last_message_at": c.last_message_at, "created_at": c.created_at}
        for c in ds.chats
    ])
    _insert(bind, messages, [
        {"id": m.id, "chat_id": m.chat_id, "sender_id": m.sender_id, "text": m.text, "sent_at": m.sent_at}
        for m in ds.messages
    ])
    _insert(bind, reports, [
        {"id": r.id, "reporter_id": r.reporter_id, "target_id": r.target_id, "reason": r.reason,
         "status": r.status, "created_at": r.created_at}
        for r in ds.reports
    ])
    archived = sum(1 for c in ds.chats if c.status == "archived")
    return (f"чатов: {len(ds.chats)} (в архиве: {archived}), сообщений: {len(ds.messages)}, "
            f"жалоб: {len(ds.reports)}")


# ---------- Redis ----------

def reseed_redis(ds: Dataset, clear_only: bool) -> str:
    import redis

    client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_timeout=5)
    ids = [str(u) for u in ds.user_ids]
    stale = []
    for user_id in ids:
        stale += [f"profile:card:{user_id}", f"profile:test:v2:{user_id}", f"auth:revoked_user:{user_id}", last_seen_key(user_id)]
    # дневные лимиты, счётчики частоты, кэш кандидатов ленты, флаги «печатает…», сессии по refresh-токенам
    # (строки самих токенов демо-пользователей уже удалены из БД — без них ключ сессии бесполезен)
    patterns = ["matching:limit:*", "ratelimit:*", "profile:candidates:*", "chat:typing:*"]
    for pattern in patterns:
        stale += [key for key in client.scan_iter(pattern, count=1000) if pattern != "matching:limit:*" or any(i.encode() in key for i in ids)]
    for start in range(0, len(stale), 500):
        client.delete(*stale[start : start + 500])
    client.incr("profile:candidates:generation")
    if clear_only:
        return "кэш, лимиты и статусы демо-пользователей очищены"
    ttl = int(os.getenv("PRESENCE_TTL_SECONDS", str(60 * 60 * 24 * 30)))
    with client.pipeline() as pipe:
        for user_id, at in ds.presence.items():
            pipe.set(last_seen_key(str(user_id)), int(at.timestamp()), ex=ttl)
        pipe.execute()
    return f"статусов «был в сети»: {len(ds.presence)}; кэш и дневные лимиты сброшены"


# ---------- запуск ----------

STEPS = [
    # порядок: сначала то, что ссылается на пользователей по значению, аккаунты — в конце очистки не важны,
    # между схемами нет внешних ключей
    ("chat", "CHAT_DB_PASSWORD", reseed_chat),
    ("matching", "MATCHING_DB_PASSWORD", reseed_matching),
    ("profile", "PROFILE_DB_PASSWORD", reseed_profile),
    ("auth", "AUTH_DB_PASSWORD", reseed_auth),
]


def service_url(service: str, password_env: str) -> str:
    """Строка подключения сервиса: тот же сервер и база, что у текущего контейнера, роль <service>_svc."""
    explicit = os.getenv(f"{service.upper()}_DATABASE_URL")
    if explicit:
        return explicit
    base = os.getenv("DATABASE_URL")
    if not base:
        raise SystemExit("Не задана переменная DATABASE_URL — запускайте команду в контейнере сервиса: "
                         "docker compose exec profile python -m affinity_common.demo.reseed")
    password = os.getenv(password_env)
    if password is None:
        raise SystemExit(f"Не задана переменная {password_env} (она берётся из .env)")
    return make_url(base).set(username=f"{service}_svc", password=password).render_as_string(hide_password=False)


async def _run_step(url: str, step, ds: Dataset, clear_only: bool) -> str:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as connection:
            return await connection.run_sync(step, ds, clear_only)
    finally:
        await engine.dispose()


async def reseed(clear_only: bool = False) -> None:
    # один момент времени на все сервисы — даты в схемах согласованы между собой
    ds = build_dataset(datetime.now(UTC))
    print("Удаляю демо-данные…" if clear_only else "Перезаливаю демо-данные…")
    for service, password_env, step in STEPS:
        result = await _run_step(service_url(service, password_env), step, ds, clear_only)
        print(f"  {service:<9} {result}")
    try:
        print(f"  {'redis':<9} {reseed_redis(ds, clear_only)}")
    except Exception as exc:  # noqa: BLE001 — Redis хранит только кэш и счётчики, данные уже в базе
        print(f"  redis     пропущен: {exc}", file=sys.stderr)
    if not clear_only:
        print(f"Готово. Вход: alice@demo.affinity.dev / {PASSWORD} (остальные логины — в README, раздел «Демо-данные»).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Повторная заливка демо-данных Affinity")
    parser.add_argument("--clear", action="store_true", help="только удалить демо-данные")
    args = parser.parse_args()
    asyncio.run(reseed(clear_only=args.clear))


if __name__ == "__main__":
    main()
