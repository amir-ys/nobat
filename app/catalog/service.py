"""Provider, service, and working-hours management."""

from __future__ import annotations

from sqlalchemy import Select
from sqlmodel import Session, select

from app.catalog.models import Provider, Service, WorkingHours
from app.catalog.schemas import (
    ProviderCreate,
    ProviderUpdate,
    ServiceCreate,
    ServiceUpdate,
    WorkingHoursCreate,
)
from app.common.persistence import (
    apply_updates,
    begin_write_transaction,
    get_required,
    save,
)
from app.errors import ConflictError, NotFoundError, UnauthorizedError


def _list_catalog[CatalogT: (Provider, Service)](
    session: Session,
    model: type[CatalogT],
    *,
    include_inactive: bool,
    admin: bool,
    label: str,
    limit: int,
    offset: int,
) -> list[CatalogT]:
    if include_inactive and not admin:
        raise UnauthorizedError(f"Admin API key required to include inactive {label}")
    statement = select(model).order_by(model.id)
    if not include_inactive:
        statement = statement.where(model.is_active)
    statement = statement.limit(limit).offset(offset)
    return list(session.exec(statement).all())


def _deactivate[CatalogT: (Provider, Service)](
    session: Session, item: CatalogT
) -> CatalogT:
    """Soft-delete: deactivating keeps appointment history intact."""
    item.is_active = False
    item.touch()
    return save(session, item)


def provider_lock_statement(provider_id: int) -> Select[tuple[Provider]]:
    """SELECT ... FOR UPDATE for one provider row (dialect permitting)."""
    return (
        select(Provider)
        .where(Provider.id == provider_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def lock_provider(session: Session, provider_id: int) -> Provider:
    """Lock the provider row for the rest of the transaction.

    Serializes per-provider check-then-write sequences (booking,
    rescheduling, working-hours creation) on PostgreSQL.
    ``populate_existing`` refreshes any stale identity-map copy.  On
    SQLite the clause is omitted by the dialect, so callers first take
    the write lock via :func:`begin_write_transaction`.
    """
    provider = session.exec(provider_lock_statement(provider_id)).first()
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
    return _list_catalog(
        session,
        Provider,
        include_inactive=include_inactive,
        admin=admin,
        label="providers",
        limit=limit,
        offset=offset,
    )


def get_provider(
    session: Session, provider_id: int, *, include_inactive: bool = False
) -> Provider:
    """Return a provider; inactive ones are hidden unless requested.

    Public detail lookups therefore 404 for deactivated providers, while
    admin/internal callers pass ``include_inactive=True`` (e.g. to
    reactivate via PATCH, or to report "not active" when booking).
    """
    provider = get_required(session, Provider, provider_id, "Provider")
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
    statement = (
        select(WorkingHours)
        .where(WorkingHours.provider_id == provider_id)
        .order_by(WorkingHours.weekday, WorkingHours.start_time)
    )
    return list(session.exec(statement).all())


def working_blocks(
    session: Session, provider_id: int, weekday: int
) -> list[WorkingHours]:
    """Working blocks for a provider on a weekday, earliest first."""
    statement = (
        select(WorkingHours)
        .where(WorkingHours.provider_id == provider_id)
        .where(WorkingHours.weekday == weekday)
        .order_by(WorkingHours.start_time)
    )
    return list(session.exec(statement).all())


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
            for block in working_blocks(session, provider_id, payload.weekday)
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
    block = get_required(session, WorkingHours, block_id, "Working-hours block")
    session.delete(block)
    session.commit()


# Services ----------------------------------------------------------------


def list_services(
    session: Session,
    *,
    include_inactive: bool,
    admin: bool,
    limit: int,
    offset: int,
) -> list[Service]:
    return _list_catalog(
        session,
        Service,
        include_inactive=include_inactive,
        admin=admin,
        label="services",
        limit=limit,
        offset=offset,
    )


def get_service(
    session: Session, service_id: int, *, include_inactive: bool = False
) -> Service:
    """Return a service; inactive ones are hidden unless requested."""
    service = get_required(session, Service, service_id, "Service")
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
