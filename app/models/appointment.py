"""Appointment model and its lifecycle status."""

from datetime import datetime
from enum import StrEnum

from sqlmodel import Field, Relationship

from app.models.base import TimestampedEntity
from app.models.customer import Customer
from app.models.provider import Provider
from app.models.service import Service


class AppointmentStatus(StrEnum):
    # Member names intentionally match the stored values: SQLAlchemy persists
    # enum names, and existing databases/migrations use the lowercase labels.
    booked = "booked"
    cancelled = "cancelled"
    completed = "completed"
    no_show = "no_show"


#: Statuses an appointment can no longer leave.
TERMINAL_STATUSES = frozenset(
    {
        AppointmentStatus.cancelled,
        AppointmentStatus.completed,
        AppointmentStatus.no_show,
    }
)


class Appointment(TimestampedEntity, table=True):
    __tablename__ = "appointments"

    provider_id: int = Field(foreign_key="providers.id", index=True)
    service_id: int = Field(foreign_key="services.id", index=True)
    customer_id: int = Field(foreign_key="customers.id", index=True)
    # Naive UTC, see app.models.base module docstring.
    starts_at: datetime = Field(index=True)
    ends_at: datetime = Field(index=True)
    status: AppointmentStatus = Field(default=AppointmentStatus.booked, index=True)
    notes: str | None = Field(default=None, max_length=2000)

    provider: Provider | None = Relationship(back_populates="appointments")
    service: Service | None = Relationship(back_populates="appointments")
    customer: Customer | None = Relationship(back_populates="appointments")
