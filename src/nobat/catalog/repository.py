"""Database access for providers, services, and working hours.

Repositories only query and write rows; business rules and transaction
boundaries live in :mod:`nobat.catalog.service`.
"""

from __future__ import annotations

from sqlalchemy import Select
from sqlmodel import Session, select

from nobat.catalog.models import Provider, Service, WorkingHours
from nobat.common.persistence import get_required


def list_providers(
    session: Session, *, include_inactive: bool, limit: int, offset: int
) -> list[Provider]:
    statement = select(Provider).order_by(Provider.id)
    if not include_inactive:
        statement = statement.where(Provider.is_active)
    statement = statement.limit(limit).offset(offset)
    return list(session.exec(statement).all())


def get_provider(session: Session, provider_id: int) -> Provider:
    return get_required(session, Provider, provider_id, "Provider")


def list_services(
    session: Session, *, include_inactive: bool, limit: int, offset: int
) -> list[Service]:
    statement = select(Service).order_by(Service.id)
    if not include_inactive:
        statement = statement.where(Service.is_active)
    statement = statement.limit(limit).offset(offset)
    return list(session.exec(statement).all())


def get_service(session: Session, service_id: int) -> Service:
    return get_required(session, Service, service_id, "Service")


def provider_lock_statement(provider_id: int) -> Select[tuple[Provider]]:
    """SELECT ... FOR UPDATE for one provider row (dialect permitting)."""
    return (
        select(Provider)
        .where(Provider.id == provider_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def lock_provider(session: Session, provider_id: int) -> Provider | None:
    """Lock and refresh the provider row; ``None`` when it does not exist."""
    return session.exec(provider_lock_statement(provider_id)).first()


def list_working_hours(session: Session, provider_id: int) -> list[WorkingHours]:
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


def get_working_hours(session: Session, block_id: int) -> WorkingHours:
    return get_required(session, WorkingHours, block_id, "Working-hours block")


def delete_working_hours(session: Session, block: WorkingHours) -> None:
    session.delete(block)
    session.commit()
