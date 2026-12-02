import uuid
from datetime import date

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import CompatibilityAnswer, Interest, Photo, Preference, Profile

_FULL = (
    selectinload(Profile.photos),
    selectinload(Profile.interests),
    selectinload(Profile.preference),
    selectinload(Profile.answers),
)


def _years_ago(today: date, years: int) -> date:
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 февраля
        return today.replace(year=today.year - years, day=28)


class ProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_user(self, user_id: uuid.UUID) -> Profile | None:
        return await self.session.scalar(select(Profile).where(Profile.user_id == user_id).options(*_FULL))

    async def list_by_users(self, user_ids: list[uuid.UUID]) -> list[Profile]:
        if not user_ids:
            return []
        return list(await self.session.scalars(select(Profile).where(Profile.user_id.in_(user_ids)).options(*_FULL)))

    async def add(self, profile: Profile) -> None:
        self.session.add(profile)
        await self.session.flush()

    async def delete(self, profile: Profile) -> None:
        await self.session.delete(profile)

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

    async def candidate_user_ids(self, profile: Profile, preference: Preference, limit: int) -> list[uuid.UUID]:
        """Анкеты под предпочтения пользователя: возраст, пол, город; только видимые и заполненные."""
        today = date.today()
        # возраст в [min_age, max_age] <=> birth_date в (today - (max+1) лет, today - min лет]
        born_before = _years_ago(today, preference.min_age)
        born_after = _years_ago(today, preference.max_age + 1)

        query = (
            select(Profile.user_id)
            .where(
                Profile.id != profile.id,
                Profile.is_hidden.is_(False),
                Profile.is_banned.is_(False),
                Profile.birth_date <= born_before,
                Profile.birth_date > born_after,
                exists().where(Photo.profile_id == Profile.id),
                exists().where(CompatibilityAnswer.profile_id == Profile.id),
            )
            .order_by(Profile.created_at.desc())
            .limit(limit)
        )
        if preference.gender != "any":
            query = query.where(Profile.gender == preference.gender)
        if preference.city:
            query = query.where(func.lower(Profile.city) == preference.city.lower())
        return list(await self.session.scalars(query))
