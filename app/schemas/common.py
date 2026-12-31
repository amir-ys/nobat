"""Shared schema building blocks and validated field types."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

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


#: IANA timezone name, e.g. ``Asia/Tehran``.
TimezoneName = Annotated[str, AfterValidator(_validate_timezone)]
#: Pragmatically validated email address.
EmailAddress = Annotated[str, AfterValidator(_validate_email)]
#: Datetime that must carry a timezone offset.
AwareDatetime = Annotated[datetime, AfterValidator(_require_aware)]

Name = Annotated[str, Field(min_length=1, max_length=200)]
Description = Annotated[str, Field(max_length=2000)]


class OutModel(BaseModel):
    """Base for response schemas built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)
