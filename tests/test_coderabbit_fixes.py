"""Regression tests for the CodeRabbit review findings on PR #1."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime, time, tzinfo
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql, sqlite
from sqlmodel import Session

from nobat.appointments import booking_rules
from nobat.appointments import service as appointments_service
from nobat.appointments.models import AppointmentStatus
from nobat.appointments.schemas import AppointmentCreate
from nobat.catalog import repository as catalog_repository
from nobat.catalog import service as catalog_service
from nobat.catalog.models import Provider, Service, WorkingHours
from nobat.catalog.schemas import WorkingHoursCreate
from nobat.customers import repository as customers_repository
from nobat.customers import service as customers_service
from nobat.customers.schemas import CustomerIn
from nobat.errors import ConflictError
from nobat.main import create_app
from tests.conftest import ADMIN_KEY, CatalogData, at, book, next_weekday


def _make_catalog(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    timezone: str,
    weekday: int,
    start_time: str,
    end_time: str,
    duration_minutes: int,
) -> tuple[int, int]:
    provider = client.post(
        "/providers",
        json={"name": "Provider", "timezone": timezone},
        headers=admin_headers,
    )
    assert provider.status_code == 201, provider.text
    service = client.post(
        "/services",
        json={"name": "Service", "duration_minutes": duration_minutes},
        headers=admin_headers,
    )
    assert service.status_code == 201, service.text
    hours = client.post(
        f"/providers/{provider.json()['id']}/working-hours",
        json={
            "weekday": weekday,
            "start_time": start_time,
            "end_time": end_time,
        },
        headers=admin_headers,
    )
    assert hours.status_code == 201, hours.text
    return provider.json()["id"], service.json()["id"]


def _freeze_booking_clock(monkeypatch: pytest.MonkeyPatch, frozen: datetime) -> None:
    """Freeze the clock booking_rules uses for availability and booking.

    Both ``available_slots`` and ``validate_booking_window`` read
    ``datetime.now(UTC)`` from that module, so freezing it keeps the
    fixed-date DST tests valid no matter when they run.
    """

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return (
                frozen.astimezone(tz) if tz is not None else frozen.replace(tzinfo=None)
            )

    monkeypatch.setattr(booking_rules, "datetime", FrozenDatetime)


# Finding 1: DST slot generation -------------------------------------------


def test_availability_across_spring_forward(
    client: TestClient,
    admin_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 2027-03-14 is the US spring-forward Sunday: 02:00-03:00 does not
    # exist in America/New_York. Working 01:00-03:00 with a 60-minute
    # service is exactly one elapsed hour. The clock is frozen before
    # that date so the test stays valid after it passes.
    _freeze_booking_clock(monkeypatch, datetime(2027, 3, 1, tzinfo=UTC))
    provider_id, service_id = _make_catalog(
        client,
        admin_headers,
        timezone="America/New_York",
        weekday=6,
        start_time="01:00",
        end_time="03:00",
        duration_minutes=60,
    )
    response = client.get(
        "/availability",
        params={
            "provider_id": provider_id,
            "service_id": service_id,
            "date": "2027-03-14",
        },
    )
    assert response.status_code == 200, response.text
    slots = response.json()["slots"]
    assert len(slots) == 1
    assert slots[0]["starts_at"].startswith("2027-03-14T01:00")
    assert slots[0]["starts_at"].endswith("-05:00")
    assert slots[0]["ends_at"].startswith("2027-03-14T03:00")
    assert slots[0]["ends_at"].endswith("-04:00")

    # The offered slot must actually be bookable.
    booked = client.post(
        "/appointments",
        json={
            "provider_id": provider_id,
            "service_id": service_id,
            "starts_at": slots[0]["starts_at"],
            "customer": {"full_name": "Sara", "phone": "+10000000000"},
        },
    )
    assert booked.status_code == 201, booked.text
    assert booked.json()["ends_at_local"].startswith("2027-03-14T03:00")


def test_availability_across_fall_back(
    client: TestClient,
    admin_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 2027-11-07 is the US fall-back Sunday: 01:00-02:00 happens twice.
    # Working 00:00-03:00 with a 60-minute service is four elapsed hours.
    # The clock is frozen before that date so the test stays valid after
    # it passes.
    _freeze_booking_clock(monkeypatch, datetime(2027, 10, 1, tzinfo=UTC))
    provider_id, service_id = _make_catalog(
        client,
        admin_headers,
        timezone="America/New_York",
        weekday=6,
        start_time="00:00",
        end_time="03:00",
        duration_minutes=60,
    )
    response = client.get(
        "/availability",
        params={
            "provider_id": provider_id,
            "service_id": service_id,
            "date": "2027-11-07",
        },
    )
    assert response.status_code == 200, response.text
    starts = [slot["starts_at"] for slot in response.json()["slots"]]
    assert len(starts) == 4
    # The repeated hour appears with both offsets.
    assert any(
        s.startswith("2027-11-07T01:00") and s.endswith("-04:00") for s in starts
    )
    assert any(
        s.startswith("2027-11-07T01:00") and s.endswith("-05:00") for s in starts
    )
    # Deduplication is by UTC interval, so both occurrences survive and
    # no UTC start repeats.
    utc_starts = [slot["starts_at_utc"] for slot in response.json()["slots"]]
    assert len(set(utc_starts)) == len(utc_starts)


def test_block_starting_in_spring_forward_gap_starts_at_transition(
    client: TestClient,
    admin_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Working 02:10-03:30 on spring-forward Sunday: 02:10 does not
    # exist, so the block effectively starts at the 03:00 transition.
    # The boundary must be exact, not a fraction of a second late, or
    # booking 03:00 sharp would fall outside working hours.
    _freeze_booking_clock(monkeypatch, datetime(2027, 3, 1, tzinfo=UTC))
    provider_id, service_id = _make_catalog(
        client,
        admin_headers,
        timezone="America/New_York",
        weekday=6,
        start_time="02:10",
        end_time="03:30",
        duration_minutes=30,
    )
    response = client.get(
        "/availability",
        params={
            "provider_id": provider_id,
            "service_id": service_id,
            "date": "2027-03-14",
        },
    )
    assert response.status_code == 200, response.text
    slots = response.json()["slots"]
    assert len(slots) == 1
    assert slots[0]["starts_at"] == "2027-03-14T03:00:00-04:00"
    assert slots[0]["ends_at"] == "2027-03-14T03:30:00-04:00"

    booked = client.post(
        "/appointments",
        json={
            "provider_id": provider_id,
            "service_id": service_id,
            "starts_at": "2027-03-14T03:00:00-04:00",
            "customer": {"full_name": "Sara", "phone": "+10000000000"},
        },
    )
    assert booked.status_code == 201, booked.text


def test_availability_deduplicates_overlapping_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Legacy overlapping blocks (inserted directly, bypassing the
    # create-time overlap check) must not offer the same slot twice.
    monkeypatch.setenv("ADMIN_API_KEY", ADMIN_KEY)
    app = create_app(f"sqlite:///{tmp_path}/dedupe.db")
    with TestClient(app) as client:
        provider_id, service_id = _make_catalog(
            client,
            {"X-API-Key": ADMIN_KEY},
            timezone="Asia/Tehran",
            weekday=0,
            start_time="09:00",
            end_time="11:00",
            duration_minutes=30,
        )
        with Session(app.state.engine) as session:
            duplicate = WorkingHours(
                provider_id=provider_id,
                weekday=0,
                start_time=time(9, 0),
                end_time=time(11, 0),
            )
            session.add(duplicate)
            session.commit()
        response = client.get(
            "/availability",
            params={
                "provider_id": provider_id,
                "service_id": service_id,
                "date": next_weekday(0).isoformat(),
            },
        )
    assert response.status_code == 200, response.text
    slots = response.json()["slots"]
    assert len(slots) == 4
    intervals = {(slot["starts_at_utc"], slot["ends_at"]) for slot in slots}
    assert len(intervals) == 4


# Findings 2, 3, 7: concurrency --------------------------------------------


def test_provider_lock_statement_uses_for_update_on_postgresql() -> None:
    statement = catalog_service.provider_lock_statement(1)
    pg_sql = str(statement.compile(dialect=postgresql.dialect()))
    sqlite_sql = str(statement.compile(dialect=sqlite.dialect()))
    assert "FOR UPDATE" in pg_sql
    # SQLite omits the clause; BEGIN IMMEDIATE (begin_write_transaction)
    # provides the serialization there instead.
    assert "FOR UPDATE" not in sqlite_sql


class _RaceGate:
    """Hold the first racer briefly so the second one can catch up.

    With correct locking the second racer never reaches the gate while
    the first holds the lock, so the first proceeds after the timeout;
    without locking both racers pass the check together and the race
    the test is probing actually happens.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entered = 0
        self._both_entered = threading.Event()

    def wait(self) -> None:
        with self._lock:
            self._entered += 1
            if self._entered == 2:
                self._both_entered.set()
        self._both_entered.wait(timeout=0.5)


