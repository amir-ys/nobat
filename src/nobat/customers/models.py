"""Customer model."""

from typing import TYPE_CHECKING, List

from sqlmodel import Field, Relationship

from nobat.common.models import TimestampedEntity

if TYPE_CHECKING:
    from nobat.appointments.models import Appointment


class Customer(TimestampedEntity, table=True):
    __tablename__ = "customers"

    full_name: str = Field(min_length=1, max_length=200)
    phone: str = Field(index=True, unique=True, min_length=3, max_length=32)
    email: str | None = Field(default=None, max_length=320)

    appointments: List["Appointment"] = Relationship(back_populates="customer")
