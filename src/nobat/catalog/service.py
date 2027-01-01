"""Provider, service, and working-hours management.

Business rules and transaction boundaries live here; all database
queries and writes go through :mod:`nobat.catalog.repository`.
"""

from __future__ import annotations

from sqlmodel import Session

from nobat.catalog import repository
from nobat.catalog.models import Provider, Service, WorkingHours
from nobat.catalog.repository import provider_lock_statement  # noqa: F401  (re-export)
from nobat.catalog.schemas import (
    ProviderCreate,
    ProviderUpdate,
    ServiceCreate,
    ServiceUpdate,
    WorkingHoursCreate,
)
from nobat.common.persistence import apply_updates, begin_write_transaction, save
from nobat.errors import ConflictError, NotFoundError, UnauthorizedError


def _deactivate[CatalogT: (Provider, Service)](
    session: Session, item: CatalogT
) -> CatalogT:
    """Soft-delete: deactivating keeps appointment history intact."""
    item.is_active = False
    item.touch()
    return save(session, item)


def lock_provider(session: Session, provider_id: int) -> Provider:
    """Lock the provider row for the rest of the transaction.

    Serializes per-provider check-then-write sequences (booking,
    rescheduling, working-hours creation) on PostgreSQL.
    ``populate_existing`` refreshes any stale identity-map copy.  On
    SQLite the clause is omitted by the dialect, so callers first take
    the write lock via :func:`begin_write_transaction`.
    """
    provider = repository.lock_provider(session, provider_id)
    if provider is None:
        raise NotFoundError("Provider")
    return provider


# Providers ---------------------------------------------------------------


def list_providers(
    session: Session,
    *,
    include_inactive: bool,
    admin: bool,
    limit: int,
    offset: int,
) -> list[Provider]:
    if include_inactive and not admin:
        raise UnauthorizedError("Admin API key required to include inactive providers")
    return repository.list_providers(
        session, include_inactive=include_inactive, limit=limit, offset=offset
    )


def get_provider(
    session: Session, provider_id: int, *, include_inactive: bool = False
) -> Provider:
    """Return a provider; inactive ones are hidden unless requested.

    Public detail lookups therefore 404 for deactivated providers, while
    admin/internal callers pass ``include_inactive=True`` (e.g. to
    reactivate via PATCH, or to report "not active" when booking).
    """
    provider = repository.get_provider(session, provider_id)
    if not provider.is_active and not include_inactive:
        raise NotFoundError("Provider")
    return provider


def create_provider(session: Session, payload: ProviderCreate) -> Provider:
    return save(session, Provider(**payload.model_dump()))


def update_provider(
    session: Session, provider_id: int, payload: ProviderUpdate
) -> Provider:
    provider = get_provider(session, provider_id, include_inactive=True)
    return apply_updates(session, provider, payload.model_dump(exclude_unset=True))


def deactivate_provider(session: Session, provider_id: int) -> Provider:
    return _deactivate(
        session, get_provider(session, provider_id, include_inactive=True)
    )


# Working hours -----------------------------------------------------------


def list_working_hours(
    session: Session, provider_id: int, *, admin: bool = False
) -> list[WorkingHours]:
    get_provider(session, provider_id, include_inactive=admin)
    return repository.list_working_hours(session, provider_id)


def working_blocks(
    session: Session, provider_id: int, weekday: int
) -> list[WorkingHours]:
    """Working blocks for a provider on a weekday, earliest first."""
    return repository.working_blocks(session, provider_id, weekday)


def create_working_hours(
    session: Session, provider_id: int, payload: WorkingHoursCreate
) -> WorkingHours:
    # Lock before reading the existing blocks, exactly like the booking
    # path, so two concurrent overlapping blocks for one provider are
    # serialized and the second one conflicts instead of slipping past
    # the overlap check.  A missing provider still raises NotFoundError.
    begin_write_transaction(session)
    try:
        lock_provider(session, provider_id)
        overlaps = any(
            payload.start_time < block.end_time and block.start_time < payload.end_time
            for block in repository.working_blocks(
                session, provider_id, payload.weekday
            )
        )
        if overlaps:
            raise ConflictError(
                "Working-hours block overlaps an existing block that day"
            )
        block = WorkingHours(provider_id=provider_id, **payload.model_dump())
        return save(session, block)
    except Exception:
        session.rollback()
        raise


def delete_working_hours(session: Session, block_id: int) -> None:
    block = repository.get_working_hours(session, block_id)
    repository.delete_working_hours(session, block)


# Services ----------------------------------------------------------------


def list_services(
    session: Session,
    *,
    include_inactive: bool,
    admin: bool,
    limit: int,
    offset: int,
) -> list[Service]:
    if include_inactive and not admin:
        raise UnauthorizedError("Admin API key required to include inactive services")
    return repository.list_services(
        session, include_inactive=include_inactive, limit=limit, offset=offset
    )


def get_service(
    session: Session, service_id: int, *, include_inactive: bool = False
) -> Service:
    """Return a service; inactive ones are hidden unless requested."""
    service = repository.get_service(session, service_id)
    if not service.is_active and not include_inactive:
        raise NotFoundError("Service")
    return service


def create_service(session: Session, payload: ServiceCreate) -> Service:
    return save(session, Service(**payload.model_dump()))


def update_service(
    session: Session, service_id: int, payload: ServiceUpdate
) -> Service:
    service = get_service(session, service_id, include_inactive=True)
    return apply_updates(session, service, payload.model_dump(exclude_unset=True))


def deactivate_service(session: Session, service_id: int) -> Service:
    return _deactivate(session, get_service(session, service_id, include_inactive=True))
