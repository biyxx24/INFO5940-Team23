import dataclasses
import re
from datetime import date
from decimal import Decimal

import pytest

from reporttrace.domain import (
    EVIDENCE_ID_PATTERN,
    FIGURE_ID_PATTERN,
    CheckFailure,
    CheckResult,
    Figure,
    Selection,
    TokenUsage,
)


def test_selection_stores_years_in_ascending_order() -> None:
    assert Selection("AAPL", (2025, 2023)) == Selection("AAPL", (2023, 2025))
    assert Selection("AAPL", (2025, 2023)).fiscal_years == (2023, 2025)


def test_selection_converts_a_list_of_years_to_a_tuple() -> None:
    selection = Selection("AAPL", [2025, 2023])  # type: ignore[arg-type]
    assert selection == Selection("AAPL", (2023, 2025))
    assert isinstance(selection.fiscal_years, tuple)


def test_selection_years_cannot_be_changed_after_the_checks() -> None:
    years = [2025]
    selection = Selection("AAPL", years)  # type: ignore[arg-type]
    years.append(2024)
    assert selection.fiscal_years == (2025,)
    with pytest.raises(AttributeError):
        selection.fiscal_years.append(1066)  # type: ignore[attr-defined]
    with pytest.raises(dataclasses.FrozenInstanceError):
        selection.fiscal_years = (2021, 2022, 2023, 2024)  # type: ignore[misc]


def test_selection_with_two_or_three_years_is_a_comparison() -> None:
    assert not Selection("AAPL", (2025,)).is_comparison
    assert Selection("AAPL", (2024, 2025)).is_comparison
    assert Selection("AAPL", (2023, 2024, 2025)).is_comparison


@pytest.mark.parametrize(
    ("ticker", "years"),
    [
        ("aapl", (2025,)),
        ("TOOLONG", (2025,)),
        ("", (2025,)),
        ("AAPL", ()),
        ("AAPL", (2022, 2023, 2024, 2025)),
        ("AAPL", (2025, 2025)),
        ("AAPL", (1989,)),
        ("AAPL", (2101,)),
        ("AAPL", (True,)),
    ],
)
def test_selection_rejects_invalid_values(ticker: str, years: tuple[int, ...]) -> None:
    with pytest.raises(ValueError):
        Selection(ticker, years)


def test_selection_is_hashable() -> None:
    assert len({Selection("AAPL", (2025, 2024)), Selection("AAPL", (2024, 2025))}) == 1


def _figure(value: str) -> Figure:
    return Figure(
        figure_id="WMT-FIG-REV-FY2025-R2025",
        ticker="WMT",
        line_item="revenue",
        filed_label="Revenues",
        fiscal_year=2025,
        period_start=date(2024, 2, 1),
        period_end=date(2025, 1, 31),
        value=Decimal(value),
        unit="USD",
        source_fiscal_year=2025,
        filing_url="https://www.sec.gov/Archives/edgar/data/104169/a.htm",
    )


def test_figure_concept_is_none_when_not_recorded() -> None:
    assert _figure("680985000000").concept is None


def test_figure_concept_names_the_filed_concept() -> None:
    total = dataclasses.replace(_figure("680985000000"), concept="Revenues")
    net_sales = dataclasses.replace(
        _figure("674538000000"), concept="RevenueFromContractWithCustomerExcludingAssessedTax"
    )
    assert total.concept == "Revenues"
    assert net_sales.concept == "RevenueFromContractWithCustomerExcludingAssessedTax"


def test_check_result_passes_only_without_failures() -> None:
    assert CheckResult([]).passed
    assert not CheckResult([CheckFailure("answer", 0, "no citation", "text", "topic")]).passed


def test_token_usage_adds_up() -> None:
    total = TokenUsage(1, 2, 3).plus(TokenUsage(10, 20, 30))
    assert total == TokenUsage(11, 22, 33)


def test_shared_patterns_match_examples() -> None:
    assert re.match(EVIDENCE_ID_PATTERN, "AAPL-FY2025-ITEM1A-0003")
    assert re.match(EVIDENCE_ID_PATTERN, "AAPL-FY2025-I8N12-0000")
    assert not re.match(EVIDENCE_ID_PATTERN, "AAPL-FY25-ITEM1A-0003")
    assert re.match(FIGURE_ID_PATTERN, "AAPL-FIG-REV-FY2024-R2025")
    assert not re.match(FIGURE_ID_PATTERN, "AAPL-FIG-REV-FY2024")


def test_money_is_decimal() -> None:
    assert Decimal("1.10") + Decimal("2.20") == Decimal("3.30")
