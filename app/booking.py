"""Core booking rules: working-hours checks, conflicts, availability."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models import (
    Appointment,
    AppointmentStatus,
    Provider,
    Service,
    WorkingHours,
)


def to_naive_utc(value: datetime) -> datetime:
    """Convert a timezone-aware datetime to the naive-UTC storage format."""
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def working_blocks(
    session: Session, provider_id: int, weekday: int
) -> list[WorkingHours]:
    blocks = session.exec(
        select(WorkingHours)
        .where(WorkingHours.provider_id == provider_id)
        .where(WorkingHours.weekday == weekday)
        .order_by(WorkingHours.start_time)
    ).all()
    return list(blocks)


def _fits_in_working_hours(
    session: Session, provider: Provider, starts_at: datetime, ends_at: datetime
) -> bool:
    """True when [starts_at, ends_at) fits inside one local working block.

    ``starts_at``/``ends_at`` are timezone-aware.
    """
    tz = ZoneInfo(provider.timezone)
    local_start = starts_at.astimezone(tz)
    local_end = ends_at.astimezone(tz)
    if local_start.date() != local_end.date():
        # Appointments may not span local midnight; an end exactly at
        # midnight belongs to the previous day's block only if a block ends
        # at 23:59:59... so treat cross-midnight as outside working hours.
        if not (local_end.time() == time.min and local_end.date() > local_start.date()):
            return False
        local_end = local_end - timedelta(days=1)
        end_clock = time.max
    else:
        end_clock = local_end.time()

    for block in working_blocks(session, provider.id, local_start.weekday()):
        if block.start_time <= local_start.time() and end_clock <= block.end_time:
            return True
    return False


def find_conflict(
    session: Session,
    provider_id: int,
    starts_at_utc: datetime,
    ends_at_utc: datetime,
    exclude_appointment_id: int | None = None,
) -> Appointment | None:
    """An overlapping booked appointment for the provider, if any.

    Times are naive UTC (storage format).
    """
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

    Raises HTTPException: 422 for past/outside-working-hours, 409 on overlap.
    """
    if starts_at.tzinfo is None:
        raise HTTPException(
            status_code=422,
            detail="starts_at must include a timezone offset",
        )
    ends_at = starts_at + timedelta(minutes=service.duration_minutes)

    if starts_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=422,
            detail="Appointment must start in the future",
        )
    if not _fits_in_working_hours(session, provider, starts_at, ends_at):
        raise HTTPException(
            status_code=422,
            detail="Appointment is outside the provider's working hours",
        )

    starts_utc = to_naive_utc(starts_at)
    ends_utc = to_naive_utc(ends_at)
    conflict = find_conflict(
        session, provider.id, starts_utc, ends_utc, exclude_appointment_id
    )
    if conflict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time slot is already booked for the provider",
        )
    return starts_utc, ends_utc


def available_slots(
    session: Session, provider: Provider, service: Service, day: date
) -> list[tuple[datetime, datetime]]:
    """Free (start, end) slots for a local date, timezone-aware local times.

    Slots step by the service duration from each working block's start.
    """
    tz = ZoneInfo(provider.timezone)
    duration = timedelta(minutes=service.duration_minutes)
    now_utc = datetime.now(timezone.utc)
    slots: list[tuple[datetime, datetime]] = []

    for block in working_blocks(session, provider.id, day.weekday()):
        cursor = datetime.combine(day, block.start_time, tzinfo=tz)
        block_end = datetime.combine(day, block.end_time, tzinfo=tz)
        while cursor + duration <= block_end:
            slot_end = cursor + duration
            if cursor.astimezone(timezone.utc) > now_utc:
                conflict = find_conflict(
                    session,
                    provider.id,
                    to_naive_utc(cursor),
                    to_naive_utc(slot_end),
                )
                if conflict is None:
                    slots.append((cursor, slot_end))
            cursor = slot_end
    return slots
