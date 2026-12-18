import logging
import uuid

from affinity_common.errors import AppError
from affinity_common.http import InternalClient

logger = logging.getLogger(__name__)


class ChatClient:
    def __init__(self, client: InternalClient) -> None:
        self._client = client

    async def delete_chat(self, match_id: uuid.UUID) -> None:
        """Удаляет переписку закрытого мэтча. Не критично: при сбое чат и так недоступен без мэтча."""
        try:
            await self._client.request("DELETE", f"/internal/chats/by-match/{match_id}")
        except AppError as exc:
            logger.warning("chat cleanup for match %s failed: %s", match_id, exc.detail)
