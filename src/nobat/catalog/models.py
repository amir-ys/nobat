"""Provider and weekly working-hours models."""

from datetime import time
from typing import TYPE_CHECKING, List

from sqlmodel import Field, Relationship

from nobat.common.models import BaseEntity, TimestampedEntity
from nobat.config import DEFAULT_TIMEZONE

if TYPE_CHECKING:
    from nobat.appointments.models import Appointment


class Provider(TimestampedEntity, table=True):
    __tablename__ = "providers"

    name: str = Field(index=True, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    timezone: str = Field(default=DEFAULT_TIMEZONE, max_length=64)
    is_active: bool = Field(default=True, index=True)

    working_hours: List["WorkingHours"] = Relationship(back_populates="provider")
    appointments: List["Appointment"] = Relationship(back_populates="provider")


class WorkingHours(BaseEntity, table=True):
    """A weekly recurring working block, in the provider's local timezone.

    ``weekday`` follows Python's convention: Monday=0 ... Sunday=6.
    """

    __tablename__ = "working_hours"

    provider_id: int = Field(foreign_key="providers.id", index=True)
    weekday: int = Field(ge=0, le=6, index=True)
    start_time: time
    end_time: time

    provider: Provider | None = Relationship(back_populates="working_hours")


MAX_DURATION_MINUTES = 24 * 60


class Service(TimestampedEntity, table=True):
    __tablename__ = "services"

    name: str = Field(index=True, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    duration_minutes: int = Field(gt=0, le=MAX_DURATION_MINUTES)
    price: float | None = Field(default=None, ge=0)
    is_active: bool = Field(default=True, index=True)

    appointments: List["Appointment"] = Relationship(back_populates="service")
