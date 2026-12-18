import json
import uuid

from affinity_common.errors import BadRequest, Conflict, NotFound
from affinity_common.interests import INTERESTS
from affinity_common.validation import age_on
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.matching import MatchingClient
from app.config import Settings
from app.models import CompatibilityAnswer, Photo, Preference, Profile
from app.repositories.profiles import ProfileRepository
from app.schemas.profile import (
    Card,
    PhotoOut,
    Preferences,
    ProfileOut,
    ProfileUpdate,
    TestAnswers,
)
from app.services import questionnaire
from app.services.storage import PhotoStorage


def card_key(user_id: uuid.UUID | str) -> str:
    return f"profile:card:{user_id}"


# Поколение кэша кандидатов: растёт при любом изменении любой анкеты, поэтому новая, вернувшаяся
# из скрытых или разбаненная анкета появляется в чужих лентах сразу, а не после истечения TTL.
CANDIDATES_GENERATION_KEY = "profile:candidates:generation"


def candidates_key(user_id: uuid.UUID | str, generation: int | str = 0) -> str:
    return f"profile:candidates:{generation}:{user_id}"


def test_key(user_id: uuid.UUID | str) -> str:
    # v2: 5-балльная шкала (маски формата «да/нет» под старым ключом не используются)
    return f"profile:test:v2:{user_id}"


def _is_visible(profile: Profile) -> bool:
    return not profile.is_hidden and not profile.is_banned and bool(profile.photos) and bool(profile.answers)


def _to_card(profile: Profile) -> Card:
    return Card(
        user_id=profile.user_id,
        display_name=profile.display_name,
        age=age_on(profile.birth_date),
        gender=profile.gender,
        city=profile.city,
        bio=profile.bio,
        interests=[i.name for i in profile.interests],
        looking_for=list(profile.looking_for or []),
        photos=[p.url for p in profile.photos],
        # для других пользователей забаненная анкета ведёт себя как скрытая
        is_hidden=profile.is_hidden or profile.is_banned,
    )


