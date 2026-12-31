"""Provider, service, working-hours, and customer endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlmodel import Session, select

from app.booking import working_blocks
from app.database import get_session
from app.models import Customer, Provider, Service, WorkingHours, utcnow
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

router = APIRouter(tags=["catalog"])


def _get_or_404(session: Session, model, item_id: int, label: str):
    item = session.get(model, item_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found"
        )
    return item


# --------------------------------------------------------------------------- #
# Providers
# --------------------------------------------------------------------------- #
@router.get("/providers", response_model=list[ProviderOut])
def list_providers(
    request: Request,
    include_inactive: bool = Query(default=False),
    session: Session = Depends(get_session),
):
    statement = select(Provider).order_by(Provider.id)
    if not include_inactive:
        statement = statement.where(Provider.is_active == True)  # noqa: E712
    elif not is_admin(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin API key required to include inactive providers",
        )
    return session.exec(statement).all()


@router.get("/providers/{provider_id}", response_model=ProviderOut)
def get_provider(provider_id: int, session: Session = Depends(get_session)):
    return _get_or_404(session, Provider, provider_id, "Provider")


@router.post(
    "/providers",
    response_model=ProviderOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
def create_provider(payload: ProviderCreate, session: Session = Depends(get_session)):
    provider = Provider(**payload.model_dump())
    session.add(provider)
    session.commit()
    session.refresh(provider)
    return provider


@router.patch(
    "/providers/{provider_id}",
    response_model=ProviderOut,
    dependencies=[Depends(require_admin)],
)
def update_provider(
    provider_id: int,
    payload: ProviderUpdate,
    session: Session = Depends(get_session),
):
    provider = _get_or_404(session, Provider, provider_id, "Provider")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(provider, field, value)
    provider.updated_at = utcnow()
    session.add(provider)
    session.commit()
    session.refresh(provider)
    return provider


@router.delete(
    "/providers/{provider_id}",
    response_model=ProviderOut,
    dependencies=[Depends(require_admin)],
)
def deactivate_provider(provider_id: int, session: Session = Depends(get_session)):
    """Soft-delete: deactivating keeps appointment history intact."""
    provider = _get_or_404(session, Provider, provider_id, "Provider")
    provider.is_active = False
    provider.updated_at = utcnow()
    session.add(provider)
    session.commit()
    session.refresh(provider)
    return provider


# --------------------------------------------------------------------------- #
# Working hours
# --------------------------------------------------------------------------- #
@router.get(
    "/providers/{provider_id}/working-hours",
    response_model=list[WorkingHoursOut],
)
def list_working_hours(provider_id: int, session: Session = Depends(get_session)):
    _get_or_404(session, Provider, provider_id, "Provider")
    statement = (
        select(WorkingHours)
        .where(WorkingHours.provider_id == provider_id)
        .order_by(WorkingHours.weekday, WorkingHours.start_time)
    )
    return session.exec(statement).all()


@router.post(
    "/providers/{provider_id}/working-hours",
    response_model=WorkingHoursOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
def create_working_hours(
    provider_id: int,
    payload: WorkingHoursCreate,
    session: Session = Depends(get_session),
):
    _get_or_404(session, Provider, provider_id, "Provider")
    for block in working_blocks(session, provider_id, payload.weekday):
        if payload.start_time < block.end_time and block.start_time < payload.end_time:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Working-hours block overlaps an existing block that day",
            )
    block = WorkingHours(provider_id=provider_id, **payload.model_dump())
    session.add(block)
    session.commit()
    session.refresh(block)
    return block


@router.delete(
    "/working-hours/{block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
)
def delete_working_hours(block_id: int, session: Session = Depends(get_session)):
    block = _get_or_404(session, WorkingHours, block_id, "Working-hours block")
    session.delete(block)
    session.commit()


# --------------------------------------------------------------------------- #
# Services
# --------------------------------------------------------------------------- #
@router.get("/services", response_model=list[ServiceOut])
def list_services(
    request: Request,
    include_inactive: bool = Query(default=False),
    session: Session = Depends(get_session),
):
    statement = select(Service).order_by(Service.id)
    if not include_inactive:
        statement = statement.where(Service.is_active == True)  # noqa: E712
    elif not is_admin(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin API key required to include inactive services",
        )
    return session.exec(statement).all()


@router.get("/services/{service_id}", response_model=ServiceOut)
def get_service(service_id: int, session: Session = Depends(get_session)):
    return _get_or_404(session, Service, service_id, "Service")


@router.post(
    "/services",
    response_model=ServiceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
def create_service(payload: ServiceCreate, session: Session = Depends(get_session)):
    service = Service(**payload.model_dump())
    session.add(service)
    session.commit()
    session.refresh(service)
    return service


@router.patch(
    "/services/{service_id}",
    response_model=ServiceOut,
    dependencies=[Depends(require_admin)],
)
def update_service(
    service_id: int,
    payload: ServiceUpdate,
    session: Session = Depends(get_session),
):
    service = _get_or_404(session, Service, service_id, "Service")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(service, field, value)
    service.updated_at = utcnow()
    session.add(service)
    session.commit()
    session.refresh(service)
    return service


@router.delete(
    "/services/{service_id}",
    response_model=ServiceOut,
    dependencies=[Depends(require_admin)],
)
def deactivate_service(service_id: int, session: Session = Depends(get_session)):
    """Soft-delete: deactivating keeps appointment history intact."""
    service = _get_or_404(session, Service, service_id, "Service")
    service.is_active = False
    service.updated_at = utcnow()
    session.add(service)
    session.commit()
    session.refresh(service)
    return service


# --------------------------------------------------------------------------- #
# Customers (admin only; customers are created implicitly when booking)
# --------------------------------------------------------------------------- #
@router.get(
    "/customers",
    response_model=list[CustomerOut],
    dependencies=[Depends(require_admin)],
)
def list_customers(session: Session = Depends(get_session)):
    return session.exec(select(Customer).order_by(Customer.id)).all()


@router.get(
    "/customers/{customer_id}",
    response_model=CustomerOut,
    dependencies=[Depends(require_admin)],
)
def get_customer(customer_id: int, session: Session = Depends(get_session)):
    return _get_or_404(session, Customer, customer_id, "Customer")
