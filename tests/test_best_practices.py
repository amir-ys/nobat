"""Best-practices hardening: strict inputs, docs exposure, settings."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel

import nobat.models  # noqa: F401  (registers tables)
from nobat.config import Environment, get_settings
from nobat.main import create_app
from tests.conftest import ADMIN_KEY


def test_unknown_input_field_is_rejected(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    response = client.post(
        "/providers",
        json={"name": "Dr. Example", "surprise": True},
        headers=admin_headers,
    )
    assert response.status_code == 422, response.text


def test_unknown_nested_input_field_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/appointments",
        json={
            "provider_id": 1,
            "service_id": 1,
            "starts_at": "2030-01-07T09:00:00+03:30",
            "customer": {
                "full_name": "Sara",
                "phone": "+989120000000",
                "nickname": "S",
            },
        },
    )
    assert response.status_code == 422, response.text


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("ADMIN_API_KEY", ADMIN_KEY)
    return TestClient(create_app(f"sqlite:///{tmp_path}/docs.db"))


def test_docs_hidden_in_production_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    with _client(tmp_path, monkeypatch) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/health").status_code == 200


def test_docs_can_be_enabled_explicitly_in_production(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("ENABLE_DOCS", "true")
    with _client(tmp_path, monkeypatch) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/openapi.json").status_code == 200


def test_docs_visible_outside_production(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    with _client(tmp_path, monkeypatch) as client:
        assert client.get("/openapi.json").status_code == 200


def test_invalid_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "prod")
    with pytest.raises(ValueError, match="ENVIRONMENT must be one of"):
        get_settings()


def test_environment_is_typed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "Production")
    settings = get_settings()
    assert settings.environment is Environment.production
    assert settings.docs_enabled is False


def test_invalid_database_scheme_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "mysql://user:pass@host/db")
    with pytest.raises(ValueError, match="DATABASE_URL must use"):
        get_settings()


def test_invalid_boolean_setting_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTO_CREATE_TABLES", "maybe")
    with pytest.raises(ValueError, match="AUTO_CREATE_TABLES must be a boolean"):
        get_settings()


def test_constraint_naming_convention_is_explicit() -> None:
    convention = SQLModel.metadata.naming_convention
    assert convention["ix"] == "ix_%(table_name)s_%(column_0_name)s"
    assert convention["fk"].startswith("fk_%(table_name)s_")
    assert convention["pk"] == "pk_%(table_name)s"
    # Existing index names already follow the convention.
    index_names = {
        index.name
        for table in SQLModel.metadata.tables.values()
        for index in table.indexes
    }
    assert "ix_customers_phone" in index_names
