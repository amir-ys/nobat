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

from app.config import get_settings
from app.errors import ServiceUnavailableError, UnauthorizedError


def is_admin(request: Request) -> bool:
    """True when the request carries a valid admin API key."""
    configured = get_settings().admin_api_key
    supplied = request.headers.get("x-api-key")
    if not configured or not supplied:
        return False
    return secrets.compare_digest(supplied, configured)


def require_admin(
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """FastAPI dependency guarding admin-only endpoints."""
    configured = get_settings().admin_api_key
    if not configured:
        raise ServiceUnavailableError("Admin API key is not configured on the server")
    if not x_api_key or not secrets.compare_digest(x_api_key, configured):
        raise UnauthorizedError("Invalid or missing admin API key")
