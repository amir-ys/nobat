"""Shared fixtures and helpers for the API tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from nobat.main import create_app

ADMIN_KEY = "test-admin-key"
TEHRAN = ZoneInfo("Asia/Tehran")


class CatalogData(TypedDict):
    provider_id: int
    service_id: int
    monday: date


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("ADMIN_API_KEY", ADMIN_KEY)
    app = create_app(f"sqlite:///{tmp_path}/test.db")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def admin_headers() -> dict[str, str]:
    return {"X-API-Key": ADMIN_KEY}


def next_weekday(weekday: int, min_days_ahead: int = 7) -> date:
    """A future date with the given weekday (Monday=0), at least a week out."""
    day = date.today() + timedelta(days=min_days_ahead)
    while day.weekday() != weekday:
        day += timedelta(days=1)
    return day


@pytest.fixture()
def monday() -> date:
    return next_weekday(0)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    """A Tehran-local datetime on ``day``."""
    return datetime.combine(day, time(hour, minute), tzinfo=TEHRAN)


@pytest.fixture()
def catalog(
    client: TestClient, admin_headers: dict[str, str], monday: date
) -> CatalogData:
    """Provider (Mon 09:00-12:00 Tehran) + 30-minute service."""
    provider = client.post(
        "/providers",
        json={"name": "Dr. Example", "timezone": "Asia/Tehran"},
        headers=admin_headers,
    )
    assert provider.status_code == 201, provider.text
    provider_id = provider.json()["id"]

    service = client.post(
        "/services",
        json={"name": "Consultation", "duration_minutes": 30, "price": 100},
        headers=admin_headers,
    )
    assert service.status_code == 201, service.text
    service_id = service.json()["id"]

    hours = client.post(
        f"/providers/{provider_id}/working-hours",
        json={"weekday": 0, "start_time": "09:00", "end_time": "12:00"},
        headers=admin_headers,
    )
    assert hours.status_code == 201, hours.text

    return {"provider_id": provider_id, "service_id": service_id, "monday": monday}


def book(
    client: TestClient,
    catalog: CatalogData,
    starts_at: datetime,
    phone: str = "+989120000000",
    name: str = "Sara",
) -> Response:
    """POST a booking for the catalog provider/service."""
    return client.post(
        "/appointments",
        json={
            "provider_id": catalog["provider_id"],
            "service_id": catalog["service_id"],
            "starts_at": starts_at.isoformat(),
            "customer": {"full_name": name, "phone": phone},
        },
    )
