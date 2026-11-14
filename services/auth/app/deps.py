from typing import Annotated

from affinity_common.db import Database
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.auth import AuthService


db = Database(settings.database_url)


def get_auth_service(session: Annotated[AsyncSession, Depends(db.session)]) -> AuthService:
    return AuthService(session)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
