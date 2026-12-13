"""Демо-данные для ручного тестирования.

Набор детерминированный (фиксированный seed + UUIDv5), поэтому каждый сервис строит его заново
в своей миграции и вставляет только свою часть — связи по user_id/match_id совпадают.
Отключается переменной окружения SEED_DEMO_DATA=false (до первого запуска миграций).
"""

import os
import random
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from affinity_common.demo import content

NAMESPACE = uuid.UUID("5d3a6f0e-8c1b-4b7e-9a0e-6166696e6974")
DOMAIN = "demo.affinity.dev"
PASSWORD = "demo12345"
QUESTION_IDS = list(range(1, 11))
GENERATED_USERS = 140
ARCHIVE_DAYS = 7
# Текст, который уходит с супер-лайком без сообщения (совпадает с SUPER_LIKE_DEFAULT_MESSAGE matching-service)
SUPER_LIKE_STUB = "Привет! Мне очень понравилась твоя анкета ✨"


def seed_enabled() -> bool:
    return os.getenv("SEED_DEMO_DATA", "false").strip().lower() in {"1", "true", "yes", "on"}


def demo_id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{kind}:{key}")


def compatibility(a: dict[int, int] | None, b: dict[int, int] | None) -> int | None:
    """Та же формула, что в profile-service: Хэмминг «термометрических» масок = сумма |a - b|."""
    if not a or not b:
        return None
    distance = sum(abs(a[q] - b[q]) for q in QUESTION_IDS)
    return round((1 - distance / (4 * len(QUESTION_IDS))) * 100)


def ordered_pair(a: uuid.UUID, b: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    return (a, b) if str(a) < str(b) else (b, a)


# --- модель набора ---


@dataclass
class User:
    key: str
    id: uuid.UUID
    email: str
    created_at: datetime
    role: str = "user"
    is_active: bool = True


@dataclass
class Photo:
    id: uuid.UUID
    position: int
    name: str
    variant: int

    @property
    def filename(self) -> str:
        return f"seed_{self.id.hex}.svg"

    @property
    def url(self) -> str:
        return f"/media/{self.filename}"


@dataclass
class RasterPhoto:
    """Фото нестандартного размера (JPEG), добавляется отдельной миграцией."""

    id: uuid.UUID
    profile_id: uuid.UUID
    position: int
    width: int
    height: int

    @property
    def filename(self) -> str:
        return f"seed_{self.id.hex}.jpg"

    @property
    def url(self) -> str:
        return f"/media/{self.filename}"


@dataclass
class Profile:
    user_id: uuid.UUID
    id: uuid.UUID
    display_name: str
    birth_date: date
    gender: str
    city: str
    bio: str
    interests: list[str]
    looking_for: list[str]
    photos: list[Photo]
    answers: dict[int, int] | None
    pref_min: int
    pref_max: int
    pref_gender: str
    pref_city: str | None
    created_at: datetime
    is_hidden: bool = False
    is_banned: bool = False


@dataclass
class Like:
    from_user: uuid.UUID
    to_user: uuid.UUID
    created_at: datetime
    is_super: bool = False
    message: str | None = None

    @property
    def id(self) -> uuid.UUID:
        return demo_id("like", f"{self.from_user}:{self.to_user}")


@dataclass
class Skip:
    from_user: uuid.UUID
    to_user: uuid.UUID
    created_at: datetime


@dataclass
class Block:
    blocker_id: uuid.UUID
    blocked_id: uuid.UUID
    created_at: datetime


@dataclass
class Match:
    id: uuid.UUID
    user_a: uuid.UUID
    user_b: uuid.UUID
    compatibility: int | None
    created_at: datetime


@dataclass
class Chat:
    id: uuid.UUID
    match_id: uuid.UUID
    status: str
    created_at: datetime
    last_message_at: datetime | None


@dataclass
class Message:
    id: uuid.UUID
    chat_id: uuid.UUID
    sender_id: uuid.UUID
    text: str
    sent_at: datetime


@dataclass
class Report:
    id: uuid.UUID
    reporter_id: uuid.UUID
    target_id: uuid.UUID
    reason: str
    status: str
    created_at: datetime


@dataclass
class Dataset:
    users: list[User] = field(default_factory=list)
    profiles: list[Profile] = field(default_factory=list)
    likes: list[Like] = field(default_factory=list)
    skips: list[Skip] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    matches: list[Match] = field(default_factory=list)
    chats: list[Chat] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)
    reports: list[Report] = field(default_factory=list)
    raster_photos: list[RasterPhoto] = field(default_factory=list)
    # «был в сети»: user_id -> время последней активности
    presence: dict[uuid.UUID, datetime] = field(default_factory=dict)

    @property
    def user_ids(self) -> list[uuid.UUID]:
        return [u.id for u in self.users]


