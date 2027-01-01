"""Customer schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.common.schemas import EmailAddress, Name, OutModel


class CustomerIn(BaseModel):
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
