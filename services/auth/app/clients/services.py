from affinity_common.http import InternalClient


class UserDataSync:
    """Синхронизация данных пользователя в остальных сервисах (удаление аккаунта, бан)."""

    def __init__(self, chat: InternalClient, matching: InternalClient, profile: InternalClient) -> None:
        self._chat = chat
        self._matching = matching
        self._profile = profile

    async def delete_user_data(self, user_id: str) -> None:
        # Порядок важен: chat узнаёт мэтчи пользователя у matching, поэтому идёт первым
        for client in (self._chat, self._matching, self._profile):
            await client.request("DELETE", f"/internal/users/{user_id}")

    async def set_banned(self, user_id: str, banned: bool) -> None:
        """Анкета забаненного пользователя пропадает из ленты и поиска."""
        await self._profile.request("PUT", f"/internal/users/{user_id}/ban", json={"banned": banned})
