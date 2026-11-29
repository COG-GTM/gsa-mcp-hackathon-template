"""Resource: what this server returns and where the data comes from."""

from __future__ import annotations

from fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    @mcp.resource("scorecard://info/about")
    def about() -> str:
        """Data source, update cadence and field meanings."""
        return (
            "College Scorecard MCP server\n\n"
            "Source: U.S. Department of Education College Scorecard API, "
            "served through api.data.gov.\n"
            "Updated: about once a year. Tools return the 'latest' release.\n"
            "Rates (admission_rate, completion_rate) are fractions from 0 to 1.\n"
            "Dollar amounts are U.S. dollars.\n"
            "Data dictionary: https://collegescorecard.ed.gov/data/documentation/"
        )
