"""Database access for customers; rules live in the service module."""

from __future__ import annotations

from sqlmodel import Session, select

from nobat.common.persistence import get_required
from nobat.customers.models import Customer


def list_customers(session: Session, *, limit: int, offset: int) -> list[Customer]:
    statement = select(Customer).order_by(Customer.id).limit(limit).offset(offset)
    return list(session.exec(statement).all())


def get_customer(session: Session, customer_id: int) -> Customer:
    return get_required(session, Customer, customer_id, "Customer")


def get_by_phone(session: Session, phone: str) -> Customer | None:
    return session.exec(select(Customer).where(Customer.phone == phone)).first()


def add_and_flush(session: Session, customer: Customer) -> Customer:
    """Insert inside the caller's savepoint so races can be recovered."""
    with session.begin_nested():
        session.add(customer)
        session.flush()
    return customer
