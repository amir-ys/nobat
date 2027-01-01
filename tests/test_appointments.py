from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from tests.conftest import CatalogData, at, book


def test_health_and_ping(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ping").json() == {"message": "pong"}


def test_admin_auth_enforced(client: TestClient, admin_headers: dict[str, str]) -> None:
    # No key -> 401, wrong key -> 401, correct key -> 201.
    assert client.post("/providers", json={"name": "X"}).status_code == 401
    assert (
        client.post(
            "/providers", json={"name": "X"}, headers={"X-API-Key": "wrong"}
        ).status_code
        == 401
    )
    assert (
        client.post("/services", json={"name": "Y", "duration_minutes": 15}).status_code
        == 401
    )
    created = client.post("/providers", json={"name": "Dr. A"}, headers=admin_headers)
    assert created.status_code == 201
    assert created.json()["timezone"] == "Asia/Tehran"


def test_admin_fails_closed_without_configured_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    response = client.post(
        "/providers", json={"name": "X"}, headers={"X-API-Key": "anything"}
    )
    assert response.status_code == 503


def test_availability_generation(client: TestClient, catalog: CatalogData) -> None:
    response = client.get(
        "/availability",
        params={
            "provider_id": catalog["provider_id"],
            "service_id": catalog["service_id"],
            "date": catalog["monday"].isoformat(),
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["timezone"] == "Asia/Tehran"
    starts = [slot["starts_at"] for slot in body["slots"]]
    # 09:00-12:00 with 30-minute service -> 6 slots.
    assert len(starts) == 6
    assert starts[0].startswith(f"{catalog['monday'].isoformat()}T09:00")
    assert starts[-1].startswith(f"{catalog['monday'].isoformat()}T11:30")

    # A day without working hours has no slots.
    tuesday = catalog["monday"] + timedelta(days=1)
    response = client.get(
        "/availability",
        params={
            "provider_id": catalog["provider_id"],
            "service_id": catalog["service_id"],
            "date": tuesday.isoformat(),
        },
    )
    assert response.json()["slots"] == []


def test_successful_booking(client: TestClient, catalog: CatalogData) -> None:
    response = book(client, catalog, at(catalog["monday"], 9))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "booked"
    # Public booking responses carry no stored customer profile.
    assert "customer" not in body
    assert body["starts_at_local"].startswith(f"{catalog['monday'].isoformat()}T09:00")
    assert body["ends_at_local"].startswith(f"{catalog['monday'].isoformat()}T09:30")

    # The booked slot disappears from availability.
    availability = client.get(
        "/availability",
        params={
            "provider_id": catalog["provider_id"],
            "service_id": catalog["service_id"],
            "date": catalog["monday"].isoformat(),
        },
    ).json()
    assert len(availability["slots"]) == 5


def test_overlap_conflict_returns_409(client: TestClient, catalog: CatalogData) -> None:
    assert book(client, catalog, at(catalog["monday"], 9)).status_code == 201
    # Exact same slot, and a partially overlapping slot.
    assert (
        book(
            client, catalog, at(catalog["monday"], 9), phone="+989120000001"
        ).status_code
        == 409
    )
    assert (
        book(
            client, catalog, at(catalog["monday"], 9, 15), phone="+989120000001"
        ).status_code
        == 409
    )
    # Back-to-back is fine.
    assert (
        book(
            client, catalog, at(catalog["monday"], 9, 30), phone="+989120000001"
        ).status_code
        == 201
    )


def test_booking_outside_working_hours_rejected(
    client: TestClient, catalog: CatalogData
) -> None:
    monday = catalog["monday"]
    # Before opening, ending after closing, and a non-working day.
    assert book(client, catalog, at(monday, 8, 30)).status_code == 422
    assert book(client, catalog, at(monday, 11, 45)).status_code == 422
    assert book(client, catalog, at(monday + timedelta(days=1), 9)).status_code == 422
    # In the past.
    assert book(client, catalog, at(monday - timedelta(days=14), 9)).status_code == 422
    # Naive datetime without timezone.
    response = client.post(
        "/appointments",
        json={
            "provider_id": catalog["provider_id"],
            "service_id": catalog["service_id"],
            "starts_at": f"{monday.isoformat()}T10:00:00",
            "customer": {"full_name": "Sara", "phone": "+989120000000"},
        },
    )
    assert response.status_code == 422


def test_cancel_frees_slot(client: TestClient, catalog: CatalogData) -> None:
    created = book(client, catalog, at(catalog["monday"], 10))
    assert created.status_code == 201
    appointment_id = created.json()["id"]

    # Wrong phone cannot cancel.
    denied = client.post(
        f"/appointments/{appointment_id}/cancel", json={"phone": "+989999999999"}
    )
    assert denied.status_code == 403

    cancelled = client.post(
        f"/appointments/{appointment_id}/cancel", json={"phone": "+989120000000"}
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    # The slot can be booked again.
    assert (
        book(
            client, catalog, at(catalog["monday"], 10), phone="+989120000002"
        ).status_code
        == 201
    )


def test_reschedule_with_conflict_validation(
    client: TestClient, catalog: CatalogData
) -> None:
    monday = catalog["monday"]
    first = book(client, catalog, at(monday, 9))
    second = book(client, catalog, at(monday, 10), phone="+989120000001")
    assert first.status_code == second.status_code == 201
    first_id = first.json()["id"]

    # Rescheduling onto the other appointment conflicts.
    conflict = client.post(
        f"/appointments/{first_id}/reschedule",
        json={
            "starts_at": at(monday, 10).isoformat(),
            "phone": "+989120000000",
        },
    )
    assert conflict.status_code == 409

    # Rescheduling outside working hours is rejected.
    outside = client.post(
        f"/appointments/{first_id}/reschedule",
        json={
            "starts_at": at(monday, 13).isoformat(),
            "phone": "+989120000000",
        },
    )
    assert outside.status_code == 422

    # A free slot works, and the old slot becomes available again.
    moved = client.post(
        f"/appointments/{first_id}/reschedule",
        json={
            "starts_at": at(monday, 11).isoformat(),
            "phone": "+989120000000",
        },
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["starts_at_local"].startswith(f"{monday.isoformat()}T11:00")
    assert (
        book(client, catalog, at(monday, 9), phone="+989120000003").status_code == 201
    )


def test_status_transition(
    client: TestClient,
    catalog: CatalogData,
    admin_headers: dict[str, str],
) -> None:
    created = book(client, catalog, at(catalog["monday"], 9))
    appointment_id = created.json()["id"]

    # Status changes are admin-only.
    assert (
        client.patch(
            f"/appointments/{appointment_id}/status", json={"status": "completed"}
        ).status_code
        == 401
    )

    completed = client.patch(
        f"/appointments/{appointment_id}/status",
        json={"status": "completed"},
        headers=admin_headers,
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"

    # Terminal states cannot transition further.
    again = client.patch(
        f"/appointments/{appointment_id}/status",
        json={"status": "no_show"},
        headers=admin_headers,
    )
    assert again.status_code == 409


def test_unknown_provider_and_service_404(
    client: TestClient, catalog: CatalogData
) -> None:
    response = client.post(
        "/appointments",
        json={
            "provider_id": 9999,
            "service_id": catalog["service_id"],
            "starts_at": at(catalog["monday"], 9).isoformat(),
            "customer": {"full_name": "Sara", "phone": "+989120000000"},
        },
    )
    assert response.status_code == 404
    assert client.get("/providers/9999").status_code == 404
