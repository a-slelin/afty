import uuid

from affinity_common.errors import NotFound
from affinity_common.validation import age_on
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Preference, Profile
from app.repositories.profiles import ProfileRepository
from app.schemas.profile import PhotoOut, Preferences, ProfileOut, ProfileUpdate


def card_key(user_id: uuid.UUID | str) -> str:
    return f"profile:card:{user_id}"



CANDIDATES_GENERATION_KEY = "profile:candidates:generation"


def _is_visible(profile: Profile) -> bool:
    return not profile.is_hidden and bool(profile.photos) and bool(profile.answers)



class ProfileService:
    def __init__(self, session: AsyncSession, redis: Redis) -> None:
        self.session = session
        self.redis = redis
        self.profiles = ProfileRepository(session)

    async def _require(self, user_id: uuid.UUID) -> Profile:
        profile = await self.profiles.get_by_user(user_id)
        if profile is None:
            raise NotFound("Анкета ещё не заполнена")
        return profile


    def to_out(self, profile: Profile) -> ProfileOut:
        pref = profile.preference or Preference(min_age=18, max_age=100, gender="any", city=None)
        return ProfileOut(
            user_id=profile.user_id,
            display_name=profile.display_name,
            birth_date=profile.birth_date,
            age=age_on(profile.birth_date),
            gender=profile.gender,
            city=profile.city,
            bio=profile.bio,
            interests=[i.name for i in profile.interests],
            looking_for=list(profile.looking_for or []),
            photos=[PhotoOut(id=p.id, url=p.url, position=p.position) for p in profile.photos],
            preferences=Preferences(
                min_age=pref.min_age,
                max_age=pref.max_age,
                # значение, оставшееся от старых версий, читается как «любой»
                gender=pref.gender if pref.gender in ("male", "female") else "any",
                city=pref.city,
            ),
            is_hidden=profile.is_hidden,
            test_completed=bool(profile.answers),
            is_visible_in_feed=_is_visible(profile),
        )


    async def get_me(self, user_id: uuid.UUID) -> ProfileOut:
        return self.to_out(await self._require(user_id))


    async def upsert_me(self, user_id: uuid.UUID, data: ProfileUpdate) -> ProfileOut:
        profile = await self.profiles.get_by_user(user_id)
        is_new = profile is None
        if profile is None:
            profile = Profile(user_id=user_id, photos=[], interests=[], answers=[])
            profile.preference = Preference(min_age=18, max_age=100, gender="any", city=None)
        profile.display_name = data.display_name
        profile.birth_date = data.birth_date
        profile.gender = data.gender
        profile.city = data.city
        profile.bio = data.bio
        interests = await self.profiles.get_or_create_interests(data.interests)
        profile.interests = interests
        if is_new:
            await self.profiles.add(profile)
        await self.session.commit()
        await self._invalidate(user_id)
        return await self.get_me(user_id)


    async def _invalidate(self, user_id: uuid.UUID) -> None:
        await self.redis.delete(card_key(user_id))
        await self.redis.incr(CANDIDATES_GENERATION_KEY)
