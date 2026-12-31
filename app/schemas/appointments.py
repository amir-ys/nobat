"""Appointment and availability schemas."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from app.models import Appointment, AppointmentStatus
from app.schemas.catalog import CustomerIn, CustomerOut
from app.schemas.common import AwareDatetime, Description

_PHONE_DESCRIPTION = "Customer phone; required unless an admin API key is sent"


class AppointmentCreate(BaseModel):
    provider_id: int
    service_id: int
    starts_at: AwareDatetime = Field(
        description="Timezone-aware start time, e.g. 2027-01-04T10:00:00+03:30"
    )
    customer: CustomerIn
    notes: Description | None = None


class AppointmentCancel(BaseModel):
    phone: str | None = Field(default=None, description=_PHONE_DESCRIPTION)


class AppointmentReschedule(BaseModel):
    starts_at: AwareDatetime
    phone: str | None = Field(default=None, description=_PHONE_DESCRIPTION)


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
    def from_appointment(cls, appointment: Appointment) -> AppointmentOut:
        """Build the response shape, adding provider-local times."""
        if appointment.id is None or appointment.customer is None:
            raise ValueError("Appointment must be persisted with a customer")
        tz_name = appointment.provider.timezone if appointment.provider else "UTC"
        tz = ZoneInfo(tz_name)
        starts_utc = appointment.starts_at.replace(tzinfo=UTC)
        ends_utc = appointment.ends_at.replace(tzinfo=UTC)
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
            created_at=appointment.created_at.replace(tzinfo=UTC),
            updated_at=appointment.updated_at.replace(tzinfo=UTC),
        )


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
