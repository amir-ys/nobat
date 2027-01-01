"""Shared, bounded pagination query parameters for list endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100

LimitQuery = Annotated[
    int,
    Query(
        ge=1,
        le=MAX_PAGE_SIZE,
        description=f"Maximum items to return (1-{MAX_PAGE_SIZE})",
    ),
]
OffsetQuery = Annotated[
    int,
    Query(ge=0, description="Number of items to skip"),
]
