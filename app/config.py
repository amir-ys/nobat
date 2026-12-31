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
            database_url=os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL,
            admin_api_key=os.getenv("ADMIN_API_KEY") or None,
            auto_create_tables=(
                os.getenv("AUTO_CREATE_TABLES", "true").strip().lower()
                not in _FALSE_VALUES
            ),
        )


def get_settings() -> Settings:
    """Return the current settings (freshly read from the environment)."""
    return Settings.from_env()
