"""Availability and appointment endpoints (thin)."""

from __future__ import annotations

from datetime import UTC, date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.database import SessionDep
from app.models import AppointmentStatus
from app.schemas import (
    AppointmentCancel,
    AppointmentCreate,
    AppointmentOut,
    AppointmentReschedule,
    AppointmentStatusUpdate,
    AvailabilityOut,
    SlotOut,
)
from app.security import is_admin, require_admin
from app.services import appointments

router = APIRouter(tags=["appointments"])


@router.get("/availability", response_model=AvailabilityOut)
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
    response_model=AppointmentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_appointment(
    payload: AppointmentCreate, session: SessionDep
) -> AppointmentOut:
    appointment = appointments.book_appointment(session, payload)
    return AppointmentOut.from_appointment(appointment)


@router.get(
    "/appointments",
    response_model=list[AppointmentOut],
    dependencies=[Depends(require_admin)],
)
def list_appointments(
    session: SessionDep,
    provider_id: Annotated[int | None, Query()] = None,
    service_id: Annotated[int | None, Query()] = None,
    status_filter: Annotated[AppointmentStatus | None, Query(alias="status")] = None,
) -> list[AppointmentOut]:
    found = appointments.list_appointments(
        session,
        provider_id=provider_id,
        service_id=service_id,
        status=status_filter,
    )
    return [AppointmentOut.from_appointment(item) for item in found]


@router.get(
    "/appointments/{appointment_id}",
    response_model=AppointmentOut,
    dependencies=[Depends(require_admin)],
)
def get_appointment(appointment_id: int, session: SessionDep) -> AppointmentOut:
    appointment = appointments.get_appointment(session, appointment_id)
    return AppointmentOut.from_appointment(appointment)


@router.post("/appointments/{appointment_id}/cancel", response_model=AppointmentOut)
def cancel_appointment(
    appointment_id: int,
    payload: AppointmentCancel,
    request: Request,
    session: SessionDep,
) -> AppointmentOut:
    appointment = appointments.cancel_appointment(
        session,
        appointment_id,
        admin=is_admin(request),
        phone=payload.phone,
    )
    return AppointmentOut.from_appointment(appointment)


@router.post(
    "/appointments/{appointment_id}/reschedule",
    response_model=AppointmentOut,
)
def reschedule_appointment(
    appointment_id: int,
    payload: AppointmentReschedule,
    request: Request,
    session: SessionDep,
) -> AppointmentOut:
    appointment = appointments.reschedule_appointment(
        session,
        appointment_id,
        payload.starts_at,
        admin=is_admin(request),
        phone=payload.phone,
    )
    return AppointmentOut.from_appointment(appointment)


@router.patch(
    "/appointments/{appointment_id}/status",
    response_model=AppointmentOut,
    dependencies=[Depends(require_admin)],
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
