"""``find_financial_data``: one filed value of a fixed line item (BR-U2-12 to BR-U2-14)."""

from __future__ import annotations

from langchain.tools import ToolRuntime, tool

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Figure, Selection
from reporttrace.storage.figures import FigureStore
from reporttrace.tools.errors import ToolError
from reporttrace.tools.formatting import format_figures


def normalise_line_item(line_item: str) -> str:
    """Lower-case the key and turn spaces and dashes into ``_``."""
    return "_".join(line_item.strip().lower().replace("-", " ").split())


def choose_figure(candidates: list[Figure], fiscal_year: int) -> Figure | None:
    """The year's own report if selected, else the earliest selected report (FR-6.3, D1)."""
    of_year = [f for f in candidates if f.fiscal_year == fiscal_year]
    if not of_year:
        return None
    own = [f for f in of_year if f.source_fiscal_year == fiscal_year]
    if own:
        return own[0]
    return min(of_year, key=lambda f: f.source_fiscal_year)


def lookup_figures(
    line_item: str, fiscal_year: int, selection: Selection, store: FigureStore
) -> list[Figure]:
    """Return the value to use for one line item and year: zero or one figure."""
    key = normalise_line_item(line_item)
    labels = store.line_item_labels()
    if key not in labels:
        listing = "; ".join(f"{k}: {label}" for k, label in labels.items())
        raise ToolError(
            "UNKNOWN_LINE_ITEM", f"'{line_item}' is not a line item. Use one of: {listing}."
        )
    candidates = store.find(selection.ticker, key, selection.fiscal_years)
    chosen = choose_figure(candidates, fiscal_year)
    if chosen is not None:
        return [chosen]
    available: set[int] = set()
    for other in labels:
        available.update(
            f.fiscal_year for f in store.find(selection.ticker, other, selection.fiscal_years)
        )
    if fiscal_year not in available:
        years = ", ".join(f"FY{y}" for y in sorted(available)) or "none"
        raise ToolError(
            "YEAR_NOT_AVAILABLE",
            f"The selected reports hold no figures for FY{fiscal_year}. "
            f"Years with figures: {years}.",
        )
    return []


@tool
def find_financial_data(
    line_item: str, fiscal_year: int, runtime: ToolRuntime[AgentContext]
) -> str:
    """Return the value that the company filed with the SEC for one line item and fiscal year.

    The year may be a selected year or an earlier year printed in a selected report. Use this
    for every figure in the answer instead of reading numbers from the text.

    Args:
        line_item: One fixed line item key, for example "revenue", "net_income", "eps_diluted".
        fiscal_year: The fiscal year of the value.
    """
    context = runtime.context
    figures = lookup_figures(line_item, fiscal_year, context.selection, context.figures)
    labels = context.figures.line_item_labels()
    if not figures:
        label = labels.get(normalise_line_item(line_item), line_item)
        return f"No filed value of {label} for FY{fiscal_year} in the selected reports."
    context.evidence.add_figures(figures)
    return format_figures(figures, labels)
