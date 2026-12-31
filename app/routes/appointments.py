"""Availability and appointment endpoints."""

from __future__ import annotations

from datetime import date, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlmodel import Session, select

from app.booking import available_slots, validate_booking_window
from app.database import get_session
from app.models import (
    Appointment,
    AppointmentStatus,
    Customer,
    Provider,
    Service,
    utcnow,
)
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

router = APIRouter(tags=["appointments"])

_TERMINAL = {
    AppointmentStatus.cancelled,
    AppointmentStatus.completed,
    AppointmentStatus.no_show,
}


def _get_or_404(session: Session, model, item_id: int, label: str):
    item = session.get(model, item_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found"
        )
    return item


def _active_or_422(item, label: str) -> None:
    if not item.is_active:
        raise HTTPException(
            status_code=422,
            detail=f"{label} is not active",
        )


def _authorize_change(
    request: Request, appointment: Appointment, phone: str | None
) -> None:
    """Admins may change any appointment; customers must prove their phone."""
    if is_admin(request):
        return
    customer = appointment.customer
    if phone and customer and phone == customer.phone:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Admin API key or the customer's phone number is required",
    )


@router.get("/availability", response_model=AvailabilityOut)
def get_availability(
    provider_id: int = Query(...),
    service_id: int = Query(...),
    day: date = Query(..., alias="date", description="Local date, YYYY-MM-DD"),
    session: Session = Depends(get_session),
):
    provider = _get_or_404(session, Provider, provider_id, "Provider")
    service = _get_or_404(session, Service, service_id, "Service")
    _active_or_422(provider, "Provider")
    _active_or_422(service, "Service")
    slots = available_slots(session, provider, service, day)
    return AvailabilityOut(
        provider_id=provider.id,
        service_id=service.id,
        date=day,
        timezone=provider.timezone,
        slots=[
            SlotOut(
                starts_at=start,
                ends_at=end,
                starts_at_utc=start.astimezone(timezone.utc),
            )
            for start, end in slots
        ],
    )


@router.post(
    "/appointments",
    response_model=AppointmentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_appointment(
    payload: AppointmentCreate, session: Session = Depends(get_session)
):
    provider = _get_or_404(session, Provider, payload.provider_id, "Provider")
    service = _get_or_404(session, Service, payload.service_id, "Service")
    _active_or_422(provider, "Provider")
    _active_or_422(service, "Service")

    starts_utc, ends_utc = validate_booking_window(
        session, provider, service, payload.starts_at
    )

    customer = session.exec(
        select(Customer).where(Customer.phone == payload.customer.phone)
    ).first()
    if customer is None:
        customer = Customer(**payload.customer.model_dump())
        session.add(customer)
        session.flush()
    else:
        customer.full_name = payload.customer.full_name
        if payload.customer.email:
            customer.email = payload.customer.email
        customer.updated_at = utcnow()
        session.add(customer)

    appointment = Appointment(
        provider_id=provider.id,
        service_id=service.id,
        customer_id=customer.id,
        starts_at=starts_utc,
        ends_at=ends_utc,
        status=AppointmentStatus.booked,
        notes=payload.notes,
    )
    session.add(appointment)
    session.commit()
    session.refresh(appointment)
    return AppointmentOut.from_appointment(appointment)


@router.get(
    "/appointments",
    response_model=list[AppointmentOut],
    dependencies=[Depends(require_admin)],
)
def list_appointments(
    provider_id: int | None = Query(default=None),
    service_id: int | None = Query(default=None),
    status_filter: AppointmentStatus | None = Query(default=None, alias="status"),
    session: Session = Depends(get_session),
):
    statement = select(Appointment).order_by(Appointment.starts_at)
    if provider_id is not None:
        statement = statement.where(Appointment.provider_id == provider_id)
    if service_id is not None:
        statement = statement.where(Appointment.service_id == service_id)
    if status_filter is not None:
        statement = statement.where(Appointment.status == status_filter)
    appointments = session.exec(statement).all()
    return [AppointmentOut.from_appointment(item) for item in appointments]


@router.get(
    "/appointments/{appointment_id}",
    response_model=AppointmentOut,
    dependencies=[Depends(require_admin)],
)
def get_appointment(appointment_id: int, session: Session = Depends(get_session)):
    appointment = _get_or_404(session, Appointment, appointment_id, "Appointment")
    return AppointmentOut.from_appointment(appointment)


@router.post("/appointments/{appointment_id}/cancel", response_model=AppointmentOut)
def cancel_appointment(
    appointment_id: int,
    payload: AppointmentCancel,
    request: Request,
    session: Session = Depends(get_session),
):
    appointment = _get_or_404(session, Appointment, appointment_id, "Appointment")
    _authorize_change(request, appointment, payload.phone)
    if appointment.status == AppointmentStatus.cancelled:
        return AppointmentOut.from_appointment(appointment)
    if appointment.status in _TERMINAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A {appointment.status.value} appointment cannot be cancelled",
        )
    appointment.status = AppointmentStatus.cancelled
    appointment.updated_at = utcnow()
    session.add(appointment)
    session.commit()
    session.refresh(appointment)
    return AppointmentOut.from_appointment(appointment)


@router.post(
    "/appointments/{appointment_id}/reschedule", response_model=AppointmentOut
)
def reschedule_appointment(
    appointment_id: int,
    payload: AppointmentReschedule,
    request: Request,
    session: Session = Depends(get_session),
):
    appointment = _get_or_404(session, Appointment, appointment_id, "Appointment")
    _authorize_change(request, appointment, payload.phone)
    if appointment.status != AppointmentStatus.booked:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a booked appointment can be rescheduled",
        )
    provider = _get_or_404(session, Provider, appointment.provider_id, "Provider")
    service = _get_or_404(session, Service, appointment.service_id, "Service")
    starts_utc, ends_utc = validate_booking_window(
        session,
        provider,
        service,
        payload.starts_at,
        exclude_appointment_id=appointment.id,
    )
    appointment.starts_at = starts_utc
    appointment.ends_at = ends_utc
    appointment.updated_at = utcnow()
    session.add(appointment)
    session.commit()
    session.refresh(appointment)
    return AppointmentOut.from_appointment(appointment)


@router.patch(
    "/appointments/{appointment_id}/status",
    response_model=AppointmentOut,
    dependencies=[Depends(require_admin)],
)
def update_appointment_status(
    appointment_id: int,
    payload: AppointmentStatusUpdate,
    session: Session = Depends(get_session),
):
    appointment = _get_or_404(session, Appointment, appointment_id, "Appointment")
    if appointment.status == payload.status:
        return AppointmentOut.from_appointment(appointment)
    if appointment.status in _TERMINAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot change a {appointment.status.value} appointment "
                f"to {payload.status.value}"
            ),
        )
    # From "booked" every other status is a valid transition.
    appointment.status = payload.status
    appointment.updated_at = utcnow()
    session.add(appointment)
    session.commit()
    session.refresh(appointment)
    return AppointmentOut.from_appointment(appointment)
