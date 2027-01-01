"""Regression tests for the CodeRabbit review findings on PR #1."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql, sqlite
from sqlmodel import Session

from app.appointments import service as appointments_service
from app.appointments.models import AppointmentStatus
from app.customers import service as customers_service
from app.customers.schemas import CustomerIn
from app.errors import ConflictError
from app.main import create_app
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


# Finding 1: DST slot generation -------------------------------------------


def test_availability_across_spring_forward(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    # 2027-03-14 is the US spring-forward Sunday: 02:00-03:00 does not
    # exist in America/New_York. Working 01:00-03:00 with a 60-minute
    # service is exactly one elapsed hour.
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
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    # 2027-11-07 is the US fall-back Sunday: 01:00-02:00 happens twice.
    # Working 00:00-03:00 with a 60-minute service is four elapsed hours.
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


# Findings 2, 3, 7: concurrency --------------------------------------------


def test_provider_lock_statement_uses_for_update_on_postgresql() -> None:
    statement = appointments_service._provider_lock_statement(1)
    pg_sql = str(statement.compile(dialect=postgresql.dialect()))
    sqlite_sql = str(statement.compile(dialect=sqlite.dialect()))
    assert "FOR UPDATE" in pg_sql
    # SQLite omits the clause; its write lock serializes writers instead.
    assert "FOR UPDATE" not in sqlite_sql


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
    real_lookup = customers_service._customer_by_phone
    calls = {"count": 0}

    def flaky_lookup(session: Session, phone: str) -> object:
        calls["count"] += 1
        if calls["count"] == 1:
            return None
        return real_lookup(session, phone)

    monkeypatch.setattr(customers_service, "_customer_by_phone", flaky_lookup)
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
