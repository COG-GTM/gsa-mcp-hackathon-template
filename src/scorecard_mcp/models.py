"""Shared field lists and helpers for College Scorecard records."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

# Typed tool parameters. FastMCP turns these into the JSON Schema the client
# sees and rejects any call that does not match before the tool body runs.
SchoolName = Annotated[
    str,
    Field(
        min_length=2,
        max_length=100,
        # \w rather than \p{L}: Python's re, used by many clients to
        # check a schema, does not support \p classes.
        pattern=r"^[\w .,'&()/\-]+$",
        description="Full or partial school name, e.g. 'Georgetown'.",
    ),
]
StateCode = Annotated[
    str,
    Field(pattern=r"^[A-Z]{2}$", description="Two-letter state code, e.g. 'DC'."),
]
SchoolId = Annotated[
    int,
    Field(
        ge=100000,
        le=99999999,
        description="Scorecard id from scorecard_search_schools, e.g. 131496.",
    ),
]
Page = Annotated[int, Field(ge=0, le=1000, description="Page number, from 0.")]
PerPage = Annotated[int, Field(ge=1, le=100, description="Results per page, 1-100.")]

# Scorecard field name -> key we return to the client.
SEARCH_FIELDS = {
    "id": "id",
    "school.name": "name",
    "school.city": "city",
    "school.state": "state",
    "school.school_url": "website",
    "latest.student.size": "undergraduate_enrollment",
}

DETAIL_FIELDS = {
    **SEARCH_FIELDS,
    "school.ownership": "ownership",
    "latest.admissions.admission_rate.overall": "admission_rate",
    "latest.cost.tuition.in_state": "tuition_in_state",
    "latest.cost.tuition.out_of_state": "tuition_out_of_state",
    "latest.completion.completion_rate_4yr_150nt": "completion_rate",
    "latest.earnings.10_yrs_after_entry.median": "median_earnings_10_years",
}

OWNERSHIP = {1: "public", 2: "private nonprofit", 3: "private for-profit"}


def shape_school(record: dict[str, Any], fields: dict[str, str]) -> dict[str, Any]:
    """Rename Scorecard's dotted field names to short keys."""
    school = {key: record.get(field) for field, key in fields.items()}
    if "ownership" in school:
        school["ownership"] = OWNERSHIP.get(school["ownership"], school["ownership"])
    return school