# --- построение ---


class _Builder:
    def __init__(self, now: datetime) -> None:
        self.rng = random.Random(20261004)
        self.now = now
        self.today = now.date()
        self.ds = Dataset()
        self.by_key: dict[str, User] = {}
        self.profiles: dict[uuid.UUID, Profile] = {}
        self.liked: set[tuple[uuid.UUID, uuid.UUID]] = set()
        self.skipped: set[tuple[uuid.UUID, uuid.UUID]] = set()
        self.matched: set[tuple[uuid.UUID, uuid.UUID]] = set()

    def ago(self, **kwargs) -> datetime:
        return self.now - timedelta(**kwargs)

    def birth_date(self, age: int, exact: bool = False) -> date:
        try:
            base = self.today.replace(year=self.today.year - age)
        except ValueError:
            base = self.today.replace(year=self.today.year - age, day=28)
        return base if exact else base - timedelta(days=self.rng.randint(1, 360))

    # пользователи и анкеты

    def user(self, key: str, email: str | None = None, *, active: bool = True, created_days: int | None = None) -> User:
        days = created_days if created_days is not None else self.rng.randint(5, 120)
        user = User(
            key=key,
            id=demo_id("user", key),
            email=email or f"{key}@{DOMAIN}",
            created_at=self.ago(days=days, minutes=self.rng.randint(0, 1440)),
            is_active=active,
        )
        self.ds.users.append(user)
        self.by_key[key] = user
        return user

    def profile(
        self,
        user: User,
        name: str,
        gender: str,
        age: int,
        city: str,
        *,
        bio: str = "",
        interests: list[str] | None = None,
        looking_for: list[str] | None = None,
        answers: list[int] | None | bool = True,
        photos: int = 2,
        prefs: tuple[int, int, str, str | None] = (18, 100, "any", None),
        hidden: bool = False,
        exact_age: bool = False,
    ) -> Profile:
        if answers is True:
            answers_map = {q: self.rng.randint(0, 4) for q in QUESTION_IDS}
        elif answers:
            answers_map = dict(zip(QUESTION_IDS, answers))
        else:
            answers_map = None
        profile = Profile(
            user_id=user.id,
            id=demo_id("profile", user.key),
            display_name=name,
            birth_date=self.birth_date(age, exact_age),
            gender=gender,
            city=city,
            bio=content.render(bio, gender),
            interests=interests if interests is not None else self.rng.sample(content.INTERESTS, self.rng.randint(2, 7)),
            looking_for=looking_for if looking_for is not None else self.random_goals(),
            photos=[Photo(demo_id("photo", f"{user.key}:{i}"), i, name, i) for i in range(1, photos + 1)],
            answers=answers_map,
            pref_min=prefs[0],
            pref_max=prefs[1],
            pref_gender=prefs[2],
            pref_city=prefs[3],
            created_at=user.created_at + timedelta(minutes=10),
            is_hidden=hidden,
        )
        self.ds.profiles.append(profile)
        self.profiles[user.id] = profile
        return profile

    def random_goals(self) -> list[str]:
        roll = self.rng.random()
        if roll < 0.1:
            return ["undecided"]
        if roll < 0.15:
            return []
        return self.rng.sample(content.LOOKING_FOR_KEYS, self.rng.randint(1, 3))

    # взаимодействия

    def like(self, a: User, b: User, at: datetime, message: str | None = None) -> bool:
        if a.id == b.id or (a.id, b.id) in self.liked or (a.id, b.id) in self.skipped:
            return False
        self.liked.add((a.id, b.id))
        if message is not None:
            message = content.render(message, self.profiles[a.id].gender)
        self.ds.likes.append(Like(a.id, b.id, at, is_super=message is not None, message=message))
        return True

    def skip(self, a: User, b: User, at: datetime) -> None:
        if a.id == b.id or (a.id, b.id) in self.liked or (a.id, b.id) in self.skipped:
            return
        self.skipped.add((a.id, b.id))
        self.ds.skips.append(Skip(a.id, b.id, at))

    def match(self, a: User, b: User, at: datetime) -> Match:
        """Взаимные лайки + мэтч (если лайков ещё нет — создаются)."""
        self.like(a, b, at - timedelta(hours=self.rng.randint(1, 48)))
        self.like(b, a, at)
        user_a, user_b = ordered_pair(a.id, b.id)
        self.matched.add((user_a, user_b))
        match = Match(
            id=demo_id("match", f"{user_a}:{user_b}"),
            user_a=user_a,
            user_b=user_b,
            compatibility=compatibility(self.profiles[a.id].answers, self.profiles[b.id].answers),
            created_at=at,
        )
        self.ds.matches.append(match)
        return match

    def chat(self, match: Match, first: User, second: User, dialogue: list[tuple[int, str]] | None,
             last_at: datetime, status: str | None = None) -> Chat:
        """Чат по мэтчу; сообщения раскладываются во времени так, что последнее — в last_at."""
        chat = Chat(id=demo_id("chat", str(match.id)), match_id=match.id, status="active",
                    created_at=match.created_at, last_message_at=None)
        if dialogue:
            gaps = [self.rng.randint(1, 25) for _ in dialogue]
            t = last_at - timedelta(minutes=sum(gaps[1:]))
            t = max(t, match.created_at + timedelta(minutes=5))
            for index, ((who, text), gap) in enumerate(zip(dialogue, gaps)):
                if index:
                    t += timedelta(minutes=gap)
                sender, peer = (first, second) if who == 0 else (second, first)
                text = content.render(text, self.profiles[sender.id].gender, self.profiles[peer.id].gender)
                self.ds.messages.append(Message(demo_id("message", f"{chat.id}:{index}"), chat.id, sender.id, text, t))
            chat.last_message_at = t
        reference = chat.last_message_at or chat.created_at
        chat.status = status or ("archived" if reference < self.ago(days=ARCHIVE_DAYS) else "active")
        self.ds.chats.append(chat)
        return chat

    def report(self, reporter: User, target: User, reason: str, status: str, at: datetime) -> None:
        self.ds.reports.append(Report(demo_id("report", f"{reporter.key}:{target.key}"),
                                      reporter.id, target.id, reason, status, at))

    def seen(self, user: User, at: datetime) -> None:
        self.ds.presence[user.id] = at


