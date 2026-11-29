"""Pydantic models and enums for tool parameters and responses."""

from __future__ import annotations

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

CaseId = Annotated[
    str,
    StringConstraints(pattern=r"^CS-\d{4}-\d{6}$"),
    Field(description="Case number in the form CS-YYYY-NNNNNN, e.g. CS-2026-000123."),
]


class CaseStatus(str, Enum):
    """Where a case is in its life cycle."""

    RECEIVED = "received"
    IN_REVIEW = "in_review"
    AWAITING_DOCUMENTS = "awaiting_documents"
    DECIDED = "decided"
    CLOSED = "closed"


class Program(str, Enum):
    """Program office that owns a case."""

    BENEFITS = "benefits"
    GRANTS = "grants"
    PERMITS = "permits"


class PaginationParams(BaseModel):
    """Reusable pagination inputs for list-style tools."""

    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of items to return (1 to 100).",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Number of items to skip from the start of the result set.",
    )
