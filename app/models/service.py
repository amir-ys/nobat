"""Bookable service model."""

from typing import TYPE_CHECKING, List

from sqlmodel import Field, Relationship

from app.models.base import TimestampedEntity

if TYPE_CHECKING:
    from app.models.appointment import Appointment

MAX_DURATION_MINUTES = 24 * 60


class Service(TimestampedEntity, table=True):
    __tablename__ = "services"

    name: str = Field(index=True, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    duration_minutes: int = Field(gt=0, le=MAX_DURATION_MINUTES)
    price: float | None = Field(default=None, ge=0)
    is_active: bool = Field(default=True, index=True)

    appointments: List["Appointment"] = Relationship(back_populates="service")
