"""Availability and appointment endpoints (thin)."""

from __future__ import annotations

from datetime import UTC, date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from nobat.appointments import service as appointments
from nobat.appointments.models import Appointment, AppointmentStatus
from nobat.appointments.schemas import (
    AppointmentCancel,
    AppointmentCreate,
    AppointmentOut,
    AppointmentPublicOut,
    AppointmentReschedule,
    AppointmentStatusUpdate,
    AvailabilityOut,
    SlotOut,
)
from nobat.auth.dependencies import is_admin, require_admin
from nobat.common.pagination import DEFAULT_PAGE_SIZE, LimitQuery, OffsetQuery
from nobat.database import SessionDep

router = APIRouter(tags=["appointments"])

#: Admins see the full appointment (incl. customer); everyone else gets
#: the restricted shape without any stored customer profile.
AppointmentResponse = AppointmentOut | AppointmentPublicOut


def _respond(appointment: Appointment, *, admin: bool) -> AppointmentResponse:
    if admin:
        return AppointmentOut.from_appointment(appointment)
    return AppointmentPublicOut.from_appointment(appointment)


@router.get(
    "/availability", response_model=AvailabilityOut, summary="Get free slots for a day"
)
def get_availability(
    session: SessionDep,
    provider_id: Annotated[int, Query()],
    service_id: Annotated[int, Query()],
    day: Annotated[date, Query(alias="date", description="Local date, YYYY-MM-DD")],
) -> AvailabilityOut:
    availability = appointments.get_availability(session, provider_id, service_id, day)
    return AvailabilityOut(
        provider_id=availability.provider.id,
        service_id=availability.service.id,
        date=availability.day,
        timezone=availability.provider.timezone,
        slots=[
            SlotOut(
                starts_at=slot.starts_at,
                ends_at=slot.ends_at,
                starts_at_utc=slot.starts_at.astimezone(UTC),
            )
            for slot in availability.slots
        ],
    )


@router.post(
    "/appointments",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book an appointment",
)
def create_appointment(
    payload: AppointmentCreate, request: Request, session: SessionDep
) -> AppointmentResponse:
    appointment = appointments.book_appointment(session, payload)
    return _respond(appointment, admin=is_admin(request))


@router.get(
    "/appointments",
    response_model=list[AppointmentOut],
    dependencies=[Depends(require_admin)],
    summary="List appointments (admin)",
)
def list_appointments(
    session: SessionDep,
    provider_id: Annotated[int | None, Query()] = None,
    service_id: Annotated[int | None, Query()] = None,
    status_filter: Annotated[AppointmentStatus | None, Query(alias="status")] = None,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = 0,
) -> list[AppointmentOut]:
    found = appointments.list_appointments(
        session,
        provider_id=provider_id,
        service_id=service_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return [AppointmentOut.from_appointment(item) for item in found]


@router.get(
    "/appointments/{appointment_id}",
    response_model=AppointmentOut,
    dependencies=[Depends(require_admin)],
    summary="Get an appointment (admin)",
)
def get_appointment(appointment_id: int, session: SessionDep) -> AppointmentOut:
    appointment = appointments.get_appointment(session, appointment_id)
    return AppointmentOut.from_appointment(appointment)


@router.post(
    "/appointments/{appointment_id}/cancel",
    response_model=AppointmentResponse,
    summary="Cancel an appointment",
)
def cancel_appointment(
    appointment_id: int,
    payload: AppointmentCancel,
    request: Request,
    session: SessionDep,
) -> AppointmentResponse:
    admin = is_admin(request)
    appointment = appointments.cancel_appointment(
        session,
        appointment_id,
        admin=admin,
        phone=payload.phone,
    )
    return _respond(appointment, admin=admin)


@router.post(
    "/appointments/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    summary="Reschedule an appointment",
)
def reschedule_appointment(
    appointment_id: int,
    payload: AppointmentReschedule,
    request: Request,
    session: SessionDep,
) -> AppointmentResponse:
    admin = is_admin(request)
    appointment = appointments.reschedule_appointment(
        session,
        appointment_id,
        payload.starts_at,
        admin=admin,
        phone=payload.phone,
    )
    return _respond(appointment, admin=admin)


@router.patch(
    "/appointments/{appointment_id}/status",
    response_model=AppointmentOut,
    dependencies=[Depends(require_admin)],
    summary="Set appointment status (admin)",
)
def update_appointment_status(
    appointment_id: int,
    payload: AppointmentStatusUpdate,
    session: SessionDep,
) -> AppointmentOut:
    appointment = appointments.set_appointment_status(
        session, appointment_id, payload.status
    )
    return AppointmentOut.from_appointment(appointment)
