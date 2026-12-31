"""Request/response schemas, grouped by domain."""

from app.schemas.appointments import (
    AppointmentCancel,
    AppointmentCreate,
    AppointmentOut,
    AppointmentReschedule,
    AppointmentStatusUpdate,
    AvailabilityOut,
    SlotOut,
)
from app.schemas.catalog import (
    CustomerIn,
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

__all__ = [
    "AppointmentCancel",
    "AppointmentCreate",
    "AppointmentOut",
    "AppointmentReschedule",
    "AppointmentStatusUpdate",
    "AvailabilityOut",
    "CustomerIn",
    "CustomerOut",
    "ProviderCreate",
    "ProviderOut",
    "ProviderUpdate",
    "ServiceCreate",
    "ServiceOut",
    "ServiceUpdate",
    "SlotOut",
    "WorkingHoursCreate",
    "WorkingHoursOut",
]
