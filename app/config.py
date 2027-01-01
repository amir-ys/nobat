"""Application settings, read from the environment in one place.

Settings are intentionally *not* cached: :func:`get_settings` re-reads the
environment on every call, so tests (and operators rotating a key) can change
``ADMIN_API_KEY`` without restarting the process.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

APP_NAME = "Nobat"
APP_VERSION = "0.2.0"  # keep in sync with pyproject.toml
APP_DESCRIPTION = "General appointment booking API"

DEFAULT_TIMEZONE = "Asia/Tehran"
DEFAULT_DATABASE_URL = "sqlite:///./nobat.db"

_FALSE_VALUES = {"0", "false", "no"}

# Vercel's Neon integration may inject the connection string under a
# prefixed name (the prefix is chosen when connecting the database).
_DATABASE_URL_VARS = ("DATABASE_URL", "MIO_DATABASE_URL", "POSTGRES_URL")


def _database_url_from_env() -> str:
    """First configured database URL, normalized for the psycopg driver."""
    for name in _DATABASE_URL_VARS:
        value = os.getenv(name, "").strip()
        if value:
            return _normalize_database_url(value)
    return DEFAULT_DATABASE_URL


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

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from environment variables."""
        return cls(
            database_url=_database_url_from_env(),
            admin_api_key=os.getenv("ADMIN_API_KEY") or None,
            auto_create_tables=(
                os.getenv("AUTO_CREATE_TABLES", "true").strip().lower()
                not in _FALSE_VALUES
            ),
        )


def get_settings() -> Settings:
    """Return the current settings (freshly read from the environment)."""
    return Settings.from_env()
