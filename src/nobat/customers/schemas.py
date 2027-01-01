"""Customer schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from nobat.common.schemas import EmailAddress, InputModel, Name, OutModel


class CustomerIn(InputModel):
    full_name: Name
    phone: str = Field(min_length=3, max_length=32)
    email: EmailAddress | None = Field(default=None, max_length=320)


class CustomerOut(OutModel):
    id: int
    full_name: str
    phone: str
    email: str | None
    created_at: datetime
    updated_at: datetime
