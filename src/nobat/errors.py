"""Domain errors raised by the service layer.

Services raise these instead of ``HTTPException`` so business logic stays
independent of the web framework.  ``nobat.main`` registers a handler that
renders them as ``{"detail": ...}`` with the matching status code, exactly
like FastAPI's own HTTP errors.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for errors that map onto an HTTP response."""

    status_code: int = 500

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(DomainError):
    status_code = 404

    def __init__(self, label: str) -> None:
        super().__init__(f"{label} not found")


class UnauthorizedError(DomainError):
    status_code = 401


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class UnprocessableError(DomainError):
    status_code = 422


class ServiceUnavailableError(DomainError):
    status_code = 503
