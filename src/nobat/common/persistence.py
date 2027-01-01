"""Persistence helpers shared by the service modules."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlmodel import Session, SQLModel

from nobat.common.models import TimestampedEntity
from nobat.errors import NotFoundError


def begin_write_transaction(session: Session) -> None:
    """Take the database write lock before a check-then-write sequence.

    PostgreSQL callers additionally lock the relevant row with
    ``SELECT ... FOR UPDATE``.  SQLite has no row locks, and its default
    deferred transaction lets two sessions both pass a read-only overlap
    check before either writes; ``BEGIN IMMEDIATE`` acquires the reserved
    write lock up front, so the second writer waits and then re-checks
    against the first writer's committed state.

    Call this before reading anything the check depends on.  Any read
    transaction already open on the session is rolled back first (callers
    must not hold uncommitted changes), because SQLite cannot upgrade a
    deferred transaction to ``BEGIN IMMEDIATE`` in place.
    """
    if session.get_bind().dialect.name != "sqlite":
        return
    if session.in_transaction():
        session.rollback()
    session.execute(text("BEGIN IMMEDIATE"))


def get_required[ModelT: SQLModel](
    session: Session, model: type[ModelT], item_id: int, label: str
) -> ModelT:
    """Return the row with ``item_id`` or raise :class:`NotFoundError`."""
    item = session.get(model, item_id)
    if item is None:
        raise NotFoundError(label)
    return item


def save[ModelT: SQLModel](session: Session, item: ModelT) -> ModelT:
    """Add, commit, and refresh ``item``; returns the persisted row."""
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def apply_updates[ModelT: SQLModel](
    session: Session, item: ModelT, changes: dict[str, Any]
) -> ModelT:
    """Apply a partial update (already filtered to set fields) and save."""
    for field, value in changes.items():
        setattr(item, field, value)
    if isinstance(item, TimestampedEntity):
        item.touch()
    return save(session, item)
