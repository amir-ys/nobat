"""Customer lookup and implicit creation during booking.

Rules live here; queries go through :mod:`nobat.customers.repository`.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from nobat.customers import repository
from nobat.customers.models import Customer
from nobat.customers.schemas import CustomerIn


def list_customers(session: Session, *, limit: int, offset: int) -> list[Customer]:
    return repository.list_customers(session, limit=limit, offset=offset)


def get_customer(session: Session, customer_id: int) -> Customer:
    return repository.get_customer(session, customer_id)


def get_or_create_customer(session: Session, payload: CustomerIn) -> Customer:
    """Find the customer by phone, creating the record if needed.

    An existing customer's stored name/email are never modified here:
    public booking must not let anyone who knows a phone number overwrite
    that customer's profile.  Creation runs in a savepoint so that losing
    a concurrent insert race (unique phone) reuses the winning row instead
    of failing the booking with HTTP 500.
    """
    customer = repository.get_by_phone(session, payload.phone)
    if customer is not None:
        return customer
    customer = Customer(**payload.model_dump())
    try:
        return repository.add_and_flush(session, customer)
    except IntegrityError:
        existing = repository.get_by_phone(session, payload.phone)
        if existing is None:
            raise
        return existing
