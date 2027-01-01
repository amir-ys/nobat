"""Settings parsing (app.config) — the refactor's new seam."""

from __future__ import annotations

import pytest

from nobat.config import DEFAULT_DATABASE_URL, get_settings


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MIO_DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    monkeypatch.delenv("AUTO_CREATE_TABLES", raising=False)
    settings = get_settings()
    assert settings.database_url == DEFAULT_DATABASE_URL
    assert settings.admin_api_key is None
    assert settings.auto_create_tables is True


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db.example/nobat")
    monkeypatch.setenv("ADMIN_API_KEY", "secret-key")
    monkeypatch.setenv("AUTO_CREATE_TABLES", "false")
    settings = get_settings()
    assert settings.database_url == "postgresql+psycopg://db.example/nobat"
    assert settings.admin_api_key == "secret-key"
    assert settings.auto_create_tables is False


def test_settings_reread_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings are not cached, so key rotation needs no restart."""
    monkeypatch.setenv("ADMIN_API_KEY", "first")
    assert get_settings().admin_api_key == "first"
    monkeypatch.setenv("ADMIN_API_KEY", "second")
    assert get_settings().admin_api_key == "second"


def test_settings_prefixed_neon_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vercel's Neon integration may prefix the variable name."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv(
        "MIO_DATABASE_URL", "postgresql://user:pass@host/db?sslmode=require"
    )
    assert get_settings().database_url.startswith("postgresql+psycopg://")
