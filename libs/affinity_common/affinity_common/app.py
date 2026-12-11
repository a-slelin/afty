"""Фабрика FastAPI-приложения с общими настройками для всех сервисов."""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from affinity_common.errors import register_error_handlers


def create_service_app(
    *,
    name: str,
    prefix: str,
    description: str,
    on_startup: Callable | None = None,
    on_shutdown: Callable | None = None,
) -> FastAPI:
    """Swagger каждого сервиса доступен по /{prefix}/docs (через шлюз: /api/{prefix}/docs)."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if on_startup is not None:
            await on_startup()
        try:
            yield
        finally:
            if on_shutdown is not None:
                await on_shutdown()

    app = FastAPI(
        title=name,
        description=description,
        version="0.1.0",
        docs_url=f"/{prefix}/docs",
        redoc_url=None,
        openapi_url=f"/{prefix}/openapi.json",
        lifespan=lifespan,
    )
    register_error_handlers(app)

    @app.get("/health", include_in_schema=False)
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
