"""Checks shared by the tools."""

from __future__ import annotations

from reporttrace.domain import Selection
from reporttrace.tools.errors import ToolError


def require_selected_year(fiscal_year: int, selection: Selection) -> None:
    """Raise ``YEAR_NOT_SELECTED`` unless the year is one of the selected years (BR-U2-6)."""
    if fiscal_year not in selection.fiscal_years:
        years = ", ".join(f"FY{year}" for year in selection.fiscal_years)
        raise ToolError(
            "YEAR_NOT_SELECTED",
            f"FY{fiscal_year} is not one of the selected years. Use one of: {years}.",
        )
