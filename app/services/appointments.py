"""Availability lookup and the appointment lifecycle."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlmodel import Session, select

from app.errors import ConflictError, ForbiddenError, UnprocessableError
from app.models import (
    TERMINAL_STATUSES,
    Appointment,
    AppointmentStatus,
    Customer,
    Provider,
    Service,
)
from app.schemas import AppointmentCreate, CustomerIn
from app.services.booking_rules import Slot, available_slots, validate_booking_window
from app.services.catalog import get_provider, get_service
from app.services.common import get_required, save


@dataclass(frozen=True)
class Availability:
    """Free slots for one provider/service/date combination."""

    provider: Provider
    service: Service
    day: date
    slots: list[Slot]


def _require_active(item: Provider | Service, label: str) -> None:
    if not item.is_active:
        raise UnprocessableError(f"{label} is not active")


def _active_provider_and_service(
    session: Session, provider_id: int, service_id: int
) -> tuple[Provider, Service]:
    provider = get_provider(session, provider_id)
    service = get_service(session, service_id)
    _require_active(provider, "Provider")
    _require_active(service, "Service")
    return provider, service


def get_availability(
    session: Session, provider_id: int, service_id: int, day: date
) -> Availability:
    provider, service = _active_provider_and_service(session, provider_id, service_id)
    return Availability(
        provider=provider,
        service=service,
        day=day,
        slots=available_slots(session, provider, service, day),
    )


def _upsert_customer(session: Session, payload: CustomerIn) -> Customer:
    """Find the customer by phone, creating or refreshing the record."""
    customer = session.exec(
        select(Customer).where(Customer.phone == payload.phone)
    ).first()
    if customer is None:
        customer = Customer(**payload.model_dump())
        session.add(customer)
        session.flush()
        return customer
    customer.full_name = payload.full_name
    if payload.email:
        customer.email = payload.email
    customer.touch()
    session.add(customer)
    return customer


def book_appointment(session: Session, payload: AppointmentCreate) -> Appointment:
    provider, service = _active_provider_and_service(
        session, payload.provider_id, payload.service_id
    )
    starts_utc, ends_utc = validate_booking_window(
        session, provider, service, payload.starts_at
    )
    customer = _upsert_customer(session, payload.customer)
    appointment = Appointment(
        provider_id=provider.id,
        service_id=service.id,
        customer_id=customer.id,
        starts_at=starts_utc,
        ends_at=ends_utc,
        status=AppointmentStatus.booked,
        notes=payload.notes,
    )
    return save(session, appointment)


def list_appointments(
    session: Session,
    *,
    provider_id: int | None = None,
    service_id: int | None = None,
    status: AppointmentStatus | None = None,
) -> list[Appointment]:
    statement = select(Appointment).order_by(Appointment.starts_at)
    if provider_id is not None:
        statement = statement.where(Appointment.provider_id == provider_id)
    if service_id is not None:
        statement = statement.where(Appointment.service_id == service_id)
    if status is not None:
        statement = statement.where(Appointment.status == status)
    return list(session.exec(statement).all())


def get_appointment(session: Session, appointment_id: int) -> Appointment:
    return get_required(session, Appointment, appointment_id, "Appointment")


def _authorize_change(
    appointment: Appointment, *, admin: bool, phone: str | None
) -> None:
    """Admins may change any appointment; customers must prove their phone."""
    if admin:
        return
    customer = appointment.customer
    if phone and customer is not None and phone == customer.phone:
        return
    raise ForbiddenError("Admin API key or the customer's phone number is required")


def _change_status(
    session: Session, appointment: Appointment, status: AppointmentStatus
) -> Appointment:
    appointment.status = status
    appointment.touch()
    return save(session, appointment)


def cancel_appointment(
    session: Session,
    appointment_id: int,
    *,
    admin: bool,
    phone: str | None,
) -> Appointment:
    appointment = get_appointment(session, appointment_id)
    _authorize_change(appointment, admin=admin, phone=phone)
    if appointment.status == AppointmentStatus.cancelled:
        return appointment
    if appointment.status in TERMINAL_STATUSES:
        raise ConflictError(
            f"A {appointment.status.value} appointment cannot be cancelled"
        )
    return _change_status(session, appointment, AppointmentStatus.cancelled)


def reschedule_appointment(
    session: Session,
    appointment_id: int,
    starts_at: datetime,
    *,
    admin: bool,
    phone: str | None,
) -> Appointment:
    appointment = get_appointment(session, appointment_id)
    _authorize_change(appointment, admin=admin, phone=phone)
    if appointment.status != AppointmentStatus.booked:
        raise ConflictError("Only a booked appointment can be rescheduled")
    provider = get_provider(session, appointment.provider_id)
    service = get_service(session, appointment.service_id)
    starts_utc, ends_utc = validate_booking_window(
        session,
        provider,
        service,
        starts_at,
        exclude_appointment_id=appointment.id,
    )
    appointment.starts_at = starts_utc
    appointment.ends_at = ends_utc
    appointment.touch()
    return save(session, appointment)


def set_appointment_status(
    session: Session, appointment_id: int, status: AppointmentStatus
) -> Appointment:
    appointment = get_appointment(session, appointment_id)
    if appointment.status == status:
        return appointment
    if appointment.status in TERMINAL_STATUSES:
        raise ConflictError(
            f"Cannot change a {appointment.status.value} appointment to {status.value}"
        )
    # From "booked" every other status is a valid transition.
    return _change_status(session, appointment, status)
