"""``find_financial_data``: one filed value of a fixed line item (BR-U2-12 to BR-U2-14).

When several selected reports filed a value for the same line item and year, the approved rule
(FR-6.3, D1) chooses one. The other values are not hidden: the tool names every selected report
that filed a different value, so a restated or split-adjusted figure is never compared as if
nothing had changed (BR-U2-58).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from langchain.tools import ToolRuntime, tool

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Figure, Selection
from reporttrace.storage.figures import FigureStore
from reporttrace.tools.errors import ToolError
from reporttrace.tools.formatting import format_figures

# Change request RC-1 proposes to take the value from the most recent selected report instead
# of the rule of FR-6.3 and D1. The team has not approved it, so the option is off and the
# approved rule applies. Do not switch it on before the requirements are changed.
USE_MOST_RECENT_REPORT = False


@dataclass(frozen=True)
class FigureLookup:
    """The value to use for one line item and year, and the other values that differ."""

    figures: list[Figure]
    differences: dict[str, list[Figure]] = field(default_factory=dict)


def normalise_line_item(line_item: str) -> str:
    """Lower-case the key and turn spaces and dashes into ``_``."""
    return "_".join(line_item.strip().lower().replace("-", " ").split())


def choose_figure(
    candidates: list[Figure], fiscal_year: int, *, most_recent_report: bool | None = None
) -> Figure | None:
    """The year's own report if selected, else the earliest selected report (FR-6.3, D1).

    With ``most_recent_report`` the value of the most recent selected report is chosen instead
    (the rule proposed in RC-1); the default is ``USE_MOST_RECENT_REPORT``, which is off.
    """
    of_year = [f for f in candidates if f.fiscal_year == fiscal_year]
    if not of_year:
        return None
    if USE_MOST_RECENT_REPORT if most_recent_report is None else most_recent_report:
        return max(of_year, key=lambda f: f.source_fiscal_year)
    own = [f for f in of_year if f.source_fiscal_year == fiscal_year]
    if own:
        return own[0]
    return min(of_year, key=lambda f: f.source_fiscal_year)


def other_values(candidates: list[Figure], chosen: Figure) -> list[Figure]:
    """Return what other reports filed for the same line item and year, if the value differs."""
    return [
        f
        for f in candidates
        if f.line_item == chosen.line_item
        and f.fiscal_year == chosen.fiscal_year
        and f.source_fiscal_year != chosen.source_fiscal_year
        and f.value != chosen.value
    ]


def lookup(
    line_item: str,
    fiscal_year: int,
    selection: Selection,
    store: FigureStore,
    *,
    most_recent_report: bool | None = None,
) -> FigureLookup:
    """Return the value to use for one line item and year, with the values that differ."""
    key = normalise_line_item(line_item)
    labels = store.line_item_labels()
    if key not in labels:
        listing = "; ".join(f"{k}: {label}" for k, label in labels.items())
        raise ToolError(
            "UNKNOWN_LINE_ITEM", f"'{line_item}' is not a line item. Use one of: {listing}."
        )
    # The store takes a list; the selection keeps its years as a tuple so it cannot change.
    reports = list(selection.fiscal_years)
    candidates = store.find(selection.ticker, key, reports)
    chosen = choose_figure(candidates, fiscal_year, most_recent_report=most_recent_report)
    if chosen is not None:
        different = other_values(candidates, chosen)
        return FigureLookup([chosen], {chosen.figure_id: different} if different else {})
    available: set[int] = set()
    for other in labels:
        available.update(f.fiscal_year for f in store.find(selection.ticker, other, reports))
    if fiscal_year not in available:
        years = ", ".join(f"FY{y}" for y in sorted(available)) or "none"
        raise ToolError(
            "YEAR_NOT_AVAILABLE",
            f"The selected reports hold no figures for FY{fiscal_year}. "
            f"Years with figures: {years}.",
        )
    return FigureLookup([])


def lookup_figures(
    line_item: str, fiscal_year: int, selection: Selection, store: FigureStore
) -> list[Figure]:
    """Return the value to use for one line item and year: zero or one figure."""
    return lookup(line_item, fiscal_year, selection, store).figures


@tool
def find_financial_data(
    line_item: str, fiscal_year: int, runtime: ToolRuntime[AgentContext]
) -> str:
    """Return the value that the company filed with the SEC for one line item and fiscal year.

    The year may be a selected year or an earlier year printed in a selected report. Use this
    for every figure in the answer instead of reading numbers from the text. When the selected
    reports filed different values for the same year, the result says so: name that difference
    in the answer and do not calculate a change between values of different reports.

    Args:
        line_item: One fixed line item key, for example "revenue", "net_income", "eps_diluted".
        fiscal_year: The fiscal year of the value.
    """
    context = runtime.context
    found = lookup(line_item, fiscal_year, context.selection, context.figures)
    labels = context.figures.line_item_labels()
    context.evidence.set_line_item_labels(labels)
    if not found.figures:
        label = labels.get(normalise_line_item(line_item), line_item)
        return f"No filed value of {label} for FY{fiscal_year} in the selected reports."
    context.evidence.add_figures(found.figures)
    for figure in found.figures:
        context.evidence.set_differences(
            figure.figure_id, found.differences.get(figure.figure_id, [])
        )
    return format_figures(found.figures, labels, found.differences)
