"""Nobat appointment API entry point.

Run locally with::

    uv run fastapi dev src/nobat/main.py

or in production (after ``alembic upgrade head``)::

    AUTO_CREATE_TABLES=false uv run fastapi run src/nobat/main.py --port 80
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from nobat.appointments import router as appointments_router
from nobat.catalog import router as catalog_router
from nobat.config import APP_DESCRIPTION, APP_NAME, APP_VERSION, get_settings
from nobat.customers import router as customers_router
from nobat.database import init_db, make_engine
from nobat.errors import DomainError
from nobat.web.router import register_frontend


def create_app(database_url: str | None = None) -> FastAPI:
    """Build the FastAPI application.

    ``database_url`` overrides the configured URL (used by tests).
    """
    settings = get_settings()
    engine = make_engine(database_url or settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if settings.auto_create_tables:
            init_db(engine)
        yield

    docs = settings.docs_enabled
    app = FastAPI(
        title=APP_NAME,
        description=APP_DESCRIPTION,
        version=APP_VERSION,
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.state.engine = engine
    app.state.settings = settings

    @app.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.get("/health", tags=["health"], summary="Liveness check")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ping", tags=["health"], summary="Ping")
    def ping() -> dict[str, str]:
        return {"message": "pong"}

    app.include_router(catalog_router.router)
    app.include_router(customers_router.router)
    app.include_router(appointments_router.router)
    register_frontend(app)
    return app


app = create_app()
