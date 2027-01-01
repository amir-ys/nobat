"""Shared model building blocks.

Appointment start/end times are stored as naive datetimes in UTC (SQLite does
not preserve timezone information, and PostgreSQL ``timestamp`` columns behave
the same way through SQLModel).  All timezone conversion happens at the API
boundary: inputs must be timezone-aware, and responses expose both UTC and
provider-local times.
"""

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (matching storage format)."""
    return datetime.now(UTC).replace(tzinfo=None)


class BaseEntity(SQLModel):
    """A table row with a surrogate primary key."""

    id: int | None = Field(default=None, primary_key=True)


class TimestampedEntity(BaseEntity):
    """A table row that tracks creation and last-update times (naive UTC)."""

    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    def touch(self) -> None:
        """Mark the row as just updated."""
        self.updated_at = utcnow()
