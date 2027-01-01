"""Application settings, read from the environment in one place.

Settings are intentionally *not* cached: :func:`get_settings` re-reads the
environment on every call, so tests (and operators rotating a key) can change
``ADMIN_API_KEY`` without restarting the process.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum

APP_NAME = "Nobat"
APP_VERSION = "0.2.0"  # keep in sync with pyproject.toml
APP_DESCRIPTION = "General appointment booking API"

DEFAULT_TIMEZONE = "Asia/Tehran"
DEFAULT_DATABASE_URL = "sqlite:///./nobat.db"

_FALSE_VALUES = {"0", "false", "no"}
_TRUE_VALUES = {"1", "true", "yes"}
_ALLOWED_DATABASE_SCHEMES = ("sqlite", "postgresql+psycopg")


class Environment(StrEnum):
    """Deployment environment; drives docs exposure and defaults."""

    local = "local"
    test = "test"
    staging = "staging"
    production = "production"


def _bool_from_env(name: str, *, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    raise ValueError(f"{name} must be a boolean (true/false), got {raw!r}")


def _optional_bool_from_env(name: str) -> bool | None:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return None
    return _bool_from_env(name, default=False)


def _environment_from_env() -> Environment:
    raw = (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "local").strip().lower()
    try:
        return Environment(raw)
    except ValueError:
        allowed = ", ".join(item.value for item in Environment)
        raise ValueError(
            f"ENVIRONMENT must be one of: {allowed}; got {raw!r}"
        ) from None


# Vercel's Neon integration may inject the connection string under a
# prefixed name (the prefix is chosen when connecting the database).
_DATABASE_URL_VARS = ("DATABASE_URL", "MIO_DATABASE_URL", "POSTGRES_URL")


def _database_url_from_env() -> str:
    """First configured database URL, normalized for the psycopg driver."""
    for name in _DATABASE_URL_VARS:
        value = os.getenv(name, "").strip()
        if value:
            return _validate_database_url(_normalize_database_url(value))
    return DEFAULT_DATABASE_URL


def _validate_database_url(url: str) -> str:
    scheme = url.split("://", 1)[0].split(":", 1)[0]
    if scheme not in _ALLOWED_DATABASE_SCHEMES:
        raise ValueError(
            f"DATABASE_URL must use sqlite or postgresql+psycopg, got scheme {scheme!r}"
        )
    return url


def _normalize_database_url(url: str) -> str:
    """Use psycopg v3 for plain PostgreSQL URLs (e.g. from Neon)."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


@dataclass(frozen=True)
class Settings:
    """Runtime configuration for the API."""

    database_url: str = DEFAULT_DATABASE_URL
    admin_api_key: str | None = None
    auto_create_tables: bool = True
    environment: Environment = Environment.local
    enable_docs: bool | None = None

    @property
    def docs_enabled(self) -> bool:
        """Interactive docs/OpenAPI: on outside production unless overridden."""
        if self.enable_docs is not None:
            return self.enable_docs
        return self.environment is not Environment.production

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from environment variables."""
        admin_key = os.getenv("ADMIN_API_KEY", "").strip() or None
        return cls(
            database_url=_database_url_from_env(),
            admin_api_key=admin_key,
            auto_create_tables=_bool_from_env("AUTO_CREATE_TABLES", default=True),
            environment=_environment_from_env(),
            enable_docs=_optional_bool_from_env("ENABLE_DOCS"),
        )


def get_settings() -> Settings:
    """Return the current settings (freshly read from the environment)."""
    return Settings.from_env()
