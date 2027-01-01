"""Provider, service, working-hours, and customer management."""

from __future__ import annotations

from sqlmodel import Session, select

from app.errors import ConflictError, NotFoundError, UnauthorizedError
from app.models import Customer, Provider, Service, WorkingHours
from app.schemas import (
    ProviderCreate,
    ProviderUpdate,
    ServiceCreate,
    ServiceUpdate,
    WorkingHoursCreate,
)
from app.services.booking_rules import working_blocks
from app.services.common import apply_updates, get_required, save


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


def create_working_hours(
    session: Session, provider_id: int, payload: WorkingHoursCreate
) -> WorkingHours:
    get_provider(session, provider_id, include_inactive=True)
    overlaps = any(
        payload.start_time < block.end_time and block.start_time < payload.end_time
        for block in working_blocks(session, provider_id, payload.weekday)
    )
    if overlaps:
        raise ConflictError("Working-hours block overlaps an existing block that day")
    block = WorkingHours(provider_id=provider_id, **payload.model_dump())
    return save(session, block)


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


# Customers (created implicitly when booking; read-only here) --------------


def list_customers(session: Session, *, limit: int, offset: int) -> list[Customer]:
    statement = select(Customer).order_by(Customer.id).limit(limit).offset(offset)
    return list(session.exec(statement).all())


def get_customer(session: Session, customer_id: int) -> Customer:
    return get_required(session, Customer, customer_id, "Customer")
