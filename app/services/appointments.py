"""Availability lookup and the appointment lifecycle.

Concurrency notes:

- Booking and rescheduling lock the provider row (``SELECT ... FOR
  UPDATE``) before the overlap check and hold it until commit, so two
  concurrent requests for the same provider cannot both pass the check
  and double-book a slot.  On SQLite the clause is omitted by the dialect
  and writers are serialized by the database write lock instead.
- Status transitions additionally use a conditional ``UPDATE ... WHERE
  status = <expected>`` and check the affected-row count, so a racing
  cancel/status change cannot overwrite a terminal state even where row
  locks are unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)
from app.models import (
    TERMINAL_STATUSES,
    Appointment,
    AppointmentStatus,
    Customer,
    Provider,
    Service,
    utcnow,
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


def _provider_lock_statement(provider_id: int) -> Select[tuple[Provider]]:
    """SELECT ... FOR UPDATE for one provider row (dialect permitting)."""
    return (
        select(Provider)
        .where(Provider.id == provider_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _lock_provider(session: Session, provider_id: int) -> Provider:
    """Lock the provider row for the rest of the transaction.

    Serializes booking/rescheduling writes per provider on PostgreSQL.
    ``populate_existing`` refreshes any stale identity-map copy.
    """
    provider = session.exec(_provider_lock_statement(provider_id)).first()
    if provider is None:
        raise NotFoundError("Provider")
    return provider


def _lock_appointment(session: Session, appointment_id: int) -> Appointment:
    """Lock the appointment row and refresh it from the database."""
    statement = (
        select(Appointment)
        .where(Appointment.id == appointment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    appointment = session.exec(statement).first()
    if appointment is None:
        raise NotFoundError("Appointment")
    return appointment


def _active_provider_and_service(
    session: Session,
    provider_id: int,
    service_id: int,
    *,
    lock_provider: bool = False,
) -> tuple[Provider, Service]:
    provider = (
        _lock_provider(session, provider_id)
        if lock_provider
        else get_provider(session, provider_id, include_inactive=True)
    )
    service = get_service(session, service_id, include_inactive=True)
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


def _customer_by_phone(session: Session, phone: str) -> Customer | None:
    return session.exec(select(Customer).where(Customer.phone == phone)).first()


def _get_or_create_customer(session: Session, payload: CustomerIn) -> Customer:
    """Find the customer by phone, creating the record if needed.

    An existing customer's stored name/email are never modified here:
    public booking must not let anyone who knows a phone number overwrite
    that customer's profile.  Creation runs in a savepoint so that losing
    a concurrent insert race (unique phone) reuses the winning row instead
    of failing the booking with HTTP 500.
    """
    customer = _customer_by_phone(session, payload.phone)
    if customer is not None:
        return customer
    customer = Customer(**payload.model_dump())
    try:
        with session.begin_nested():
            session.add(customer)
            session.flush()
    except IntegrityError:
        existing = _customer_by_phone(session, payload.phone)
        if existing is None:
            raise
        return existing
    return customer


def book_appointment(session: Session, payload: AppointmentCreate) -> Appointment:
    # Lock first: the overlap check and the insert must be atomic with
    # respect to other bookings for this provider.
    provider, service = _active_provider_and_service(
        session, payload.provider_id, payload.service_id, lock_provider=True
    )
    starts_utc, ends_utc = validate_booking_window(
        session, provider, service, payload.starts_at
    )
    customer = _get_or_create_customer(session, payload.customer)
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
    limit: int,
    offset: int,
) -> list[Appointment]:
    statement = select(Appointment).order_by(Appointment.starts_at, Appointment.id)
    if provider_id is not None:
        statement = statement.where(Appointment.provider_id == provider_id)
    if service_id is not None:
        statement = statement.where(Appointment.service_id == service_id)
    if status is not None:
        statement = statement.where(Appointment.status == status)
    statement = statement.limit(limit).offset(offset)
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


def _conditional_update(
    session: Session,
    appointment: Appointment,
    *,
    expected_status: AppointmentStatus,
    values: dict[str, Any],
) -> bool:
    """Apply ``values`` only if the row is still in ``expected_status``.

    Returns True on success (committed).  On a lost race the transaction
    is rolled back, the appointment is refreshed to its current state,
    and False is returned for the caller to translate into a response.
    """
    statement = (
        update(Appointment)
        .where(Appointment.id == appointment.id)
        .where(Appointment.status == expected_status)
        .values(updated_at=utcnow(), **values)
        .execution_options(synchronize_session=False)
    )
    result = session.exec(statement)  # type: ignore[call-overload]
    if result.rowcount != 1:
        session.rollback()
        session.refresh(appointment)
        return False
    session.commit()
    session.refresh(appointment)
    return True


def _transition_status(
    session: Session,
    appointment: Appointment,
    *,
    expected_status: AppointmentStatus,
    new_status: AppointmentStatus,
) -> bool:
    return _conditional_update(
        session,
        appointment,
        expected_status=expected_status,
        values={"status": new_status},
    )


def cancel_appointment(
    session: Session,
    appointment_id: int,
    *,
    admin: bool,
    phone: str | None,
) -> Appointment:
    appointment = _lock_appointment(session, appointment_id)
    _authorize_change(appointment, admin=admin, phone=phone)
    if appointment.status == AppointmentStatus.cancelled:
        return appointment
    if appointment.status in TERMINAL_STATUSES:
        raise ConflictError(
            f"A {appointment.status.value} appointment cannot be cancelled"
        )
    if not _transition_status(
        session,
        appointment,
        expected_status=AppointmentStatus.booked,
        new_status=AppointmentStatus.cancelled,
    ):
        # Lost a race: another cancel is fine (idempotent), anything else
        # means the appointment reached a different terminal state first.
        if appointment.status == AppointmentStatus.cancelled:
            return appointment
        raise ConflictError(
            f"A {appointment.status.value} appointment cannot be cancelled"
        )
    return appointment


def reschedule_appointment(
    session: Session,
    appointment_id: int,
    starts_at: datetime,
    *,
    admin: bool,
    phone: str | None,
) -> Appointment:
    # Peek to learn the provider, then lock provider -> appointment (the
    # same order booking uses) before re-checking anything.
    peek = get_appointment(session, appointment_id)
    provider = _lock_provider(session, peek.provider_id)
    appointment = _lock_appointment(session, appointment_id)
    _authorize_change(appointment, admin=admin, phone=phone)
    if appointment.status != AppointmentStatus.booked:
        raise ConflictError("Only a booked appointment can be rescheduled")
    # A deactivated provider/service must not accept moved appointments,
    # matching booking and availability.
    service = get_service(session, appointment.service_id, include_inactive=True)
    _require_active(provider, "Provider")
    _require_active(service, "Service")
    starts_utc, ends_utc = validate_booking_window(
        session,
        provider,
        service,
        starts_at,
        exclude_appointment_id=appointment.id,
    )
    if not _conditional_update(
        session,
        appointment,
        expected_status=AppointmentStatus.booked,
        values={"starts_at": starts_utc, "ends_at": ends_utc},
    ):
        raise ConflictError("Only a booked appointment can be rescheduled")
    return appointment


def set_appointment_status(
    session: Session, appointment_id: int, status: AppointmentStatus
) -> Appointment:
    appointment = _lock_appointment(session, appointment_id)
    if appointment.status == status:
        return appointment
    if appointment.status in TERMINAL_STATUSES:
        raise ConflictError(
            f"Cannot change a {appointment.status.value} appointment to {status.value}"
        )
    # From "booked" every other status is a valid transition.
    if not _transition_status(
        session,
        appointment,
        expected_status=AppointmentStatus.booked,
        new_status=status,
    ):
        if appointment.status == status:
            return appointment
        raise ConflictError(
            f"Cannot change a {appointment.status.value} appointment to {status.value}"
        )
    return appointment
