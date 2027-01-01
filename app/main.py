"""Nobat appointment API entry point.

Run locally with::

    uv run fastapi dev app/main.py

or in production (after ``alembic upgrade head``)::

    AUTO_CREATE_TABLES=false uv run fastapi run app/main.py --port 80
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.appointments import router as appointments_router
from app.catalog import router as catalog_router
from app.config import APP_DESCRIPTION, APP_NAME, APP_VERSION, get_settings
from app.customers import router as customers_router
from app.database import init_db, make_engine
from app.errors import DomainError
from app.web.router import register_frontend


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

    app = FastAPI(
        title=APP_NAME,
        description=APP_DESCRIPTION,
        version=APP_VERSION,
        lifespan=lifespan,
    )
    app.state.engine = engine
    app.state.settings = settings

    @app.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ping", tags=["health"])
    def ping() -> dict[str, str]:
        return {"message": "pong"}

    app.include_router(catalog_router.router)
    app.include_router(customers_router.router)
    app.include_router(appointments_router.router)
    register_frontend(app)
    return app


app = create_app()
