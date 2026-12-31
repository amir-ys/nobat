"""Database models for the appointment system.

Appointment start/end times are stored as naive datetimes in UTC (SQLite does
not preserve timezone information, and PostgreSQL ``timestamp`` columns behave
the same way through SQLModel).  All timezone conversion happens at the API
boundary: inputs must be timezone-aware, and responses expose both UTC and
provider-local times.
"""

import enum
from datetime import datetime, time, timezone
from typing import List, Optional

from sqlmodel import Field, Relationship, SQLModel


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (matching storage format)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AppointmentStatus(str, enum.Enum):
    booked = "booked"
    cancelled = "cancelled"
    completed = "completed"
    no_show = "no_show"


class Provider(SQLModel, table=True):
    __tablename__ = "providers"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    timezone: str = Field(default="Asia/Tehran", max_length=64)
    is_active: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    working_hours: List["WorkingHours"] = Relationship(back_populates="provider")
    appointments: List["Appointment"] = Relationship(back_populates="provider")


class Service(SQLModel, table=True):
    __tablename__ = "services"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    duration_minutes: int = Field(gt=0, le=24 * 60)
    price: Optional[float] = Field(default=None, ge=0)
    is_active: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    appointments: List["Appointment"] = Relationship(back_populates="service")


class WorkingHours(SQLModel, table=True):
    """A weekly recurring working block, in the provider's local timezone.

    ``weekday`` follows Python's convention: Monday=0 ... Sunday=6.
    """

    __tablename__ = "working_hours"

    id: Optional[int] = Field(default=None, primary_key=True)
    provider_id: int = Field(foreign_key="providers.id", index=True)
    weekday: int = Field(ge=0, le=6, index=True)
    start_time: time
    end_time: time

    provider: Optional[Provider] = Relationship(back_populates="working_hours")


class Customer(SQLModel, table=True):
    __tablename__ = "customers"

    id: Optional[int] = Field(default=None, primary_key=True)
    full_name: str = Field(min_length=1, max_length=200)
    phone: str = Field(index=True, unique=True, min_length=3, max_length=32)
    email: Optional[str] = Field(default=None, max_length=320)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    appointments: List["Appointment"] = Relationship(back_populates="customer")


class Appointment(SQLModel, table=True):
    __tablename__ = "appointments"

    id: Optional[int] = Field(default=None, primary_key=True)
    provider_id: int = Field(foreign_key="providers.id", index=True)
    service_id: int = Field(foreign_key="services.id", index=True)
    customer_id: int = Field(foreign_key="customers.id", index=True)
    # Naive UTC, see module docstring.
    starts_at: datetime = Field(index=True)
    ends_at: datetime = Field(index=True)
    status: AppointmentStatus = Field(default=AppointmentStatus.booked, index=True)
    notes: Optional[str] = Field(default=None, max_length=2000)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    provider: Optional[Provider] = Relationship(back_populates="appointments")
    service: Optional[Service] = Relationship(back_populates="appointments")
    customer: Optional[Customer] = Relationship(back_populates="appointments")


__all__ = [
    "Appointment",
    "AppointmentStatus",
    "Customer",
    "Provider",
    "Service",
    "WorkingHours",
    "utcnow",
]
