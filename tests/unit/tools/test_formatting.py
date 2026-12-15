from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from reporttrace.domain import Calculation, Figure, Passage
from reporttrace.tools import ALL_TOOLS
from reporttrace.tools.formatting import (
    display_value,
    format_calculation,
    format_figures,
    format_passages,
)

D = Decimal


@pytest.mark.parametrize(
    ("value", "unit", "operation", "shown"),
    [
        (D("391035000000"), "USD", None, "$391.0 billion"),
        (D("414530000000"), "USD", None, "$414.5 billion"),
        (D("-23495000000"), "USD", None, "-$23.5 billion"),
        (D("104250000"), "USD", None, "$104.3 million"),
        (D("950000"), "USD", None, "$950,000"),
        (D("6.075"), "USD/shares", None, "$6.08"),
        (D("6.0084135691"), "", "percent_change", "6.0%"),
        (D("-25"), "", "percent_of", "-25.0%"),
        (D("0.755"), "", "ratio", "0.76"),
        (D("15000"), "shares", None, "15,000"),
        (D("1.235"), "", None, "1.24"),
    ],
)
def test_values_are_rounded_for_reading(
    value: Decimal, unit: str, operation: str | None, shown: str
) -> None:
    assert display_value(value, unit, operation) == shown


def test_passage_blocks_start_with_the_id_year_and_section() -> None:
    passage = Passage("AAPL-FY2025-ITEM7-0003", "AAPL", 2025, "Item 7", 3, "Text.", "u")
    assert format_passages([passage], {"Item 7": "MD&A"}) == (
        "[AAPL-FY2025-ITEM7-0003] FY2025, Item 7 (MD&A)\nText."
    )
    assert format_passages([passage]).startswith("[AAPL-FY2025-ITEM7-0003] FY2025, Item 7\n")


def test_figure_lines_show_period_value_label_and_source_report() -> None:
    figure = Figure(
        "AAPL-FIG-ASSETS-FY2024-R2025",
        "AAPL",
        "total_assets",
        "Assets",
        2024,
        None,
        date(2024, 9, 28),
        D("364980000000"),
        "USD",
        2025,
        "u",
    )
    assert format_figures([figure], {"total_assets": "Total assets"}) == (
        "[AAPL-FIG-ASSETS-FY2024-R2025] Total assets, FY2024 (as of 2024-09-28), "
        '364980000000 USD, filed label "Assets", from the FY2025 report'
    )


def test_calculation_text_has_result_and_formula() -> None:
    calculation = Calculation("CALC-001", "sum", [D(1), D(2)], ["a", "b"], D(3), "sum = 1 + 2")
    assert format_calculation(calculation) == "[CALC-001] sum = 3\nFormula: sum = 1 + 2"


def test_all_tools_are_the_four_tools_in_a_fixed_order() -> None:
    assert [t.name for t in ALL_TOOLS] == [
        "search_report",
        "read_section",
        "find_financial_data",
        "calculate",
    ]


# --- Peer review UC-3 -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "unit", "operation", "shown"),
    [
        (D("6.0084135691"), "percent", "percent_change", "6.0%"),
        (D("-2.5"), "percent", "difference", "-2.5%"),
        (D("0.755"), "ratio", "ratio", "0.76"),
        (D("23495000000"), "USD", "difference", "$23.5 billion"),
        (D("0.67"), "USD/shares", "difference", "$0.67"),
        (D("1.5"), "USD per USD/shares", "ratio", "1.50"),
    ],
)
def test_the_unit_of_a_result_decides_how_it_is_shown(
    value: Decimal, unit: str, operation: str, shown: str
) -> None:
    assert display_value(value, unit, operation) == shown


def test_figure_lines_show_the_concept_and_the_values_that_differ() -> None:
    own = Figure(
        "NVDA-FIG-EPSD-FY2024-R2024",
        "NVDA",
        "eps_diluted",
        "Earnings Per Share, Diluted",
        2024,
        date(2023, 1, 30),
        date(2024, 1, 28),
        D("11.93"),
        "USD/shares",
        2024,
        "u",
        "EarningsPerShareDiluted",
    )
    other = Figure(
        "NVDA-FIG-EPSD-FY2024-R2025",
        "NVDA",
        "eps_diluted",
        "Earnings Per Share, Diluted",
        2024,
        date(2023, 1, 30),
        date(2024, 1, 28),
        D("1.19"),
        "USD/shares",
        2025,
        "u",
    )
    text = format_figures([own], {"eps_diluted": "Diluted EPS"}, {own.figure_id: [other]})
    first, second = text.split("\n")
    assert first == (
        "[NVDA-FIG-EPSD-FY2024-R2024] Diluted EPS, FY2024 (period 2023-01-30 to 2024-01-28), "
        '11.93 USD/shares, filed label "Earnings Per Share, Diluted", '
        "us-gaap concept EarningsPerShareDiluted, from the FY2024 report"
    )
    assert second.startswith(
        "  Different value: the FY2025 report files 1.19 USD/shares for FY2024."
    )
    assert "\n" not in format_figures([other], {"eps_diluted": "Diluted EPS"})


def test_calculation_text_shows_the_unit_before_the_quoted_label() -> None:
    calculation = Calculation(
        "CALC-002", "percent_of", [D(1), D(4)], ["a", "b"], D(25), "f", True, 2025, "percent"
    )
    assert format_calculation(calculation) == (
        "[CALC-002] percent_of = 25\nFormula: f\nUnit: percent\nBased on a quoted figure."
    )
