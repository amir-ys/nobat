"""Model registry.

Importing this module registers every domain table on
``SQLModel.metadata``; ``app.database`` and the Alembic environment rely
on that.
"""

from app.appointments.models import (
    TERMINAL_STATUSES,
    Appointment,
    AppointmentStatus,
)
from app.catalog.models import MAX_DURATION_MINUTES, Provider, Service, WorkingHours
from app.common.models import utcnow
from app.customers.models import Customer

__all__ = [
    "MAX_DURATION_MINUTES",
    "TERMINAL_STATUSES",
    "Appointment",
    "AppointmentStatus",
    "Customer",
    "Provider",
    "Service",
    "WorkingHours",
    "utcnow",
]
