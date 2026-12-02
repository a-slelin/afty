import uuid

from affinity_common.http import InternalClient


class MatchingClient:
    def __init__(self, client: InternalClient) -> None:
        self._client = client

    async def is_blocked_between(self, a: uuid.UUID, b: uuid.UUID) -> bool:
        data = await self._client.request("GET", "/internal/blocks/between", params={"a": str(a), "b": str(b)})
        return bool(data["blocked"])
