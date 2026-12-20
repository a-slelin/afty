import uuid

from affinity_common.http import InternalClient

from app.schemas.matching import Card


class ProfileClient:
    def __init__(self, client: InternalClient) -> None:
        self._client = client

    async def feed(self, user_id: uuid.UUID, exclude: set[uuid.UUID], limit: int) -> list[Card]:
        data = await self._client.request(
            "POST",
            "/internal/feed",
            json={"user_id": str(user_id), "exclude": [str(u) for u in exclude], "limit": limit},
        )
        return [Card.model_validate(c) for c in data]

    async def card(self, user_id: uuid.UUID) -> dict | None:
        return await self._client.request("GET", f"/internal/profiles/{user_id}", allow_404=True)

    async def cards(self, user_ids: list[uuid.UUID], viewer_id: uuid.UUID | None = None) -> dict[uuid.UUID, Card]:
        if not user_ids:
            return {}
        data = await self._client.request(
            "POST",
            "/internal/profiles/cards",
            json={"user_ids": [str(u) for u in user_ids], "viewer_id": str(viewer_id) if viewer_id else None},
        )
        return {uuid.UUID(c["user_id"]): Card.model_validate(c) for c in data}

    async def compatibility(self, a: uuid.UUID, b: uuid.UUID) -> int | None:
        data = await self._client.request("GET", "/internal/compatibility", params={"a": str(a), "b": str(b)})
        return data["compatibility"]
