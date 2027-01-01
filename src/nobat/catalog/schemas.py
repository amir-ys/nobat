"""Provider, service, and working-hours schemas."""

from __future__ import annotations

from datetime import datetime, time
from typing import Annotated

from pydantic import Field, model_validator

from nobat.catalog.models import MAX_DURATION_MINUTES
from nobat.common.schemas import (
    Description,
    InputModel,
    NaiveTime,
    Name,
    OutModel,
    PartialUpdateModel,
    TimezoneName,
)
from nobat.config import DEFAULT_TIMEZONE

DurationMinutes = Annotated[int, Field(gt=0, le=MAX_DURATION_MINUTES)]
Price = Annotated[float, Field(ge=0)]


class ProviderCreate(InputModel):
    name: Name
    description: Description | None = None
    timezone: TimezoneName = Field(default=DEFAULT_TIMEZONE, max_length=64)
    is_active: bool = True


class ProviderUpdate(PartialUpdateModel):
    non_nullable_fields = frozenset({"name", "timezone", "is_active"})

    name: Name | None = None
    description: Description | None = None
    timezone: TimezoneName | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class ProviderOut(OutModel):
    id: int
    name: str
    description: str | None
    timezone: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ServiceCreate(InputModel):
    name: Name
    description: Description | None = None
    duration_minutes: DurationMinutes
    price: Price | None = None
    is_active: bool = True


class ServiceUpdate(PartialUpdateModel):
    non_nullable_fields = frozenset({"name", "duration_minutes", "is_active"})

    name: Name | None = None
    description: Description | None = None
    duration_minutes: DurationMinutes | None = None
    price: Price | None = None
    is_active: bool | None = None


class ServiceOut(OutModel):
    id: int
    name: str
    description: str | None
    duration_minutes: int
    price: float | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WorkingHoursCreate(InputModel):
    weekday: int = Field(ge=0, le=6, description="Monday=0 ... Sunday=6")
    start_time: NaiveTime
    end_time: NaiveTime

    @model_validator(mode="after")
    def _check_order(self) -> WorkingHoursCreate:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class WorkingHoursOut(OutModel):
    id: int
    provider_id: int
    weekday: int
    start_time: time
    end_time: time
