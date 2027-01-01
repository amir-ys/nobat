"""Database access for appointments; rules live in the service module."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import update
from sqlmodel import Session, select

from nobat.appointments.models import Appointment, AppointmentStatus
from nobat.common.models import utcnow
from nobat.common.persistence import get_required


def list_appointments(
    session: Session,
    *,
    provider_id: int | None,
    service_id: int | None,
    status: AppointmentStatus | None,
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


def lock_appointment(session: Session, appointment_id: int) -> Appointment | None:
    """Lock and refresh the appointment row; ``None`` when missing."""
    statement = (
        select(Appointment)
        .where(Appointment.id == appointment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return session.exec(statement).first()


def find_conflict(
    session: Session,
    provider_id: int,
    starts_at: datetime,
    ends_at: datetime,
    exclude_appointment_id: int | None = None,
) -> Appointment | None:
    """First booked appointment overlapping the window, if any."""
    statement = (
        select(Appointment)
        .where(Appointment.provider_id == provider_id)
        .where(Appointment.status == AppointmentStatus.booked)
        .where(Appointment.starts_at < ends_at)
        .where(Appointment.ends_at > starts_at)
    )
    if exclude_appointment_id is not None:
        statement = statement.where(Appointment.id != exclude_appointment_id)
    return session.exec(statement).first()


def conditional_update(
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
