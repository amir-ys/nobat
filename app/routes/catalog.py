"""Provider, service, working-hours, and customer endpoints (thin)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.database import SessionDep
from app.models import Customer, Provider, Service, WorkingHours
from app.routes.pagination import DEFAULT_PAGE_SIZE, LimitQuery, OffsetQuery
from app.schemas import (
    CustomerOut,
    ProviderCreate,
    ProviderOut,
    ProviderUpdate,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
    WorkingHoursCreate,
    WorkingHoursOut,
)
from app.security import is_admin, require_admin
from app.services import catalog

router = APIRouter(tags=["catalog"])
AdminOnly = [Depends(require_admin)]


@router.get("/providers", response_model=list[ProviderOut])
def list_providers(
    request: Request,
    session: SessionDep,
    include_inactive: Annotated[bool, Query()] = False,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = 0,
) -> list[Provider]:
    return catalog.list_providers(
        session,
        include_inactive=include_inactive,
        admin=is_admin(request),
        limit=limit,
        offset=offset,
    )


@router.get("/providers/{provider_id}", response_model=ProviderOut)
def get_provider(provider_id: int, request: Request, session: SessionDep) -> Provider:
    return catalog.get_provider(
        session, provider_id, include_inactive=is_admin(request)
    )


@router.post(
    "/providers",
    response_model=ProviderOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=AdminOnly,
)
def create_provider(payload: ProviderCreate, session: SessionDep) -> Provider:
    return catalog.create_provider(session, payload)


@router.patch(
    "/providers/{provider_id}",
    response_model=ProviderOut,
    dependencies=AdminOnly,
)
def update_provider(
    provider_id: int, payload: ProviderUpdate, session: SessionDep
) -> Provider:
    return catalog.update_provider(session, provider_id, payload)


@router.delete(
    "/providers/{provider_id}",
    response_model=ProviderOut,
    dependencies=AdminOnly,
)
def deactivate_provider(provider_id: int, session: SessionDep) -> Provider:
    return catalog.deactivate_provider(session, provider_id)


@router.get(
    "/providers/{provider_id}/working-hours",
    response_model=list[WorkingHoursOut],
)
def list_working_hours(
    provider_id: int, request: Request, session: SessionDep
) -> list[WorkingHours]:
    return catalog.list_working_hours(session, provider_id, admin=is_admin(request))


@router.post(
    "/providers/{provider_id}/working-hours",
    response_model=WorkingHoursOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=AdminOnly,
)
def create_working_hours(
    provider_id: int, payload: WorkingHoursCreate, session: SessionDep
) -> WorkingHours:
    return catalog.create_working_hours(session, provider_id, payload)


@router.delete(
    "/working-hours/{block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=AdminOnly,
)
def delete_working_hours(block_id: int, session: SessionDep) -> None:
    catalog.delete_working_hours(session, block_id)


@router.get("/services", response_model=list[ServiceOut])
def list_services(
    request: Request,
    session: SessionDep,
    include_inactive: Annotated[bool, Query()] = False,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = 0,
) -> list[Service]:
    return catalog.list_services(
        session,
        include_inactive=include_inactive,
        admin=is_admin(request),
        limit=limit,
        offset=offset,
    )


@router.get("/services/{service_id}", response_model=ServiceOut)
def get_service(service_id: int, request: Request, session: SessionDep) -> Service:
    return catalog.get_service(session, service_id, include_inactive=is_admin(request))


@router.post(
    "/services",
    response_model=ServiceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=AdminOnly,
)
def create_service(payload: ServiceCreate, session: SessionDep) -> Service:
    return catalog.create_service(session, payload)


@router.patch(
    "/services/{service_id}",
    response_model=ServiceOut,
    dependencies=AdminOnly,
)
def update_service(
    service_id: int, payload: ServiceUpdate, session: SessionDep
) -> Service:
    return catalog.update_service(session, service_id, payload)


@router.delete(
    "/services/{service_id}",
    response_model=ServiceOut,
    dependencies=AdminOnly,
)
def deactivate_service(service_id: int, session: SessionDep) -> Service:
    return catalog.deactivate_service(session, service_id)


@router.get("/customers", response_model=list[CustomerOut], dependencies=AdminOnly)
def list_customers(
    session: SessionDep,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = 0,
) -> list[Customer]:
    return catalog.list_customers(session, limit=limit, offset=offset)


@router.get(
    "/customers/{customer_id}",
    response_model=CustomerOut,
    dependencies=AdminOnly,
)
def get_customer(customer_id: int, session: SessionDep) -> Customer:
    return catalog.get_customer(session, customer_id)