def build_dataset(now: datetime | None = None) -> Dataset:
    b = _Builder(now or datetime.now(UTC))
    rng = b.rng

    # ===== Главные тестовые аккаунты =====
    alice = b.user("alice", created_days=60)
    b.profile(alice, "Алиса", "female", 27, "Москва",
              bio="Продакт-менеджер днём, диджей по пятницам. Варю кофе в воронке и спорю о лучшей шаурме "
                  "в городе. Ищу того, кто выдержит мои плейлисты.",
              interests=["техно", "кофе", "путешествия", "кино", "бег", "настолки"],
              looking_for=["relationship", "dating"],
              answers=[4, 3, 4, 0, 4, 3, 1, 3, 2, 4], photos=3, prefs=(24, 38, "male", None))
    b.seen(alice, b.ago(minutes=30))

    maxim = b.user("max", created_days=45)
    b.profile(maxim, "Максим", "male", 31, "Санкт-Петербург",
              bio="Архитектор. Рисую здания, которые никто не строит, и варю борщ, который съедают все.",
              interests=["архитектура", "рисование", "готовка", "велосипед", "музеи"],
              looking_for=["relationship", "walks"],
              answers=[2, 3, 4, 1, 3, 4, 0, 2, 1, 4], photos=2, prefs=(23, 35, "female", None))
    b.seen(maxim, b.ago(hours=3))

    # ===== Партнёры Алисы (мэтчи с разными состояниями чата) =====
    artem = b.user("artem")
    b.profile(artem, "Артём", "male", 29, "Москва", bio=content.BIOS[0],
              interests=["кофе", "бег", "кино", "техно"], looking_for=["relationship"],
              answers=[4, 3, 4, 0, 3, 3, 1, 3, 2, 4], photos=3, prefs=(22, 32, "female", "Москва"))
    gleb = b.user("gleb")
    b.profile(gleb, "Глеб", "male", 33, "Москва", bio=content.BIOS[17],
              interests=["горы", "походы", "фотография", "кемпинг"], looking_for=["dating", "travel"],
              answers=[1, 4, 3, 0, 4, 2, 2, 4, 3, 3], photos=2, prefs=(24, 35, "female", None))
    timur = b.user("timur")
    b.profile(timur, "Тимур", "male", 35, "Казань", bio=content.BIOS[23],
              interests=["ретро-автомобили", "рок", "мотоциклы"], looking_for=["chatting"],
              answers=[0, 1, 0, 4, 1, 0, 4, 0, 4, 0], photos=1, prefs=(25, 40, "female", None))
    lev = b.user("lev")
    b.profile(lev, "Лев", "male", 26, "Москва", bio=content.BIOS[10],
              interests=["программирование", "книги", "квизы"], looking_for=["dating", "friendship"],
              answers=[3, 2, 3, 1, 4, 2, 2, 2, 3, 3], photos=2, prefs=(22, 30, "female", None))

    m = b.match(alice, artem, b.ago(days=3))
    b.chat(m, alice, artem, content.DIALOGUES[0], b.ago(minutes=12))          # активный, свежий
    b.seen(artem, b.ago(minutes=4))
    m = b.match(alice, gleb, b.ago(days=9))
    b.chat(m, alice, gleb, content.DIALOGUES[3], b.ago(days=6, hours=2))      # скоро уйдёт в архив
    b.seen(gleb, b.ago(days=1))
    m = b.match(alice, timur, b.ago(days=50))
    b.chat(m, alice, timur, content.DIALOGUES[2], b.ago(days=40))             # уже в архиве
    b.seen(timur, b.ago(days=21))
    b.match(alice, lev, b.ago(hours=2))                                        # мэтч без сообщений

    # Супер-лайки Алисе, на которые она ещё не ответила
    platon = b.user("platon")
    b.profile(platon, "Платон", "male", 30, "Москва", bio=content.BIOS[12],
              interests=["джаз", "концерты", "вино", "кино"], looking_for=["dating"],
              answers=[4, 3, 3, 1, 4, 3, 1, 2, 2, 4], photos=2, prefs=(23, 33, "female", None))
    b.like(platon, alice, b.ago(hours=5), message=content.SUPER_LIKE_MESSAGES[1])
    demid = b.user("demid")
    b.profile(demid, "Демид", "male", 28, "Сочи", bio=content.BIOS[32],
              interests=["серфинг", "сап-борд", "путешествия"], looking_for=["travel", "dating"],
              photos=3, prefs=(22, 32, "female", None))
    b.like(demid, alice, b.ago(days=1), message=content.SUPER_LIKE_MESSAGES[2])

    # Заблокирован Алисой + её жалоба на него
    pest = b.user("eduard")
    b.profile(pest, "Эдуард", "male", 38, "Москва", bio="Пиши, не стесняйся. Отвечаю всем и всегда.",
              interests=["вино"], looking_for=["chatting"], photos=1, prefs=(18, 30, "female", None))
    b.like(pest, alice, b.ago(days=12))
    b.ds.blocks.append(Block(alice.id, pest.id, b.ago(days=10)))
    b.report(alice, pest, content.REPORT_REASONS[4], "open", b.ago(days=10))

    # Заблокировал Алису сам — они не видят друг друга в ленте
    venedikt = b.user("venedikt")
    b.profile(venedikt, "Венедикт", "male", 32, "Москва", bio=content.BIOS[25], photos=2,
              prefs=(25, 35, "female", None))
    b.ds.blocks.append(Block(venedikt.id, alice.id, b.ago(days=4)))

    # ===== Особые случаи =====
    banned = b.user("bonifaciy", active=False)  # заблокирован администратором: вход запрещён
    b.profile(banned, "Бонифаций", "male", 41, "Москва",
              bio="Заработаю тебе миллион за неделю, пиши в телеграм 💸💸💸", interests=["вино"],
              looking_for=["chatting"], photos=1).is_banned = True
    b.user("newbie", created_days=0)  # зарегистрирован, анкеты нет
    nika = b.user("nika")
    b.profile(nika, "Ника", "female", 24, "Москва", bio=content.BIOS[31], photos=2, hidden=True)
    efim = b.user("efim")
    b.profile(efim, "Ефим", "male", 27, "Москва", bio="Анкету заполню потом. Наверное.",
              photos=0, answers=None, looking_for=[])
    picky = b.user("aristarkh")
    b.profile(picky, "Аристарх", "male", 45, "Анадырь", bio="Знаю, чего хочу. Точнее, кого.",
              prefs=(18, 19, "female", "Анадырь"), photos=1)
    yuna = b.user("yuna")
    b.profile(yuna, "Юна", "female", 18, "Москва", bio="Сегодня мне 18! Первый день во взрослой жизни 🎉",
              exact_age=True, photos=1, prefs=(18, 25, "any", None))
    zinaida = b.user("zinaida")
    b.profile(zinaida, "Зинаида", "female", 67, "Ярославль",
              bio="Внуки научили пользоваться приложением. Ищу кавалера для танцев в парке по воскресеньям.",
              interests=["танцы", "театр", "выпечка", "комнатные растения"], looking_for=["walks", "friendship"],
              photos=1, prefs=(60, 80, "male", None))
    gordey = b.user("gordey")
    b.profile(gordey, "Гордей", "male", 34, "Москва", bio=content.BIO_MAX, photos=1)
    luiza = b.user("luiza")
    b.profile(luiza, "Луиза", "female", 25, "Москва", bio=content.BIO_LONG_WORD, photos=2)
    elvira = b.user("elvira")
    b.profile(elvira, "Эльвира", "female", 29, "Москва", bio=content.BIO_MULTILINE, photos=3)
    marta = b.user("marta")
    b.profile(marta, "Марта", "female", 23, "Санкт-Петербург", bio=content.BIO_EMOJI, photos=2,
              interests=content.INTERESTS[:10], looking_for=list(content.LOOKING_FOR_KEYS))

    special = {u.id for u in b.ds.users}

    # ===== Сгенерированные пользователи =====
    generated: list[User] = []
    for n in range(1, GENERATED_USERS + 1):
        # третий исход — «имя, подходящее любому полу»; сам пол для таких анкет назначается ниже
        gender = rng.choices(["female", "male", "unisex"], weights=[47, 47, 6])[0]
        name = rng.choice({"female": content.FEMALE_NAMES, "male": content.MALE_NAMES,
                           "unisex": content.UNISEX_NAMES}[gender])
        age = int(rng.triangular(18, 52, 27))
        city = rng.choices(list(content.CITIES), weights=list(content.CITIES.values()))[0]
        if gender == "female":
            pref_gender = rng.choices(["male", "any", "female"], weights=[80, 15, 5])[0]
        elif gender == "male":
            pref_gender = rng.choices(["female", "any", "male"], weights=[85, 10, 5])[0]
        else:
            # вызовы rng выше сохранены прежними, чтобы остальной набор демо-данных не изменился
            gender = "female" if n % 2 else "male"
            pref_gender = "any"
        pref_min = max(18, age - rng.randint(3, 8))
        pref_max = min(100, age + rng.randint(4, 12))
        user = b.user(f"u{n:03d}")
        generated.append(user)
        b.profile(
            user, name, gender, age, city,
            bio="" if rng.random() < 0.08 else rng.choice(content.BIOS),
            answers=rng.random() > 0.08,
            photos=0 if rng.random() < 0.05 else rng.randint(1, 3),
            prefs=(pref_min, pref_max, pref_gender, city if rng.random() < 0.25 else None),
            hidden=rng.random() < 0.04,
        )
        if rng.random() < 0.7:
            b.seen(user, b.ago(minutes=rng.randint(1, 60 * 24 * 30)))

    def complete(u: User) -> bool:
        p = b.profiles[u.id]
        return bool(p.photos) and p.answers is not None and not p.is_hidden

    def fits(viewer: User, other: User) -> bool:
        pv, po = b.profiles[viewer.id], b.profiles[other.id]
        age = b.today.year - po.birth_date.year
        return (pv.pref_gender in ("any", po.gender)) and pv.pref_min <= age <= pv.pref_max

    active = [u for u in generated if complete(u)]

    # Входящие лайки Алисе и Максиму: лайкнув в ответ из ленты, сразу получишь мэтч
    for target, count in ((alice, 10), (maxim, 6)):
        fans = [u for u in active if fits(target, u) and fits(u, target)]
        for u in rng.sample(fans, min(count, len(fans))):
            b.like(u, target, b.ago(hours=rng.randint(1, 240)))
    # Алиса уже пропустила несколько анкет — их нет в её ленте
    for u in rng.sample([u for u in active if fits(alice, u)], 4):
        b.skip(alice, u, b.ago(days=rng.randint(1, 20)))

    # Мэтчи Максима
    max_partners = rng.sample([u for u in active if fits(maxim, u) and (u.id, maxim.id) not in b.liked], 2)
    m = b.match(maxim, max_partners[0], b.ago(days=2))
    b.chat(m, maxim, max_partners[0], content.DIALOGUES[5], b.ago(hours=1))
    m = b.match(maxim, max_partners[1], b.ago(days=5))
    b.chat(m, maxim, max_partners[1], content.DIALOGUES[4], b.ago(days=4))

    # Случайная активность между сгенерированными пользователями
    for u in active:
        candidates = [o for o in active if o.id != u.id and fits(u, o)]
        for o in rng.sample(candidates, min(len(candidates), rng.randint(2, 9))):
            at = b.ago(hours=rng.randint(1, 24 * 60))
            if rng.random() < 0.07:
                b.like(u, o, at, message=rng.choice(content.SUPER_LIKE_MESSAGES))
            else:
                b.like(u, o, at)
        for o in rng.sample(candidates, min(len(candidates), rng.randint(0, 6))):
            b.skip(u, o, b.ago(hours=rng.randint(1, 24 * 60)))

    # Взаимные лайки среди сгенерированных -> мэтчи (+ чаты у части из них)
    likes_index = {(lk.from_user, lk.to_user): lk for lk in b.ds.likes}
    by_id = {u.id: u for u in generated}
    for (a_id, b_id), lk in list(likes_index.items()):
        if a_id in special or b_id in special or (b_id, a_id) not in likes_index:
            continue
        pair = ordered_pair(a_id, b_id)
        if pair in b.matched:
            continue
        at = max(lk.created_at, likes_index[(b_id, a_id)].created_at)
        user_a, user_b = ordered_pair(a_id, b_id)
        b.matched.add(pair)
        match = Match(demo_id("match", f"{user_a}:{user_b}"), user_a, user_b,
                      compatibility(b.profiles[a_id].answers, b.profiles[b_id].answers), at)
        b.ds.matches.append(match)
        if rng.random() < 0.6:
            last = min(b.now - timedelta(minutes=5), at + timedelta(hours=rng.randint(1, 24 * 20)))
            b.chat(match, by_id[a_id], by_id[b_id], rng.choice(content.DIALOGUES), last)

    # Жалобы: на спамера (открытые) и одна уже рассмотренная
    for i, reporter in enumerate(rng.sample(active, 3)):
        b.report(reporter, banned, content.REPORT_REASONS[i], "open", b.ago(days=rng.randint(1, 5)))
    b.report(maxim, rng.choice(active), content.REPORT_REASONS[2], "resolved", b.ago(days=15))

    # Фото нестандартных размеров: вытянутые вверх/вбок, панорамы, ровно минимальный размер, очень большие
    def add_raster(user: User, sizes: list[tuple[int, int]], first: bool = False) -> None:
        p = b.profiles[user.id]
        position = 1 if first else len(p.photos) + 1
        for width, height in sizes:
            if position > 3:
                break
            photo_id = demo_id("raster", f"{user.key}:{position}:{width}x{height}")
            b.ds.raster_photos.append(RasterPhoto(photo_id, p.id, position, width, height))
            position += 1

    add_raster(platon, [(540, 1620)])            # вытянуто вверх 1:3 — первым в ленте Алисы
    add_raster(gleb, [(1620, 540)])              # вытянуто вбок 3:1
    add_raster(lev, [(2880, 540)])               # панорама
    add_raster(luiza, [(540, 2160)])             # очень высокое 1:4
    add_raster(maxim, [(540, 540)])              # ровно минимальный размер
    add_raster(yuna, [(720, 1280), (1920, 1080)])  # скриншот телефона и кадр 16:9
    add_raster(zinaida, [(4000, 3000)])          # большое фото с камеры
    add_raster(marta, [(1080, 1350)])            # «инстаграмный» 4:5
    # Анкеты, у которых нестандартное фото — единственное (видно и на аватарке в чатах/мэтчах)
    odd_sizes = [(3000, 600), (600, 2400), (1600, 900), (900, 1600)]
    no_photo = [u for u in generated if not b.profiles[u.id].photos and b.profiles[u.id].answers is not None]
    for user, size in zip(no_photo, odd_sizes):
        add_raster(user, [size], first=True)
    odd = [u for u in active if len(b.profiles[u.id].photos) < 3 and b.profiles[u.id].gender == "female"]
    for user, size in zip(rng.sample(odd, min(6, len(odd))), [(540, 1620), (1620, 540), (2400, 540),
                                                                (540, 960), (1200, 540), (800, 2000)]):
        add_raster(user, [size])

    # Супер-лайки Максиму: один со своим текстом, один с сообщением-заглушкой (отправитель ничего не написал).
    # Блок стоит в конце, чтобы не сдвигать остальной набор.
    admirers = [u for u in active if fits(maxim, u) and fits(u, maxim)
                and (u.id, maxim.id) not in b.liked and (maxim.id, u.id) not in b.liked]
    for user, message in zip(admirers[:2], [content.SUPER_LIKE_MESSAGES[3], SUPER_LIKE_STUB]):
        b.like(user, maxim, b.ago(hours=3 + len(b.ds.likes) % 5), message=message)

    return b.ds
