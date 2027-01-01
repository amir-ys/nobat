"""Database engine/session handling.

The database URL comes from :mod:`app.config` (``DATABASE_URL`` env var,
PostgreSQL in production, local SQLite file by default).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

import nobat.models  # noqa: F401  (registers tables on SQLModel.metadata)


def make_engine(database_url: str) -> Engine:
    connect_args = (
        {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    )
    return create_engine(database_url, connect_args=connect_args)


def init_db(engine: Engine) -> None:
    """Create tables if missing.

    Development convenience only.  In production run ``alembic upgrade head``
    instead and set ``AUTO_CREATE_TABLES=false``.
    """
    SQLModel.metadata.create_all(engine)


def get_session(request: Request) -> Iterator[Session]:
    engine: Engine = request.app.state.engine
    with Session(engine) as session:
        yield session


#: FastAPI dependency providing a database session.
SessionDep = Annotated[Session, Depends(get_session)]
