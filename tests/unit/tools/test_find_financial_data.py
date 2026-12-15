from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Figure, Selection
from reporttrace.storage.figures import FigureStore
from reporttrace.tools.errors import ToolError
from reporttrace.tools.find_financial_data import (
    USE_MOST_RECENT_REPORT,
    choose_figure,
    find_financial_data,
    lookup,
    lookup_figures,
    normalise_line_item,
    other_values,
)
from tests.fakes.library import SampleLibrary
from tests.fakes.runtime import make_runtime

BOTH = Selection("AAPL", [2024, 2025])


def _figure(year: int, source: int) -> Figure:
    return Figure(
        figure_id=f"AAPL-FIG-REV-FY{year}-R{source}",
        ticker="AAPL",
        line_item="revenue",
        filed_label="Net sales",
        fiscal_year=year,
        period_start=None,
        period_end=date(year, 9, 30),
        value=Decimal(source),
        unit="USD",
        source_fiscal_year=source,
        filing_url="https://www.sec.gov/x",
    )


def test_the_years_own_report_wins_when_it_is_selected(library: SampleLibrary) -> None:
    [figure] = lookup_figures("revenue", 2024, BOTH, library.figures)
    assert figure.figure_id == "AAPL-FIG-REV-FY2024-R2024"


def test_an_earlier_year_comes_from_the_earliest_selected_report(library: SampleLibrary) -> None:
    [figure] = lookup_figures("revenue", 2023, BOTH, library.figures)
    assert figure.figure_id == "AAPL-FIG-REV-FY2023-R2024"
    [only_2025] = lookup_figures("revenue", 2023, Selection("AAPL", [2025]), library.figures)
    assert only_2025.figure_id == "AAPL-FIG-REV-FY2023-R2025"


def test_choose_figure_follows_fr_6_3_and_d1() -> None:
    assert choose_figure([_figure(2023, 2025), _figure(2023, 2024)], 2023) == _figure(2023, 2024)
    assert choose_figure([_figure(2024, 2025), _figure(2024, 2024)], 2024) == _figure(2024, 2024)
    assert choose_figure([_figure(2024, 2025)], 2023) is None


@pytest.mark.parametrize("text", ["Revenue", " net income ", "EPS-diluted", "eps diluted"])
def test_line_item_keys_are_normalised(text: str) -> None:
    assert normalise_line_item(text) in {"revenue", "net_income", "eps_diluted"}


def test_unknown_line_item_lists_the_keys(library: SampleLibrary) -> None:
    with pytest.raises(ToolError) as error:
        lookup_figures("ebitda", 2025, BOTH, library.figures)
    assert error.value.code == "UNKNOWN_LINE_ITEM"
    assert "revenue: Revenue" in error.value.message


def test_a_year_with_no_figures_at_all_is_a_tool_error(library: SampleLibrary) -> None:
    with pytest.raises(ToolError) as error:
        lookup_figures("revenue", 2019, BOTH, library.figures)
    assert error.value.code == "YEAR_NOT_AVAILABLE"
    assert "FY2023" in error.value.message


def test_a_missing_line_item_of_a_known_year_is_not_guessed(
    context: AgentContext, library: SampleLibrary
) -> None:
    # FY2022 has revenue (printed in the FY2024 report) but no total assets.
    assert lookup_figures("total_assets", 2022, BOTH, library.figures) == []
    text = find_financial_data.func(  # type: ignore[attr-defined]
        line_item="total_assets", fiscal_year=2022, runtime=make_runtime(context)
    )
    assert text == "No filed value of Total assets for FY2022 in the selected reports."
    assert context.evidence.figures() == []


def test_wrapper_shows_the_figure_and_adds_only_the_chosen_value(context: AgentContext) -> None:
    text = find_financial_data.func(  # type: ignore[attr-defined]
        line_item="revenue", fiscal_year=2025, runtime=make_runtime(context)
    )
    assert text.startswith("[AAPL-FIG-REV-FY2025-R2025] Revenue, FY2025 (period ")
    assert "414530000000 USD" in text
    assert "from the FY2025 report" in text
    assert [f.figure_id for f in context.evidence.figures()] == ["AAPL-FIG-REV-FY2025-R2025"]


# --- Peer review UC-3 -----------------------------------------------------------------------


class SpyStore(FigureStore):
    """Records the years that ``lookup`` asks the figure store for."""

    def __init__(self, inner: FigureStore) -> None:
        self._inner = inner
        self.asked: list[object] = []

    def find(self, ticker: str, line_item: str, source_fiscal_years: list[int]) -> list[Figure]:
        self.asked.append(source_fiscal_years)
        return self._inner.find(ticker, line_item, source_fiscal_years)

    def line_item_labels(self) -> dict[str, str]:
        return self._inner.line_item_labels()


def test_the_store_gets_a_list_and_the_selection_keeps_its_tuple(library: SampleLibrary) -> None:
    spy = SpyStore(library.figures)
    [figure] = lookup_figures("revenue", 2025, BOTH, spy)
    assert figure.figure_id == "AAPL-FIG-REV-FY2025-R2025"
    assert spy.asked == [[2024, 2025]]
    assert all(type(years) is list for years in spy.asked)
    assert BOTH.fiscal_years == (2024, 2025) and type(BOTH.fiscal_years) is tuple


def test_the_rule_proposed_in_rc_1_is_switched_off() -> None:
    assert USE_MOST_RECENT_REPORT is False
    own, later = _figure(2024, 2024), _figure(2024, 2025)
    assert choose_figure([later, own], 2024) == own
    assert choose_figure([later, own], 2024, most_recent_report=False) == own
    # The proposed rule, for the day the team approves it: the most recent selected report.
    assert choose_figure([later, own], 2024, most_recent_report=True) == later
    assert choose_figure(
        [_figure(2023, 2025), _figure(2023, 2024)], 2023, most_recent_report=True
    ) == (_figure(2023, 2025))


def test_other_values_are_the_different_values_of_other_reports() -> None:
    own, later = _figure(2024, 2024), _figure(2024, 2025)
    same = replace(_figure(2024, 2026), value=own.value)
    other_year = _figure(2023, 2025)
    assert other_values([own, later, same, other_year], own) == [later]
    assert other_values([own], own) == []


def test_the_sample_reports_agree_so_no_difference_is_reported(
    context: AgentContext, library: SampleLibrary
) -> None:
    found = lookup("revenue", 2024, BOTH, library.figures)
    assert [f.figure_id for f in found.figures] == ["AAPL-FIG-REV-FY2024-R2024"]
    assert found.differences == {}
    text = find_financial_data.func(  # type: ignore[attr-defined]
        line_item="revenue", fiscal_year=2024, runtime=make_runtime(context)
    )
    assert "Different value" not in text
    assert context.evidence.differences("AAPL-FIG-REV-FY2024-R2024") == []
    assert context.evidence.line_item_label("revenue") == "Revenue"
