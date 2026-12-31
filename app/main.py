"""Nobat appointment API entry point.

Run locally with::

    uv run fastapi dev app/main.py

or in production (after ``alembic upgrade head``)::

    AUTO_CREATE_TABLES=false uv run fastapi run app/main.py --port 80
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db, make_engine
from app.routes import appointments, catalog


def _auto_create_tables() -> bool:
    return os.getenv("AUTO_CREATE_TABLES", "true").strip().lower() not in {
        "0",
        "false",
        "no",
    }


def create_app(database_url: str | None = None) -> FastAPI:
    engine = make_engine(database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if _auto_create_tables():
            init_db(engine)
        yield

    app = FastAPI(
        title="Nobat",
        description="General appointment booking API",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.state.engine = engine

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ping", tags=["health"])
    def ping() -> dict[str, str]:
        return {"message": "pong"}

    app.include_router(catalog.router)
    app.include_router(appointments.router)
    return app


app = create_app()
