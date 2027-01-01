"""Admin authentication via a shared API key.

Management endpoints require the ``X-API-Key`` header to match the
``ADMIN_API_KEY`` environment variable.  If the variable is not configured
the admin endpoints fail closed with HTTP 503 instead of silently becoming
public.
"""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Header, Request

from nobat.config import get_settings
from nobat.errors import ServiceUnavailableError, UnauthorizedError


def _key_matches(supplied: str, configured: str) -> bool:
    """Constant-time key comparison that never raises on odd input.

    ``secrets.compare_digest`` rejects non-ASCII ``str`` values with
    ``TypeError``; headers can carry such bytes (decoded as Latin-1), so
    compare the UTF-8 encodings instead and treat any mismatch — including
    non-ASCII keys — as simply invalid.
    """
    return secrets.compare_digest(
        supplied.encode("utf-8", "surrogatepass"),
        configured.encode("utf-8", "surrogatepass"),
    )


def is_admin(request: Request) -> bool:
    """True when the request carries a valid admin API key."""
    configured = get_settings().admin_api_key
    supplied = request.headers.get("x-api-key")
    if not configured or not supplied:
        return False
    return _key_matches(supplied, configured)


def require_admin(
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """FastAPI dependency guarding admin-only endpoints."""
    configured = get_settings().admin_api_key
    if not configured:
        raise ServiceUnavailableError("Admin API key is not configured on the server")
    if not x_api_key or not _key_matches(x_api_key, configured):
        raise UnauthorizedError("Invalid or missing admin API key")
