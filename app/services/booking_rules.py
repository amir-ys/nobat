"""Core booking rules: working-hours checks, conflicts, availability.

Pure domain logic: failures raise :mod:`app.errors` errors, never HTTP
exceptions.  Stored appointment times are naive UTC (see
:mod:`app.models.base`); inputs and slots are timezone-aware.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from app.errors import ConflictError, UnprocessableError
from app.models import (
    Appointment,
    AppointmentStatus,
    Provider,
    Service,
    WorkingHours,
)


@dataclass(frozen=True)
class Slot:
    """A free booking slot, in provider-local time."""

    starts_at: datetime
    ends_at: datetime


def to_naive_utc(value: datetime) -> datetime:
    """Convert a timezone-aware datetime to the naive-UTC storage format."""
    return value.astimezone(UTC).replace(tzinfo=None)


def working_blocks(
    session: Session, provider_id: int, weekday: int
) -> list[WorkingHours]:
    """Working blocks for a provider on a weekday, earliest first."""
    statement = (
        select(WorkingHours)
        .where(WorkingHours.provider_id == provider_id)
        .where(WorkingHours.weekday == weekday)
        .order_by(WorkingHours.start_time)
    )
    return list(session.exec(statement).all())


def _fits_in_working_hours(
    session: Session, provider: Provider, starts_at: datetime, ends_at: datetime
) -> bool:
    """True when [starts_at, ends_at) fits inside one local working block."""
    if provider.id is None:
        raise ValueError("Provider must be persisted")
    tz = ZoneInfo(provider.timezone)
    local_start = starts_at.astimezone(tz)
    local_end = ends_at.astimezone(tz)

    if local_start.date() == local_end.date():
        end_clock = local_end.time()
    elif local_end.time() == time.min:
        # Ending exactly at midnight still belongs to the previous day.
        end_clock = time.max
    else:
        # Appointments may not span local midnight.
        return False

    return any(
        block.start_time <= local_start.time() and end_clock <= block.end_time
        for block in working_blocks(session, provider.id, local_start.weekday())
    )


def _find_conflict(
    session: Session,
    provider_id: int,
    starts_at_utc: datetime,
    ends_at_utc: datetime,
    exclude_appointment_id: int | None = None,
) -> Appointment | None:
    """An overlapping booked appointment for the provider, if any."""
    statement = (
        select(Appointment)
        .where(Appointment.provider_id == provider_id)
        .where(Appointment.status == AppointmentStatus.booked)
        .where(Appointment.starts_at < ends_at_utc)
        .where(Appointment.ends_at > starts_at_utc)
    )
    if exclude_appointment_id is not None:
        statement = statement.where(Appointment.id != exclude_appointment_id)
    return session.exec(statement).first()


def validate_booking_window(
    session: Session,
    provider: Provider,
    service: Service,
    starts_at: datetime,
    exclude_appointment_id: int | None = None,
) -> tuple[datetime, datetime]:
    """Validate a requested start time; return naive-UTC (start, end).

    Raises UnprocessableError for past/outside-working-hours requests and
    ConflictError when the slot overlaps a booked appointment.
    """
    if provider.id is None:
        raise ValueError("Provider must be persisted")
    if starts_at.tzinfo is None:
        raise UnprocessableError("starts_at must include a timezone offset")

    ends_at = starts_at + timedelta(minutes=service.duration_minutes)
    if starts_at <= datetime.now(UTC):
        raise UnprocessableError("Appointment must start in the future")
    if not _fits_in_working_hours(session, provider, starts_at, ends_at):
        raise UnprocessableError("Appointment is outside the provider's working hours")

    starts_utc = to_naive_utc(starts_at)
    ends_utc = to_naive_utc(ends_at)
    conflict = _find_conflict(
        session, provider.id, starts_utc, ends_utc, exclude_appointment_id
    )
    if conflict is not None:
        raise ConflictError("This time slot is already booked for the provider")
    return starts_utc, ends_utc


def available_slots(
    session: Session, provider: Provider, service: Service, day: date
) -> list[Slot]:
    """Free slots for a local date, stepping by the service duration."""
    if provider.id is None:
        raise ValueError("Provider must be persisted")
    tz = ZoneInfo(provider.timezone)
    duration = timedelta(minutes=service.duration_minutes)
    now_utc = datetime.now(UTC)
    slots: list[Slot] = []

    for block in working_blocks(session, provider.id, day.weekday()):
        cursor = datetime.combine(day, block.start_time, tzinfo=tz)
        block_end = datetime.combine(day, block.end_time, tzinfo=tz)
        while cursor + duration <= block_end:
            slot_end = cursor + duration
            is_free = cursor.astimezone(UTC) > now_utc and (
                _find_conflict(
                    session,
                    provider.id,
                    to_naive_utc(cursor),
                    to_naive_utc(slot_end),
                )
                is None
            )
            if is_free:
                slots.append(Slot(starts_at=cursor, ends_at=slot_end))
            cursor = slot_end
    return slots
