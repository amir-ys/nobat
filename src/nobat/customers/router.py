"""Customer endpoints (admin only, thin)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from nobat.auth.dependencies import require_admin
from nobat.common.pagination import DEFAULT_PAGE_SIZE, LimitQuery, OffsetQuery
from nobat.customers import service as customers
from nobat.customers.models import Customer
from nobat.customers.schemas import CustomerOut
from nobat.database import SessionDep

router = APIRouter(tags=["customers"])
AdminOnly = [Depends(require_admin)]


@router.get(
    "/customers",
    response_model=list[CustomerOut],
    dependencies=AdminOnly,
    summary="List customers (admin)",
)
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
    summary="Get a customer (admin)",
)
def get_customer(customer_id: int, session: SessionDep) -> Customer:
    return customers.get_customer(session, customer_id)
