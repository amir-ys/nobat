"""Database models.

Importing this package registers every table on ``SQLModel.metadata``;
``app.database`` and the Alembic environment rely on that.
"""

from app.models.appointment import (
    TERMINAL_STATUSES,
    Appointment,
    AppointmentStatus,
)
from app.models.base import utcnow
from app.models.customer import Customer
from app.models.provider import Provider, WorkingHours
from app.models.service import MAX_DURATION_MINUTES, Service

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
