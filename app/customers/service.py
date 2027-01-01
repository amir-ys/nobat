"""Customer lookup and implicit creation during booking."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.common.persistence import get_required
from app.customers.models import Customer
from app.customers.schemas import CustomerIn


def list_customers(session: Session, *, limit: int, offset: int) -> list[Customer]:
    statement = select(Customer).order_by(Customer.id).limit(limit).offset(offset)
    return list(session.exec(statement).all())


def get_customer(session: Session, customer_id: int) -> Customer:
    return get_required(session, Customer, customer_id, "Customer")


def _customer_by_phone(session: Session, phone: str) -> Customer | None:
    return session.exec(select(Customer).where(Customer.phone == phone)).first()


def get_or_create_customer(session: Session, payload: CustomerIn) -> Customer:
    """Find the customer by phone, creating the record if needed.

    An existing customer's stored name/email are never modified here:
    public booking must not let anyone who knows a phone number overwrite
    that customer's profile.  Creation runs in a savepoint so that losing
    a concurrent insert race (unique phone) reuses the winning row instead
    of failing the booking with HTTP 500.
    """
    customer = _customer_by_phone(session, payload.phone)
    if customer is not None:
        return customer
    customer = Customer(**payload.model_dump())
    try:
        with session.begin_nested():
            session.add(customer)
            session.flush()
    except IntegrityError:
        existing = _customer_by_phone(session, payload.phone)
        if existing is None:
            raise
        return existing
    return customer
