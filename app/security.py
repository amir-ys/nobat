"""Admin authentication via a shared API key.

Management endpoints require the ``X-API-Key`` header to match the
``ADMIN_API_KEY`` environment variable.  If the variable is not configured the
admin endpoints fail closed with HTTP 503 instead of silently becoming public.
"""

from __future__ import annotations

import os
import secrets

from fastapi import Header, HTTPException, Request, status


def _configured_key() -> str | None:
    key = os.getenv("ADMIN_API_KEY")
    return key if key else None


def is_admin(request: Request) -> bool:
    """True when the request carries a valid admin API key."""
    configured = _configured_key()
    supplied = request.headers.get("x-api-key")
    if not configured or not supplied:
        return False
    return secrets.compare_digest(supplied, configured)


def require_admin(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    configured = _configured_key()
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin API key is not configured on the server",
        )
    if not x_api_key or not secrets.compare_digest(x_api_key, configured):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin API key",
        )
