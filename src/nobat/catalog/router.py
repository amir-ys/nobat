"""Provider, service, and working-hours endpoints (thin)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from nobat.auth.dependencies import is_admin, require_admin
from nobat.catalog import service as catalog
from nobat.catalog.models import Provider, Service, WorkingHours
from nobat.catalog.schemas import (
    ProviderCreate,
    ProviderOut,
    ProviderUpdate,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
    WorkingHoursCreate,
    WorkingHoursOut,
)
from nobat.common.pagination import DEFAULT_PAGE_SIZE, LimitQuery, OffsetQuery
from nobat.database import SessionDep

router = APIRouter(tags=["catalog"])
AdminOnly = [Depends(require_admin)]


@router.get("/providers", response_model=list[ProviderOut], summary="List providers")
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


@router.get(
    "/providers/{provider_id}", response_model=ProviderOut, summary="Get a provider"
)
def get_provider(provider_id: int, request: Request, session: SessionDep) -> Provider:
    return catalog.get_provider(
        session, provider_id, include_inactive=is_admin(request)
    )


@router.post(
    "/providers",
    response_model=ProviderOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=AdminOnly,
    summary="Create a provider (admin)",
)
def create_provider(payload: ProviderCreate, session: SessionDep) -> Provider:
    return catalog.create_provider(session, payload)


@router.patch(
    "/providers/{provider_id}",
    response_model=ProviderOut,
    dependencies=AdminOnly,
    summary="Update a provider (admin)",
)
def update_provider(
    provider_id: int, payload: ProviderUpdate, session: SessionDep
) -> Provider:
    return catalog.update_provider(session, provider_id, payload)


@router.delete(
    "/providers/{provider_id}",
    response_model=ProviderOut,
    dependencies=AdminOnly,
    summary="Deactivate a provider (admin)",
)
def deactivate_provider(provider_id: int, session: SessionDep) -> Provider:
    return catalog.deactivate_provider(session, provider_id)


@router.get(
    "/providers/{provider_id}/working-hours",
    response_model=list[WorkingHoursOut],
    summary="List working hours",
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
    summary="Add working hours (admin)",
)
def create_working_hours(
    provider_id: int, payload: WorkingHoursCreate, session: SessionDep
) -> WorkingHours:
    return catalog.create_working_hours(session, provider_id, payload)


@router.delete(
    "/working-hours/{block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=AdminOnly,
    summary="Delete a working-hours block (admin)",
)
def delete_working_hours(block_id: int, session: SessionDep) -> None:
    catalog.delete_working_hours(session, block_id)


@router.get("/services", response_model=list[ServiceOut], summary="List services")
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


@router.get(
    "/services/{service_id}", response_model=ServiceOut, summary="Get a service"
)
def get_service(service_id: int, request: Request, session: SessionDep) -> Service:
    return catalog.get_service(session, service_id, include_inactive=is_admin(request))


@router.post(
    "/services",
    response_model=ServiceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=AdminOnly,
    summary="Create a service (admin)",
)
def create_service(payload: ServiceCreate, session: SessionDep) -> Service:
    return catalog.create_service(session, payload)


@router.patch(
    "/services/{service_id}",
    response_model=ServiceOut,
    dependencies=AdminOnly,
    summary="Update a service (admin)",
)
def update_service(
    service_id: int, payload: ServiceUpdate, session: SessionDep
) -> Service:
    return catalog.update_service(session, service_id, payload)


@router.delete(
    "/services/{service_id}",
    response_model=ServiceOut,
    dependencies=AdminOnly,
    summary="Deactivate a service (admin)",
)
def deactivate_service(service_id: int, session: SessionDep) -> Service:
    return catalog.deactivate_service(session, service_id)
