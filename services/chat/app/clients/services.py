import uuid
from datetime import datetime
from dataclasses import dataclass

from affinity_common.http import InternalClient

from app.schemas.chat import Card


@dataclass(frozen=True)
class MatchInfo:
    id: uuid.UUID
    user_a: uuid.UUID
    user_b: uuid.UUID
    created_at: datetime
    blocked: bool = False

    def has(self, user_id: uuid.UUID) -> bool:
        return user_id in (self.user_a, self.user_b)

    def partner_of(self, user_id: uuid.UUID) -> uuid.UUID:
        return self.user_b if self.user_a == user_id else self.user_a


def _match(data: dict) -> MatchInfo:
    return MatchInfo(id=uuid.UUID(data["id"]), user_a=uuid.UUID(data["user_a"]), user_b=uuid.UUID(data["user_b"]),
                     created_at=datetime.fromisoformat(data["created_at"]), blocked=data.get("blocked", False))


class MatchingClient:
    def __init__(self, client: InternalClient) -> None:
        self._client = client

    async def get_match(self, match_id: uuid.UUID) -> MatchInfo | None:
        data = await self._client.request("GET", f"/internal/matches/{match_id}", allow_404=True)
        return _match(data) if data else None

    async def is_blocked_between(self, a: uuid.UUID, b: uuid.UUID) -> bool:
        data = await self._client.request("GET", "/internal/blocks/between", params={"a": str(a), "b": str(b)})
        return data["blocked"]

    async def user_matches(self, user_id: uuid.UUID) -> list[MatchInfo]:
        data = await self._client.request("GET", f"/internal/users/{user_id}/matches")
        return [_match(m) for m in data]


class ProfileClient:
    def __init__(self, client: InternalClient) -> None:
        self._client = client

    async def cards(self, user_ids: list[uuid.UUID], viewer_id: uuid.UUID | None = None) -> dict[uuid.UUID, Card]:
        if not user_ids:
            return {}
        data = await self._client.request(
            "POST",
            "/internal/profiles/cards",
            json={"user_ids": [str(u) for u in user_ids], "viewer_id": str(viewer_id) if viewer_id else None},
        )
        return {uuid.UUID(c["user_id"]): Card.model_validate(c) for c in data}


class AuthClient:
    def __init__(self, client: InternalClient) -> None:
        self._client = client

    async def user_exists(self, user_id: uuid.UUID) -> bool:
        return await self._client.request("GET", f"/internal/users/{user_id}", allow_404=True) is not None

    async def block_user(self, user_id: uuid.UUID, admin_id: str, duration: str) -> None:
        await self._client.request("POST", f"/internal/users/{user_id}/block", json={"duration": duration},
                                   params={"admin_id": admin_id})
