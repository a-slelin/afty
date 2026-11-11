"""HTTP-клиент для межсервисных вызовов /internal/*."""

import logging
from typing import Any

import httpx

from affinity_common.errors import AppError, ServiceUnavailable

logger = logging.getLogger(__name__)


class InternalClient:
    def __init__(self, base_url: str, token: str, timeout: float, service_name: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._service_name = service_name
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
                headers={"X-Internal-Token": self._token},
            )
        return self._client

    async def request(
        self, method: str, path: str, *, json: Any = None, params: dict | None = None, allow_404: bool = False
    ) -> Any:
        """JSON-ответ сервиса; None при 404 (если allow_404) или пустом теле."""
        try:
            response = await self._get_client().request(method, path, json=json, params=params)
        except httpx.HTTPError as exc:
            logger.warning("%s %s%s failed: %s", method, self._service_name, path, exc)
            raise ServiceUnavailable(f"Сервис {self._service_name} недоступен") from exc
        if response.status_code == 404 and allow_404:
            return None
        if response.status_code >= 500:
            raise ServiceUnavailable(f"Сервис {self._service_name} вернул ошибку")
        if response.status_code >= 400:
            try:
                body = response.json()
                if isinstance(body, dict):
                    detail = body.get("detail", response.text)
                    code = body.get("error", "upstream_error")
                else:
                    detail, code = response.text, "upstream_error"
            except ValueError:
                detail, code = response.text, "upstream_error"
            raise AppError(response.status_code, code, str(detail))
        if not response.content:
            return None
        return response.json()

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