class ProfileService:
    def __init__(
        self,
        session: AsyncSession,
        redis: Redis,
        settings: Settings,
        storage: PhotoStorage,
        matching: MatchingClient | None = None,
    ) -> None:
        self.matching = matching
        self.session = session
        self.redis = redis
        self.settings = settings
        self.storage = storage
        self.profiles = ProfileRepository(session)

    # --- своя анкета ---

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
        # Метки вне каталога можно сохранить только в той анкете, где они уже были.
        existing = {interest.name for interest in profile.interests}
        if any(name not in INTERESTS and name not in existing for name in data.interests):
            raise BadRequest("Выберите интерес из предложенного списка")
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

    async def add_photo(self, user_id: uuid.UUID, content: bytes) -> PhotoOut:
        profile = await self._require(user_id)
        if len(profile.photos) >= self.settings.max_photos:
            raise Conflict(f"Можно загрузить не более {self.settings.max_photos} фото")
        if len(content) > self.settings.max_photo_size_bytes:
            raise BadRequest(f"Файл слишком большой: максимум {self.settings.max_photo_size_bytes // (1024 * 1024)} МБ")
        if not content:
            raise BadRequest("Пустой файл")
        used = {p.position for p in profile.photos}
        position = next(i for i in range(1, self.settings.max_photos + 1) if i not in used)
        url = self.storage.save(content)
        photo = Photo(profile_id=profile.id, url=url, position=position)
        await self.profiles.add_photo(photo)
        await self.session.commit()
        await self._invalidate(user_id)
        return PhotoOut(id=photo.id, url=photo.url, position=photo.position)

    async def delete_photo(self, user_id: uuid.UUID, photo_id: uuid.UUID) -> None:
        profile = await self._require(user_id)
        photo = next((p for p in profile.photos if p.id == photo_id), None)
        if photo is None:
            raise NotFound("Фото не найдено")
        await self.profiles.delete_photo(photo)
        await self.session.commit()
        self.storage.delete(photo.url)
        await self._invalidate(user_id)

    async def get_preferences(self, user_id: uuid.UUID) -> Preferences:
        return self.to_out(await self._require(user_id)).preferences

    async def set_preferences(self, user_id: uuid.UUID, data: Preferences) -> Preferences:
        profile = await self._require(user_id)
        if profile.preference is None:
            profile.preference = Preference()
        profile.preference.min_age = data.min_age
        profile.preference.max_age = data.max_age
        profile.preference.gender = data.gender
        profile.preference.city = data.city
        await self.session.commit()
        await self._invalidate(user_id)
        return data

    async def set_hidden(self, user_id: uuid.UUID, is_hidden: bool) -> ProfileOut:
        profile = await self._require(user_id)
        profile.is_hidden = is_hidden
        await self.session.commit()
        await self._invalidate(user_id)
        return self.to_out(profile)

    async def set_banned(self, user_id: uuid.UUID, banned: bool) -> None:
        profile = await self.profiles.get_by_user(user_id)
        if profile is None:
            return
        profile.is_banned = banned
        await self.session.commit()
        await self._invalidate(user_id)

    async def set_looking_for(self, user_id: uuid.UUID, looking_for: list[str]) -> ProfileOut:
        profile = await self._require(user_id)
        profile.looking_for = looking_for
        await self.session.commit()
        await self._invalidate(user_id)
        return self.to_out(profile)

    # --- тест совместимости ---

    async def get_answers(self, user_id: uuid.UUID) -> TestAnswers:
        profile = await self._require(user_id)
        return TestAnswers(answers=[{"question_id": a.question_id, "answer": a.answer} for a in profile.answers])

    async def save_answers(self, user_id: uuid.UUID, data: TestAnswers) -> TestAnswers:
        profile = await self._require(user_id)
        answers = {a.question_id: a.answer for a in data.answers}
        if len(data.answers) != len(questionnaire.QUESTION_IDS) or set(answers) != set(questionnaire.QUESTION_IDS):
            raise BadRequest("Нужно ответить на все вопросы теста")
        existing = {a.question_id: a for a in profile.answers}
        updated = []
        for question_id, answer in sorted(answers.items()):
            row = existing.get(question_id)
            if row is None:
                row = CompatibilityAnswer(question_id=question_id, answer=answer)
            else:
                row.answer = answer
            updated.append(row)
        profile.answers = updated
        await self.session.commit()
        await self.redis.set(test_key(user_id), questionnaire.to_bitmask(answers))
        await self._invalidate(user_id)
        return await self.get_answers(user_id)

    async def _masks(self, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, int | None]:
        """Битовые маски ответов из Redis; отсутствующие догружаются из БД."""
        if not user_ids:
            return {}
        values = await self.redis.mget([test_key(u) for u in user_ids])
        masks: dict[uuid.UUID, int | None] = {u: int(v) if v is not None else None for u, v in zip(user_ids, values)}
        missing = [u for u, m in masks.items() if m is None]
        for profile in await self.profiles.list_by_users(missing):
            if profile.answers:
                mask = questionnaire.to_bitmask({a.question_id: a.answer for a in profile.answers})
                masks[profile.user_id] = mask
                await self.redis.set(test_key(profile.user_id), mask)
        return masks

    async def compatibility_with(self, viewer_id: uuid.UUID, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, int | None]:
        masks = await self._masks([viewer_id, *user_ids])
        own = masks.get(viewer_id)
        result: dict[uuid.UUID, int | None] = {}
        for user_id in user_ids:
            other = masks.get(user_id)
            result[user_id] = (
                questionnaire.compatibility_percent(own, other) if own is not None and other is not None else None
            )
        return result

    # --- карточки и лента ---

    async def cards(self, user_ids: list[uuid.UUID], viewer_id: uuid.UUID | None = None) -> list[Card]:
        """Карточки в порядке user_ids (кэш в Redis по id), с % совместимости относительно viewer_id."""
        if not user_ids:
            return []
        cached = await self.redis.mget([card_key(u) for u in user_ids])
        cards: dict[uuid.UUID, Card] = {}
        for user_id, raw in zip(user_ids, cached):
            if raw is not None:
                cards[user_id] = Card.model_validate_json(raw)
        missing = [u for u in user_ids if u not in cards]
        for profile in await self.profiles.list_by_users(missing):
            card = _to_card(profile)
            cards[profile.user_id] = card
            await self.redis.set(
                card_key(profile.user_id), card.model_dump_json(), ex=self.settings.card_cache_ttl_seconds
            )
        result = [cards[u] for u in user_ids if u in cards]
        if viewer_id is not None:
            compat = await self.compatibility_with(viewer_id, [c.user_id for c in result])
            result = [c.model_copy(update={"compatibility": compat.get(c.user_id)}) for c in result]
        return result

    async def card(self, user_id: uuid.UUID, viewer_id: uuid.UUID | None = None) -> Card:
        found = await self.cards([user_id], viewer_id)
        if not found or (found[0].is_hidden and viewer_id != user_id):
            raise NotFound("Анкета не найдена")
        # Заблокированные не видят друг друга и по прямой ссылке (ФТ-3.7)
        if viewer_id is not None and viewer_id != user_id and self.matching is not None:
            if await self.matching.is_blocked_between(viewer_id, user_id):
                raise NotFound("Анкета не найдена")
        return found[0]

    async def feed(self, user_id: uuid.UUID, exclude: list[uuid.UUID], limit: int) -> list[Card]:
        candidates = await self._candidates(user_id)
        excluded = set(exclude)
        remaining = [c for c in candidates if c not in excluded]
        # Сначала самые совместимые
        compat = await self.compatibility_with(user_id, remaining)
        remaining.sort(key=lambda u: compat.get(u) if compat.get(u) is not None else -1, reverse=True)
        cards = await self.cards(remaining[: limit * 2], user_id)
        # Кэш кандидатов может отставать — скрытые за это время анкеты отфильтровываем
        return [c for c in cards if not c.is_hidden][:limit]

    async def _candidates(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        generation = await self.redis.get(CANDIDATES_GENERATION_KEY) or 0
        key = candidates_key(user_id, generation)
        cached = await self.redis.get(key)
        if cached is not None:
            return [uuid.UUID(u) for u in json.loads(cached)]
        profile = await self._require(user_id)
        preference = profile.preference or Preference(min_age=18, max_age=100, gender="any", city=None)
        ids = await self.profiles.candidate_user_ids(profile, preference, self.settings.max_candidates)
        await self.redis.set(key, json.dumps([str(u) for u in ids]), ex=self.settings.candidates_cache_ttl_seconds)
        return ids

    # --- удаление ---

    async def delete_user(self, user_id: uuid.UUID) -> None:
        profile = await self.profiles.get_by_user(user_id)
        if profile is not None:
            urls = [p.url for p in profile.photos]
            await self.profiles.delete(profile)
            await self.session.commit()
            for url in urls:
                self.storage.delete(url)
        await self.redis.delete(test_key(user_id))
        await self._invalidate(user_id)

    async def _invalidate(self, user_id: uuid.UUID) -> None:
        await self.redis.delete(card_key(user_id))
        await self.redis.incr(CANDIDATES_GENERATION_KEY)
