import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Interest, Photo, Profile

_FULL = (
    selectinload(Profile.photos),
    selectinload(Profile.interests),
    selectinload(Profile.preference),
    selectinload(Profile.answers),
)


class ProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session


    async def get_by_user(self, user_id: uuid.UUID) -> Profile | None:
        return await self.session.scalar(select(Profile).where(Profile.user_id == user_id).options(*_FULL))


    async def add(self, profile: Profile) -> None:
        self.session.add(profile)
        await self.session.flush()


    async def get_or_create_interests(self, names: list[str]) -> list[Interest]:
        if not names:
            return []
        await self.session.execute(
            insert(Interest).values([{"name": n} for n in names]).on_conflict_do_nothing(index_elements=["name"])
        )
        return list(await self.session.scalars(select(Interest).where(Interest.name.in_(names))))

    async def add_photo(self, photo: Photo) -> None:
        self.session.add(photo)
        await self.session.flush()

    async def delete_photo(self, photo: Photo) -> None:
        await self.session.delete(photo)
