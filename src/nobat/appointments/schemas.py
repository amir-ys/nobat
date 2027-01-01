"""Appointment and availability schemas."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from nobat.appointments.models import Appointment, AppointmentStatus
from nobat.common.schemas import AwareDatetime, Description, InputModel
from nobat.customers.schemas import CustomerIn, CustomerOut

_PHONE_DESCRIPTION = "Customer phone; required unless an admin API key is sent"


class AppointmentCreate(InputModel):
    provider_id: int
    service_id: int
    starts_at: AwareDatetime = Field(
        description="Timezone-aware start time, e.g. 2027-01-04T10:00:00+03:30"
    )
    customer: CustomerIn
    notes: Description | None = None


class AppointmentCancel(InputModel):
    phone: str | None = Field(default=None, description=_PHONE_DESCRIPTION)


class AppointmentReschedule(InputModel):
    starts_at: AwareDatetime
    phone: str | None = Field(default=None, description=_PHONE_DESCRIPTION)


class AppointmentStatusUpdate(InputModel):
    status: AppointmentStatus


class _AppointmentOutBase(BaseModel):
    """Appointment fields shared by the admin and public responses."""

    id: int
    provider_id: int
    service_id: int
    starts_at: datetime  # UTC
    ends_at: datetime  # UTC
    starts_at_local: datetime  # provider timezone
    ends_at_local: datetime  # provider timezone
    provider_timezone: str
    status: AppointmentStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def _common_fields(appointment: Appointment) -> dict[str, Any]:
        if appointment.id is None:
            raise ValueError("Appointment must be persisted")
        tz_name = appointment.provider.timezone if appointment.provider else "UTC"
        tz = ZoneInfo(tz_name)
        starts_utc = appointment.starts_at.replace(tzinfo=UTC)
        ends_utc = appointment.ends_at.replace(tzinfo=UTC)
        return {
            "id": appointment.id,
            "provider_id": appointment.provider_id,
            "service_id": appointment.service_id,
            "starts_at": starts_utc,
            "ends_at": ends_utc,
            "starts_at_local": starts_utc.astimezone(tz),
            "ends_at_local": ends_utc.astimezone(tz),
            "provider_timezone": tz_name,
            "status": appointment.status,
            "notes": appointment.notes,
            "created_at": appointment.created_at.replace(tzinfo=UTC),
            "updated_at": appointment.updated_at.replace(tzinfo=UTC),
        }


class AppointmentOut(_AppointmentOutBase):
    """Full appointment response, including the customer (admin only)."""

    customer: CustomerOut

    @classmethod
    def from_appointment(cls, appointment: Appointment) -> AppointmentOut:
        """Build the admin response shape, adding provider-local times."""
        if appointment.customer is None:
            raise ValueError("Appointment must be persisted with a customer")
        return cls(
            **cls._common_fields(appointment),
            customer=CustomerOut.model_validate(appointment.customer),
        )


class AppointmentPublicOut(_AppointmentOutBase):
    """Restricted appointment response for non-admin callers.

    Deliberately contains no customer profile at all: knowing a phone
    number must not let a caller read the stored name/email for it.
    """

    @classmethod
    def from_appointment(cls, appointment: Appointment) -> AppointmentPublicOut:
        """Build the public response shape, adding provider-local times."""
        return cls(**cls._common_fields(appointment))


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
