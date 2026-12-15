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
