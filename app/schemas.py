"""Request/response schemas for the appointment API."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import Appointment, AppointmentStatus

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Unknown timezone: {value}") from exc
    return value


def _validate_email(value: str | None) -> str | None:
    if value is not None and not _EMAIL_RE.match(value):
        raise ValueError("Invalid email address")
    return value


# --------------------------------------------------------------------------- #
# Providers
# --------------------------------------------------------------------------- #
class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    timezone: str = Field(default="Asia/Tehran", max_length=64)
    is_active: bool = True

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str) -> str:
        return _validate_timezone(value)


class ProviderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    timezone: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str | None) -> str | None:
        return _validate_timezone(value) if value is not None else value


class ProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    timezone: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------------------------------- #
# Services
# --------------------------------------------------------------------------- #
class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    duration_minutes: int = Field(gt=0, le=24 * 60)
    price: float | None = Field(default=None, ge=0)
    is_active: bool = True


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    duration_minutes: int | None = Field(default=None, gt=0, le=24 * 60)
    price: float | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    duration_minutes: int
    price: float | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------------------------------- #
# Working hours
# --------------------------------------------------------------------------- #
class WorkingHoursCreate(BaseModel):
    weekday: int = Field(ge=0, le=6, description="Monday=0 ... Sunday=6")
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def _check_order(self) -> "WorkingHoursCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class WorkingHoursOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider_id: int
    weekday: int
    start_time: time
    end_time: time


# --------------------------------------------------------------------------- #
# Customers
# --------------------------------------------------------------------------- #
class CustomerIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=3, max_length=32)
    email: str | None = Field(default=None, max_length=320)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        return _validate_email(value)


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    phone: str
    email: str | None
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------------------------------- #
# Appointments
# --------------------------------------------------------------------------- #
class AppointmentCreate(BaseModel):
    provider_id: int
    service_id: int
    starts_at: datetime = Field(
        description="Timezone-aware start time, e.g. 2027-01-04T10:00:00+03:30"
    )
    customer: CustomerIn
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("starts_at")
    @classmethod
    def _must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("starts_at must include a timezone offset")
        return value


class AppointmentCancel(BaseModel):
    phone: str | None = Field(
        default=None,
        description="Customer phone; required unless an admin API key is sent",
    )


class AppointmentReschedule(BaseModel):
    starts_at: datetime
    phone: str | None = Field(
        default=None,
        description="Customer phone; required unless an admin API key is sent",
    )

    @field_validator("starts_at")
    @classmethod
    def _must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("starts_at must include a timezone offset")
        return value


class AppointmentStatusUpdate(BaseModel):
    status: AppointmentStatus


class AppointmentOut(BaseModel):
    id: int
    provider_id: int
    service_id: int
    customer: CustomerOut
    starts_at: datetime  # UTC
    ends_at: datetime  # UTC
    starts_at_local: datetime  # provider timezone
    ends_at_local: datetime  # provider timezone
    provider_timezone: str
    status: AppointmentStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_appointment(cls, appointment: Appointment) -> "AppointmentOut":
        provider = appointment.provider
        tz_name = provider.timezone if provider else "UTC"
        tz = ZoneInfo(tz_name)
        starts_utc = appointment.starts_at.replace(tzinfo=timezone.utc)
        ends_utc = appointment.ends_at.replace(tzinfo=timezone.utc)
        return cls(
            id=appointment.id,
            provider_id=appointment.provider_id,
            service_id=appointment.service_id,
            customer=CustomerOut.model_validate(appointment.customer),
            starts_at=starts_utc,
            ends_at=ends_utc,
            starts_at_local=starts_utc.astimezone(tz),
            ends_at_local=ends_utc.astimezone(tz),
            provider_timezone=tz_name,
            status=appointment.status,
            notes=appointment.notes,
            created_at=appointment.created_at.replace(tzinfo=timezone.utc),
            updated_at=appointment.updated_at.replace(tzinfo=timezone.utc),
        )


# --------------------------------------------------------------------------- #
# Availability
# --------------------------------------------------------------------------- #
class SlotOut(BaseModel):
    starts_at: datetime  # provider-local, with offset
    ends_at: datetime  # provider-local, with offset
    starts_at_utc: datetime


class AvailabilityOut(BaseModel):
    provider_id: int
    service_id: int
    date: date
    timezone: str
    slots: list[SlotOut]
