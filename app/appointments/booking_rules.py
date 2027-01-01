"""Core booking rules: working-hours checks, conflicts, availability.

Pure domain logic: failures raise :mod:`app.errors` errors, never HTTP
exceptions.  Stored appointment times are naive UTC (see
:mod:`app.common.models`); inputs and slots are timezone-aware.

All duration arithmetic is done on UTC instants (elapsed time), never on
local wall-clock times, so slots and bookings stay consistent across
daylight-saving transitions.  Working-hours blocks are defined in local
wall-clock time and converted to UTC instants for comparison; wall times
that do not exist (spring-forward gap) resolve to the transition instant,
and ambiguous wall times (fall-back repeat) resolve to the earlier instant
for a block start and the later instant for a block end.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from app.appointments.models import Appointment, AppointmentStatus
from app.catalog.models import Provider, Service, WorkingHours
from app.catalog.service import working_blocks
from app.errors import ConflictError, UnprocessableError


@dataclass(frozen=True)
class Slot:
    """A free booking slot, in provider-local time."""

    starts_at: datetime
    ends_at: datetime


def to_naive_utc(value: datetime) -> datetime:
    """Convert a timezone-aware datetime to the naive-UTC storage format."""
    return value.astimezone(UTC).replace(tzinfo=None)


def _wall_time_to_utc(day: date, wall: time, tz: ZoneInfo, *, is_end: bool) -> datetime:
    """UTC instant for a local wall-clock time on ``day``.

    Ambiguous times (fall-back) pick the earlier instant for a start and
    the later instant for an end, so a block covers the repeated hour.
    Nonexistent times (spring-forward gap) resolve to the transition
    instant itself: a block starting inside the gap effectively starts when
    clocks jump, and a block ending inside the gap effectively ends then.
    """
    candidates: list[datetime] = []
    for fold in (0, 1):
        local = datetime.combine(day, wall, tzinfo=tz).replace(fold=fold)
        instant = local.astimezone(UTC)
        # A candidate is real only if converting back yields the same
        # wall-clock time and offset.
        back = instant.astimezone(tz)
        if back.replace(tzinfo=None) == local.replace(tzinfo=None) and (
            back.utcoffset() == local.utcoffset()
        ):
            candidates.append(instant)
    if candidates:
        return max(candidates) if is_end else min(candidates)

    # Nonexistent wall time: the two fold interpretations bracket the
    # transition instant; binary-search for the offset change.
    guesses = sorted(
        datetime.combine(day, wall, tzinfo=tz).replace(fold=fold).astimezone(UTC)
        for fold in (0, 1)
    )
    low, high = guesses[0], guesses[-1]
    low_offset = low.astimezone(tz).utcoffset()
    # Search to datetime precision: stopping at one-second precision would
    # place a block starting in the gap fractionally after the transition,
    # so the exact transition time (e.g. 03:00) would not be bookable.
    while high - low > timedelta(microseconds=1):
        mid = low + (high - low) / 2
        if mid.astimezone(tz).utcoffset() == low_offset:
            low = mid
        else:
            high = mid
    return high


def _block_bounds_utc(
    day: date, block: WorkingHours, tz: ZoneInfo
) -> tuple[datetime, datetime]:
    """UTC (start, end) instants of a working block on a local date."""
    return (
        _wall_time_to_utc(day, block.start_time, tz, is_end=False),
        _wall_time_to_utc(day, block.end_time, tz, is_end=True),
    )


def _fits_in_working_hours(
    session: Session, provider: Provider, starts_at: datetime, ends_at: datetime
) -> bool:
    """True when [starts_at, ends_at) fits inside one local working block.

    ``starts_at``/``ends_at`` are aware datetimes (any offset); comparison
    is by instant against the block bounds for the local start date, so an
    appointment may end exactly at local midnight or at a DST transition.
    """
    if provider.id is None:
        raise ValueError("Provider must be persisted")
    tz = ZoneInfo(provider.timezone)
    local_start = starts_at.astimezone(tz)
    start_utc = starts_at.astimezone(UTC)
    end_utc = ends_at.astimezone(UTC)
    if end_utc <= start_utc:
        return False
    return any(
        block_start <= start_utc and end_utc <= block_end
        for block_start, block_end in (
            _block_bounds_utc(local_start.date(), block, tz)
            for block in working_blocks(session, provider.id, local_start.weekday())
        )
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
    ConflictError when the slot overlaps a booked appointment.  The end is
    the start instant plus the service duration in elapsed time, matching
    how availability slots are generated.
    """
    if provider.id is None:
        raise ValueError("Provider must be persisted")
    if starts_at.tzinfo is None:
        raise UnprocessableError("starts_at must include a timezone offset")

    start_utc = starts_at.astimezone(UTC)
    end_utc = start_utc + timedelta(minutes=service.duration_minutes)
    if start_utc <= datetime.now(UTC):
        raise UnprocessableError("Appointment must start in the future")
    if not _fits_in_working_hours(session, provider, start_utc, end_utc):
        raise UnprocessableError("Appointment is outside the provider's working hours")

    starts_naive = to_naive_utc(start_utc)
    ends_naive = to_naive_utc(end_utc)
    conflict = _find_conflict(
        session, provider.id, starts_naive, ends_naive, exclude_appointment_id
    )
    if conflict is not None:
        raise ConflictError("This time slot is already booked for the provider")
    return starts_naive, ends_naive


def available_slots(
    session: Session, provider: Provider, service: Service, day: date
) -> list[Slot]:
    """Free slots for a local date, stepping by the service duration.

    Stepping happens on UTC instants, so every offered slot has the full
    elapsed duration and nonexistent local times are never offered.
    """
    if provider.id is None:
        raise ValueError("Provider must be persisted")
    tz = ZoneInfo(provider.timezone)
    duration = timedelta(minutes=service.duration_minutes)
    now_utc = datetime.now(UTC)
    slots: list[Slot] = []
    # Overlapping (e.g. legacy) blocks can generate the same slot twice.
    # Deduplicate by UTC interval, not local wall time, so the two
    # occurrences of a repeated fall-back hour remain distinct slots.
    seen: set[tuple[datetime, datetime]] = set()

    for block in working_blocks(session, provider.id, day.weekday()):
        cursor, block_end = _block_bounds_utc(day, block, tz)
        while cursor + duration <= block_end:
            slot_end = cursor + duration
            interval = (cursor, slot_end)
            is_free = (
                interval not in seen
                and cursor > now_utc
                and (
                    _find_conflict(
                        session,
                        provider.id,
                        to_naive_utc(cursor),
                        to_naive_utc(slot_end),
                    )
                    is None
                )
            )
            if is_free:
                seen.add(interval)
                slots.append(
                    Slot(
                        starts_at=cursor.astimezone(tz),
                        ends_at=slot_end.astimezone(tz),
                    )
                )
            cursor = slot_end
    return slots
