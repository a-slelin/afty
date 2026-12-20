"""Интеграционные тесты идут против запущенного стенда (docker compose up).

Переменные окружения:
  BASE_URL                — адрес шлюза, по умолчанию http://localhost:8080
  ADMIN_EMAIL / ADMIN_PASSWORD — администратор из .env
  MATCHING_DATABASE_URL, CHAT_DATABASE_URL — необязательные строки подключения (postgresql://…) к схемам сервисов.
      Нужны только тестам, которые «перематывают время» (возврат пропущенной анкеты через 7 дней, автоархивация);
      без них такие тесты пропускаются.
"""

import asyncio
import io
import os
import uuid
from dataclasses import dataclass

import httpx
import pytest
from PIL import Image

BASE_URL = os.getenv("BASE_URL", "http://localhost:8080").rstrip("/")
API = BASE_URL + "/api"
WS_URL = BASE_URL.replace("http", "ws", 1) + "/api/chat/ws"
PASSWORD = "Test-pass-123"


def run(coro):
    return asyncio.run(coro)


def photo_bytes(size: int = 600) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (size, size), (124, 92, 255)).save(buffer, "JPEG")
    return buffer.getvalue()


@dataclass
class User:
    id: str
    email: str
    access: str
    refresh: str
    http: httpx.Client

    def get(self, path, **kw):
        return self.http.get(path, **kw)

    def post(self, path, json=None, **kw):
        return self.http.post(path, json=json, **kw)

    def put(self, path, json=None, **kw):
        return self.http.put(path, json=json, **kw)

    def delete(self, path, **kw):
        return self.http.delete(path, **kw)


class Stand:
    """Создаёт пользователей в отдельном «тестовом городе» и удаляет их после теста."""

    def __init__(self) -> None:
        self.run_id = uuid.uuid4().hex[:10]
        self.city = f"Тестоград-{self.run_id}"
        self.users: list[User] = []
        self.anonymous = httpx.Client(base_url=API, timeout=10, trust_env=False)

    def user(self, name: str = "", *, gender: str = "female", answers: list[int] | None = None, complete: bool = True) -> User:
        email = f"it-{self.run_id}-{len(self.users)}@example.com"
        created = self.anonymous.post("/auth/register", json={
            "email": email, "password": PASSWORD, "birth_date": "1997-03-08", "consent": True})
        assert created.status_code == 201, created.text
        tokens = self.anonymous.post("/auth/login", json={"email": email, "password": PASSWORD}).json()
        client = httpx.Client(base_url=API, timeout=10, trust_env=False, headers={"Authorization": f"Bearer {tokens['access_token']}"})
        user = User(created.json()["user_id"], email, tokens["access_token"], tokens["refresh_token"], client)
        self.users.append(user)
        if name:
            assert user.put("/profiles/me", {
                "display_name": name, "birth_date": "1997-03-08", "gender": gender, "city": self.city, "bio": "", "interests": [],
            }).status_code == 200
            assert user.put("/profiles/me/preferences", {"min_age": 18, "max_age": 100, "gender": "any", "city": self.city}).status_code == 200
            if complete:
                assert user.post("/profiles/me/photos", files={"file": ("photo.jpg", photo_bytes(), "image/jpeg")}).status_code == 201
                body = {"answers": [{"question_id": i + 1, "answer": v} for i, v in enumerate(answers or [4] * 10)]}
                assert user.put("/profiles/me/test", body).status_code == 200
        return user

    def match(self, a: User, b: User) -> tuple[str, str]:
        """Взаимные лайки; возвращает (match_id, chat_id)."""
        assert a.post("/matching/likes", {"to_user": b.id}).json()["matched"] is False
        feed = b.get("/matching/feed?limit=50")
        assert feed.status_code == 200 and a.id in [card["user_id"] for card in feed.json()]
        result = b.post("/matching/likes", {"to_user": a.id}).json()
        assert result["matched"] is True
        chat = a.post(f"/chat/chats/by-match/{result['match']['id']}").json()
        return result["match"]["id"], chat["id"]

    def admin(self) -> User:
        email = os.getenv("ADMIN_EMAIL", "admin@affinity.local")
        response = self.anonymous.post("/auth/login", json={"email": email, "password": os.getenv("ADMIN_PASSWORD", "change-me-admin")})
        if response.status_code != 200:
            pytest.skip("Не удалось войти администратором: задайте ADMIN_EMAIL / ADMIN_PASSWORD")
        tokens = response.json()
        client = httpx.Client(base_url=API, timeout=10, trust_env=False, headers={"Authorization": f"Bearer {tokens['access_token']}"})
        return User("", email, tokens["access_token"], tokens["refresh_token"], client)

    def cleanup(self) -> None:
        admin = None
        for user in self.users:
            response = user.delete("/auth/me")
            if response.status_code == 401:
                # пользователь заблокирован или токен отозван в ходе теста — снимаем блокировку и входим заново
                try:
                    admin = admin or self.admin()
                    admin.post(f"/auth/admin/users/{user.id}/unblock")
                    tokens = self.anonymous.post("/auth/login", json={"email": user.email, "password": PASSWORD})
                    if tokens.status_code == 200:
                        self.anonymous.delete("/auth/me", headers={"Authorization": f"Bearer {tokens.json()['access_token']}"})
                except BaseException:  # noqa: BLE001 — уборка не должна ронять тест
                    pass
            user.http.close()
        self.anonymous.close()


@pytest.fixture
def stand():
    try:
        httpx.get(API + "/auth/docs", timeout=5, trust_env=False).raise_for_status()
    except httpx.HTTPError:
        pytest.skip(f"Стенд недоступен по адресу {BASE_URL} — запустите docker compose up")
    stand = Stand()
    yield stand
    stand.cleanup()


def db_execute(env_name: str, query: str, *args) -> None:
    """Запрос в схему сервиса — только чтобы «состарить» запись; без строки подключения тест пропускается."""
    url = os.getenv(env_name)
    if not url:
        pytest.skip(f"Задайте {env_name}, чтобы проверить сценарий со сдвигом времени")
    import asyncpg

    async def go():
        connection = await asyncpg.connect(url.replace("postgresql+asyncpg://", "postgresql://"))
        try:
            await connection.execute(query, *args)
        finally:
            await connection.close()

    run(go())