def _run_concurrently(*calls: Callable[[], Any]) -> list[tuple[str, Any]]:
    outcomes: list[tuple[str, Any]] = []

    def run(call: Callable[[], Any]) -> None:
        try:
            outcomes.append(("ok", call()))
        except Exception as exc:  # asserted by the caller
            outcomes.append(("error", exc))

    threads = [threading.Thread(target=run, args=(call,)) for call in calls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    assert not any(thread.is_alive() for thread in threads)
    return outcomes


def _assert_one_success_one_conflict(outcomes: list[tuple[str, Any]]) -> None:
    assert sorted(kind for kind, _ in outcomes) == ["error", "ok"], outcomes
    error = next(value for kind, value in outcomes if kind == "error")
    assert isinstance(error, ConflictError), error


def _make_sqlite_catalog(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db_name: str
) -> tuple[Any, int, int]:
    """App on a file-backed SQLite DB with a Mon 09:00-12:00 catalog."""
    monkeypatch.setenv("ADMIN_API_KEY", ADMIN_KEY)
    app = create_app(f"sqlite:///{tmp_path}/{db_name}")
    with TestClient(app) as client:
        provider_id, service_id = _make_catalog(
            client,
            {"X-API-Key": ADMIN_KEY},
            timezone="Asia/Tehran",
            weekday=0,
            start_time="09:00",
            end_time="12:00",
            duration_minutes=30,
        )
    return app, provider_id, service_id


def _booking_payload(
    provider_id: int, service_id: int, hour: int, phone: str
) -> AppointmentCreate:
    return AppointmentCreate(
        provider_id=provider_id,
        service_id=service_id,
        starts_at=at(next_weekday(0), hour),
        customer={"full_name": "Sara", "phone": phone},
    )


def _gate_booking_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    gate = _RaceGate()
    real_validate = appointments_service.validate_booking_window

    def gated_validate(
        session: Session,
        provider: Provider,
        service: Service,
        starts_at: datetime,
        exclude_appointment_id: int | None = None,
    ) -> tuple[datetime, datetime]:
        gate.wait()
        return real_validate(
            session, provider, service, starts_at, exclude_appointment_id
        )

    monkeypatch.setattr(appointments_service, "validate_booking_window", gated_validate)


def test_concurrent_sqlite_bookings_cannot_double_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, provider_id, service_id = _make_sqlite_catalog(
        tmp_path, monkeypatch, "booking-race.db"
    )
    _gate_booking_validation(monkeypatch)
    engine = app.state.engine

    def book(phone: str) -> Callable[[], int]:
        def call() -> int:
            with Session(engine) as session:
                appointment = appointments_service.book_appointment(
                    session, _booking_payload(provider_id, service_id, 9, phone)
                )
                return appointment.id

        return call

    outcomes = _run_concurrently(book("+989120000001"), book("+989120000002"))
    _assert_one_success_one_conflict(outcomes)


def test_concurrent_sqlite_reschedules_cannot_double_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, provider_id, service_id = _make_sqlite_catalog(
        tmp_path, monkeypatch, "reschedule-race.db"
    )
    engine = app.state.engine
    with Session(engine) as session:
        first = appointments_service.book_appointment(
            session, _booking_payload(provider_id, service_id, 9, "+989120000001")
        )
        second = appointments_service.book_appointment(
            session, _booking_payload(provider_id, service_id, 10, "+989120000002")
        )
        appointment_ids = [first.id, second.id]
    _gate_booking_validation(monkeypatch)
    target = at(next_weekday(0), 11)

    def reschedule(appointment_id: int) -> Callable[[], int]:
        def call() -> int:
            with Session(engine) as session:
                moved = appointments_service.reschedule_appointment(
                    session, appointment_id, target, admin=True, phone=None
                )
                return moved.id

        return call

    outcomes = _run_concurrently(
        reschedule(appointment_ids[0]), reschedule(appointment_ids[1])
    )
    _assert_one_success_one_conflict(outcomes)
    with Session(engine) as session:
        moved = [
            appointments_service.get_appointment(session, appointment_id)
            for appointment_id in appointment_ids
        ]
        starts = [appointment.starts_at for appointment in moved]
    assert len(set(starts)) == 2


def test_concurrent_sqlite_working_hours_cannot_overlap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, provider_id, _service_id = _make_sqlite_catalog(
        tmp_path, monkeypatch, "hours-race.db"
    )
    gate = _RaceGate()
    real_blocks = catalog_repository.working_blocks

    def gated_blocks(
        session: Session, provider_id: int, weekday: int
    ) -> list[WorkingHours]:
        blocks = real_blocks(session, provider_id, weekday)
        gate.wait()
        return blocks

    monkeypatch.setattr(catalog_repository, "working_blocks", gated_blocks)
    engine = app.state.engine
    payload = WorkingHoursCreate(weekday=1, start_time=time(9, 0), end_time=time(12, 0))

    def create() -> int:
        with Session(engine) as session:
            block = catalog_service.create_working_hours(session, provider_id, payload)
            return block.id

    outcomes = _run_concurrently(create, create)
    _assert_one_success_one_conflict(outcomes)


def test_create_working_hours_missing_provider_still_404(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    response = client.post(
        "/providers/999999/working-hours",
        json={"weekday": 1, "start_time": "09:00", "end_time": "12:00"},
        headers=admin_headers,
    )
    assert response.status_code == 404, response.text


def test_customer_insert_race_reuses_winning_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADMIN_API_KEY", ADMIN_KEY)
    app = create_app(f"sqlite:///{tmp_path}/race.db")
    with TestClient(app) as client:
        response = client.post(
            "/providers", json={"name": "P"}, headers={"X-API-Key": ADMIN_KEY}
        )
        assert response.status_code == 201
    engine = app.state.engine
    payload = CustomerIn(full_name="Winner", phone="+989120000000")
    with Session(engine) as session:
        winner = customers_service.get_or_create_customer(session, payload)
        session.commit()
        winner_id = winner.id

    # Simulate losing the race: the first lookup misses (the winner was
    # not yet visible), the insert hits the unique phone constraint, and
    # the savepoint recovery must return the winning row.
    real_lookup = customers_repository.get_by_phone
    calls = {"count": 0}

    def flaky_lookup(session: Session, phone: str) -> object:
        calls["count"] += 1
        if calls["count"] == 1:
            return None
        return real_lookup(session, phone)

    monkeypatch.setattr(customers_repository, "get_by_phone", flaky_lookup)
    with Session(engine) as session:
        recovered = customers_service.get_or_create_customer(
            session, CustomerIn(full_name="Loser", phone="+989120000000")
        )
        assert recovered.id == winner_id
        assert recovered.full_name == "Winner"
        session.commit()


def test_terminal_transition_loses_to_racing_update(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADMIN_API_KEY", ADMIN_KEY)
    app = create_app(f"sqlite:///{tmp_path}/stale.db")
    with TestClient(app) as client:
        headers = {"X-API-Key": ADMIN_KEY}
        provider_id, service_id = _make_catalog(
            client,
            headers,
            timezone="Asia/Tehran",
            weekday=0,
            start_time="09:00",
            end_time="12:00",
            duration_minutes=30,
        )
        monday = next_weekday(0)
        created = client.post(
            "/appointments",
            json={
                "provider_id": provider_id,
                "service_id": service_id,
                "starts_at": at(monday, 9).isoformat(),
                "customer": {"full_name": "Sara", "phone": "+989120000000"},
            },
        )
        assert created.status_code == 201, created.text
        appointment_id = created.json()["id"]

    engine = app.state.engine
    with Session(engine) as stale_session, Session(engine) as other_session:
        # Load (and cache) the booked appointment in the stale session.
        cached = appointments_service.get_appointment(stale_session, appointment_id)
        assert cached.status.value == "booked"
        # Another writer completes it first.
        appointments_service.set_appointment_status(
            other_session,
            appointment_id,
            AppointmentStatus.completed,
        )
        # Cancelling from the stale session must not overwrite completed.
        with pytest.raises(ConflictError, match="cannot be cancelled"):
            appointments_service.cancel_appointment(
                stale_session, appointment_id, admin=True, phone=None
            )
    with Session(engine) as session:
        final = appointments_service.get_appointment(session, appointment_id)
        assert final.status.value == "completed"


# Findings 4, 5: customer profile protection -------------------------------


def test_public_booking_neither_overwrites_nor_leaks_customer(
    client: TestClient, catalog: CatalogData, admin_headers: dict[str, str]
) -> None:
    monday = catalog["monday"]
    first = client.post(
        "/appointments",
        json={
            "provider_id": catalog["provider_id"],
            "service_id": catalog["service_id"],
            "starts_at": at(monday, 9).isoformat(),
            "customer": {
                "full_name": "Original Name",
                "phone": "+989120000000",
                "email": "original@example.com",
            },
        },
    )
    assert first.status_code == 201, first.text
    assert "customer" not in first.json()

    # Someone who only knows the phone books again with other details.
    second = client.post(
        "/appointments",
        json={
            "provider_id": catalog["provider_id"],
            "service_id": catalog["service_id"],
            "starts_at": at(monday, 10).isoformat(),
            "customer": {"full_name": "Attacker Name", "phone": "+989120000000"},
        },
    )
    assert second.status_code == 201, second.text
    body = second.json()
    assert "customer" not in body
    assert "original@example.com" not in second.text
    assert "Original Name" not in second.text

    # The stored profile is unchanged, visible to admins only.
    customers = client.get("/customers", headers=admin_headers).json()
    assert len(customers) == 1
    assert customers[0]["full_name"] == "Original Name"
    assert customers[0]["email"] == "original@example.com"

    # Admin booking responses still include the customer.
    admin_booking = client.post(
        "/appointments",
        json={
            "provider_id": catalog["provider_id"],
            "service_id": catalog["service_id"],
            "starts_at": at(monday, 11).isoformat(),
            "customer": {"full_name": "Whoever", "phone": "+989120000000"},
        },
        headers=admin_headers,
    )
    assert admin_booking.status_code == 201, admin_booking.text
    assert admin_booking.json()["customer"]["email"] == "original@example.com"


def test_cancel_reschedule_public_responses_hide_customer(
    client: TestClient, catalog: CatalogData, admin_headers: dict[str, str]
) -> None:
    monday = catalog["monday"]
    created = book(client, catalog, at(monday, 9))
    appointment_id = created.json()["id"]

    moved = client.post(
        f"/appointments/{appointment_id}/reschedule",
        json={"starts_at": at(monday, 10).isoformat(), "phone": "+989120000000"},
    )
    assert moved.status_code == 200, moved.text
    assert "customer" not in moved.json()

    cancelled = client.post(
        f"/appointments/{appointment_id}/cancel", json={"phone": "+989120000000"}
    )
    assert cancelled.status_code == 200, cancelled.text
    assert "customer" not in cancelled.json()

    # Admin cancel keeps the full shape.
    another = book(client, catalog, at(monday, 11))
    admin_cancelled = client.post(
        f"/appointments/{another.json()['id']}/cancel",
        json={},
        headers=admin_headers,
    )
    assert admin_cancelled.status_code == 200, admin_cancelled.text
    assert admin_cancelled.json()["customer"]["phone"] == "+989120000000"


# Finding 6: reschedule active checks ---------------------------------------


def test_reschedule_rejected_when_provider_or_service_inactive(
    client: TestClient, catalog: CatalogData, admin_headers: dict[str, str]
) -> None:
    monday = catalog["monday"]
    created = book(client, catalog, at(monday, 9))
    appointment_id = created.json()["id"]

    deactivated = client.delete(
        f"/providers/{catalog['provider_id']}", headers=admin_headers
    )
    assert deactivated.status_code == 200
    response = client.post(
        f"/appointments/{appointment_id}/reschedule",
        json={"starts_at": at(monday, 10).isoformat(), "phone": "+989120000000"},
    )
    assert response.status_code == 422, response.text

    # Reactivate the provider, deactivate the service instead.
    client.patch(
        f"/providers/{catalog['provider_id']}",
        json={"is_active": True},
        headers=admin_headers,
    )
    client.delete(f"/services/{catalog['service_id']}", headers=admin_headers)
    response = client.post(
        f"/appointments/{appointment_id}/reschedule",
        json={"starts_at": at(monday, 10).isoformat(), "phone": "+989120000000"},
    )
    assert response.status_code == 422, response.text


# Findings 8, 9, 10: validation / auth robustness ---------------------------


@pytest.mark.parametrize(
    "path,field",
    [
        ("/providers/{provider_id}", "name"),
        ("/providers/{provider_id}", "timezone"),
        ("/providers/{provider_id}", "is_active"),
        ("/services/{service_id}", "name"),
        ("/services/{service_id}", "duration_minutes"),
        ("/services/{service_id}", "is_active"),
    ],
)
def test_patch_explicit_null_rejected(
    client: TestClient,
    catalog: CatalogData,
    admin_headers: dict[str, str],
    path: str,
    field: str,
) -> None:
    url = path.format(
        provider_id=catalog["provider_id"], service_id=catalog["service_id"]
    )
    response = client.patch(url, json={field: None}, headers=admin_headers)
    assert response.status_code == 422, response.text


def test_patch_nullable_fields_can_be_cleared(
    client: TestClient, catalog: CatalogData, admin_headers: dict[str, str]
) -> None:
    response = client.patch(
        f"/providers/{catalog['provider_id']}",
        json={"description": None},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    response = client.patch(
        f"/services/{catalog['service_id']}",
        json={"price": None, "description": None},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "start_time,end_time",
    [("09:00+03:30", "12:00"), ("09:00", "12:00+03:30"), ("09:00Z", "12:00Z")],
)
def test_working_hours_with_offset_rejected(
    client: TestClient,
    catalog: CatalogData,
    admin_headers: dict[str, str],
    start_time: str,
    end_time: str,
) -> None:
    response = client.post(
        f"/providers/{catalog['provider_id']}/working-hours",
        json={"weekday": 2, "start_time": start_time, "end_time": end_time},
        headers=admin_headers,
    )
    assert response.status_code == 422, response.text


def test_non_ascii_api_key_rejected_not_500(
    client: TestClient, catalog: CatalogData
) -> None:
    response = client.post(
        "/providers", json={"name": "X"}, headers={"X-API-Key": b"caf\xe9"}
    )
    assert response.status_code == 401, response.text

    # A non-ASCII key also just means "not admin" on phone-authorized paths.
    created = book(client, catalog, at(catalog["monday"], 9))
    cancelled = client.post(
        f"/appointments/{created.json()['id']}/cancel",
        json={"phone": "+989120000000"},
        headers={"X-API-Key": b"caf\xe9"},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert "customer" not in cancelled.json()


# Finding 16: inactive detail lookups ---------------------------------------


def test_inactive_provider_and_service_hidden_from_public(
    client: TestClient, catalog: CatalogData, admin_headers: dict[str, str]
) -> None:
    provider_id = catalog["provider_id"]
    service_id = catalog["service_id"]
    client.delete(f"/providers/{provider_id}", headers=admin_headers)
    client.delete(f"/services/{service_id}", headers=admin_headers)

    assert client.get(f"/providers/{provider_id}").status_code == 404
    assert client.get(f"/services/{service_id}").status_code == 404
    assert client.get(f"/providers/{provider_id}/working-hours").status_code == 404

    # Admins can still see and reactivate them.
    assert (
        client.get(f"/providers/{provider_id}", headers=admin_headers).status_code
        == 200
    )
    assert (
        client.get(f"/services/{service_id}", headers=admin_headers).status_code == 200
    )
    assert (
        client.get(
            f"/providers/{provider_id}/working-hours", headers=admin_headers
        ).status_code
        == 200
    )
    reactivated = client.patch(
        f"/providers/{provider_id}", json={"is_active": True}, headers=admin_headers
    )
    assert reactivated.status_code == 200
    assert client.get(f"/providers/{provider_id}").status_code == 200


# Findings 14, 15: Alembic URL escaping and downgrade -----------------------


def test_alembic_percent_url_and_downgrade_reupgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A %XX sequence in the URL (as in an encoded password) must survive
    # the Alembic ConfigParser boundary.
    db_path = tmp_path / "db%40test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    # Re-upgrade after downgrade must work (enum type dropped on PG;
    # exercised here on SQLite for the sequence itself).
    command.upgrade(config, "head")
    assert db_path.exists()
