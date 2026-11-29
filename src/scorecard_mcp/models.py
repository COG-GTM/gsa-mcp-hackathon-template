"""Shared field lists and helpers for College Scorecard records."""

from __future__ import annotations

from enum import Enum
from typing import Any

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


class ExtraField(str, Enum):
    """The extra values scorecard_get_school_fields can return.

    The model picks names from this list. The server maps each name to a
    Scorecard field and builds the request itself.
    """

    NET_PRICE = "net_price"
    MEDIAN_DEBT = "median_debt"
    ADMISSION_RATE = "admission_rate"
    COMPLETION_RATE = "completion_rate"
    MEDIAN_EARNINGS_10_YEARS = "median_earnings_10_years"


EXTRA_FIELDS = {
    ExtraField.NET_PRICE: "latest.cost.avg_net_price.overall",
    ExtraField.MEDIAN_DEBT: "latest.aid.median_debt.completers.overall",
    ExtraField.ADMISSION_RATE: "latest.admissions.admission_rate.overall",
    ExtraField.COMPLETION_RATE: "latest.completion.completion_rate_4yr_150nt",
    ExtraField.MEDIAN_EARNINGS_10_YEARS: "latest.earnings.10_yrs_after_entry.median",
}

OWNERSHIP = {1: "public", 2: "private nonprofit", 3: "private for-profit"}


def shape_school(record: dict[str, Any], fields: dict[str, str]) -> dict[str, Any]:
    """Rename Scorecard's dotted field names to short keys."""
    school = {key: record.get(field) for field, key in fields.items()}
    if "ownership" in school:
        school["ownership"] = OWNERSHIP.get(school["ownership"], school["ownership"])
    return school
