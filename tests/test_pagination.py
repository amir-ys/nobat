"""Bounded pagination on every growing list endpoint."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import CatalogData, at, book


def test_provider_and_service_lists_are_paginated(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    for index in range(3):
        provider = client.post(
            "/providers",
            json={"name": f"Provider {index}"},
            headers=admin_headers,
        )
        assert provider.status_code == 201, provider.text
        service = client.post(
            "/services",
            json={"name": f"Service {index}", "duration_minutes": 30},
            headers=admin_headers,
        )
        assert service.status_code == 201, service.text

    first_page = client.get("/providers", params={"limit": 2})
    second_page = client.get("/providers", params={"limit": 2, "offset": 2})
    assert first_page.status_code == 200
    assert [item["name"] for item in first_page.json()] == [
        "Provider 0",
        "Provider 1",
    ]
    assert [item["name"] for item in second_page.json()] == ["Provider 2"]

    services = client.get("/services", params={"limit": 1, "offset": 1})
    assert [item["name"] for item in services.json()] == ["Service 1"]


def test_appointment_and_customer_lists_are_paginated(
    client: TestClient,
    admin_headers: dict[str, str],
    catalog: CatalogData,
) -> None:
    for index, hour in enumerate((9, 10, 11)):
        response = book(
            client,
            catalog,
            at(catalog["monday"], hour),
            phone=f"+98912000000{index}",
            name=f"Customer {index}",
        )
        assert response.status_code == 201, response.text

    appointments = client.get(
        "/appointments",
        params={"limit": 2, "offset": 1},
        headers=admin_headers,
    )
    assert appointments.status_code == 200
    assert [item["customer"]["full_name"] for item in appointments.json()] == [
        "Customer 1",
        "Customer 2",
    ]

    customers = client.get(
        "/customers",
        params={"limit": 2},
        headers=admin_headers,
    )
    assert [item["full_name"] for item in customers.json()] == [
        "Customer 0",
        "Customer 1",
    ]


@pytest.mark.parametrize(
    "path",
    ["/providers", "/services", "/customers", "/appointments"],
)
@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"limit": -1}, {"offset": -1}],
)
def test_pagination_bounds_are_validated(
    client: TestClient,
    admin_headers: dict[str, str],
    path: str,
    params: dict[str, int],
) -> None:
    response = client.get(path, params=params, headers=admin_headers)
    assert response.status_code == 422
