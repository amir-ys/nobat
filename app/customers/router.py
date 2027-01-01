"""Customer endpoints (admin only, thin)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.auth.dependencies import require_admin
from app.common.pagination import DEFAULT_PAGE_SIZE, LimitQuery, OffsetQuery
from app.customers import service as customers
from app.customers.models import Customer
from app.customers.schemas import CustomerOut
from app.database import SessionDep

router = APIRouter(tags=["customers"])
AdminOnly = [Depends(require_admin)]


@router.get("/customers", response_model=list[CustomerOut], dependencies=AdminOnly)
def list_customers(
    session: SessionDep,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = 0,
) -> list[Customer]:
    return customers.list_customers(session, limit=limit, offset=offset)


@router.get(
    "/customers/{customer_id}",
    response_model=CustomerOut,
    dependencies=AdminOnly,
)
def get_customer(customer_id: int, session: SessionDep) -> Customer:
    return customers.get_customer(session, customer_id)
