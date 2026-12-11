"""Свежие демо-данные: набор перезаливается с актуальными датами (SEED_DEMO_DATA)

Первая заливка была разовой, и со временем набор «состарился»: чаты ушли в архив, лайки и супер-лайки
израсходованы при проверках, часть аккаунтов удалена. Миграция возвращает демо-данные этого сервиса
в исходное состояние. Аккаунты, созданные вручную, не затрагиваются.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-12
"""
from collections.abc import Sequence

from affinity_common.demo import build_dataset, seed_enabled
from affinity_common.demo.reseed import reseed_chat, reseed_redis
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if not seed_enabled():
        return
    ds = build_dataset()
    print("demo refresh:", reseed_chat(op.get_bind(), ds, False))
    try:
        # кэш анкет, дневные лимиты и статусы «был в сети» лежат в Redis
        print("demo refresh:", reseed_redis(ds, False))
    except Exception as exc:  # noqa: BLE001 — Redis не критичен для миграции
        print(f"demo refresh: redis skipped: {exc}")


def downgrade() -> None:
    pass
