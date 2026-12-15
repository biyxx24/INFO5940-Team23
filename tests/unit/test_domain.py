import re
from decimal import Decimal

import pytest

from reporttrace.domain import (
    EVIDENCE_ID_PATTERN,
    FIGURE_ID_PATTERN,
    CheckFailure,
    CheckResult,
    Selection,
    TokenUsage,
)


def test_selection_stores_years_in_ascending_order() -> None:
    assert Selection("AAPL", [2025, 2023]) == Selection("AAPL", [2023, 2025])
    assert Selection("AAPL", [2025, 2023]).fiscal_years == [2023, 2025]


def test_selection_with_two_or_three_years_is_a_comparison() -> None:
    assert not Selection("AAPL", [2025]).is_comparison
    assert Selection("AAPL", [2024, 2025]).is_comparison
    assert Selection("AAPL", [2023, 2024, 2025]).is_comparison


@pytest.mark.parametrize(
    ("ticker", "years"),
    [
        ("aapl", [2025]),
        ("TOOLONG", [2025]),
        ("", [2025]),
        ("AAPL", []),
        ("AAPL", [2022, 2023, 2024, 2025]),
        ("AAPL", [2025, 2025]),
        ("AAPL", [1989]),
        ("AAPL", [2101]),
        ("AAPL", [True]),
    ],
)
def test_selection_rejects_invalid_values(ticker: str, years: list[int]) -> None:
    with pytest.raises(ValueError):
        Selection(ticker, years)


def test_selection_is_hashable() -> None:
    assert len({Selection("AAPL", [2025, 2024]), Selection("AAPL", [2024, 2025])}) == 1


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
