"""Model registry.

Importing this module registers every domain table on
``SQLModel.metadata``; ``app.database`` and the Alembic environment rely
on that.
"""

from nobat.appointments.models import (
    TERMINAL_STATUSES,
    Appointment,
    AppointmentStatus,
)
from nobat.catalog.models import MAX_DURATION_MINUTES, Provider, Service, WorkingHours
from nobat.common.models import utcnow
from nobat.customers.models import Customer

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
