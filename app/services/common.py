"""Persistence helpers shared by the service modules."""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, SQLModel

from app.errors import NotFoundError
from app.models.base import TimestampedEntity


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
