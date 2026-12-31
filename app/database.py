"""Database engine/session handling.

``DATABASE_URL`` selects the database (PostgreSQL in production).  Without it
the app falls back to a local SQLite file, which is convenient for development
and tests only.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

# Import models so their tables are registered on SQLModel.metadata.
from app import models  # noqa: F401

DEFAULT_DATABASE_URL = "sqlite:///./nobat.db"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL


def make_engine(database_url: str | None = None) -> Engine:
    url = database_url or get_database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


def init_db(engine: Engine) -> None:
    """Create tables if missing.

    This is a development convenience.  In production run
    ``alembic upgrade head`` instead and set ``AUTO_CREATE_TABLES=false``.
    """
    SQLModel.metadata.create_all(engine)


def get_session(request: Request) -> Iterator[Session]:
    engine: Engine = request.app.state.engine
    with Session(engine) as session:
        yield session
