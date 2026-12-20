from affinity_common.migrations import run_migrations

from app.config import settings
from app.models import Base, SCHEMA

run_migrations(Base.metadata, schema=SCHEMA, url=settings.database_url)
