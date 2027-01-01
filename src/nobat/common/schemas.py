"""Shared schema building blocks and validated field types."""

from __future__ import annotations

import re
from datetime import datetime, time
from typing import Annotated, ClassVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Unknown timezone: {value}") from exc
    return value


def _validate_email(value: str) -> str:
    if not _EMAIL_RE.match(value):
        raise ValueError("Invalid email address")
    return value


def _require_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("starts_at must include a timezone offset")
    return value


def _require_naive_time(value: time) -> time:
    if value.tzinfo is not None:
        raise ValueError(
            "working-hours times must not include a timezone offset; "
            "they are interpreted in the provider's timezone"
        )
    return value


#: IANA timezone name, e.g. ``Asia/Tehran``.
TimezoneName = Annotated[str, AfterValidator(_validate_timezone)]
#: Pragmatically validated email address.
EmailAddress = Annotated[str, AfterValidator(_validate_email)]
#: Datetime that must carry a timezone offset.
AwareDatetime = Annotated[datetime, AfterValidator(_require_aware)]
#: Wall-clock time that must not carry a timezone offset.
NaiveTime = Annotated[time, AfterValidator(_require_naive_time)]

Name = Annotated[str, Field(min_length=1, max_length=200)]
Description = Annotated[str, Field(max_length=2000)]


class InputModel(BaseModel):
    """Base for request schemas: unknown fields are rejected, not ignored."""

    model_config = ConfigDict(extra="forbid")


class OutModel(BaseModel):
    """Base for response schemas built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class PartialUpdateModel(InputModel):
    """Base for PATCH schemas: omitted fields stay unchanged.

    Fields listed in ``non_nullable_fields`` may be omitted but must not be
    sent as explicit ``null`` (the underlying columns are NOT NULL, so a
    null would otherwise reach the database and fail with HTTP 500).
    Genuinely nullable fields (e.g. ``description``) may still be cleared
    by sending ``null``.
    """

    non_nullable_fields: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="before")
    @classmethod
    def _reject_explicit_nulls(cls, data: object) -> object:
        if isinstance(data, dict):
            for field in sorted(cls.non_nullable_fields):
                if field in data and data[field] is None:
                    raise ValueError(f"{field} must not be null")
        return data
