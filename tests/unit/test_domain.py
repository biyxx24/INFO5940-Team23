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
    RunRecord,
    Selection,
    StepKind,
    TokenUsage,
    ToolCallRecord,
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


def test_uc4_adds_fields_with_defaults_and_one_step_kind() -> None:
    """UT-D1: change UC-4 keeps every type usable as it was built before."""
    assert [(kind.name, kind.value) for kind in StepKind][:7] == [
        ("SEARCH", "search"),
        ("READ_SECTION", "read_section"),
        ("FIGURE_LOOKUP", "figure_lookup"),
        ("CALCULATION", "calculation"),
        ("TOOL_ERROR", "tool_error"),
        ("LIMIT_REACHED", "limit_reached"),
        ("SECOND_ATTEMPT", "second_attempt"),
    ]
    assert StepKind.ANSWER_CHECK.value == "answer_check" and len(StepKind) == 8

    call = ToolCallRecord("search_report", {"query": "x"}, ["AAPL-FY2025-ITEM7-0000"], None)
    assert (call.call_id, call.attempt, call.status, call.error_code) == ("", 1, "ok", None)
    assert (call.started_ms, call.duration_ms) == (0, 0)
    later = ToolCallRecord(
        "calculate", {}, [], "boom", "call-9", 2, "failed", "TOOL_FAILURE", 1200, 35
    )
    assert (later.call_id, later.attempt, later.status) == ("call-9", 2, "failed")
    assert (later.error_code, later.started_ms, later.duration_ms) == ("TOOL_FAILURE", 1200, 35)

    record = RunRecord("2026-12-15T00:00:00+00:00", "q", Selection("AAPL", (2025,)), "c1")
    defaults = {
        "log_version": 1,
        "run_id": "",
        "finished_at": "",
        "model": "",
        "status": "",
        "error_code": None,
        "executed_tool_calls": 0,
        "repeated_tool_calls": 0,
        "blocked_tool_calls": 0,
        "budget_used": 0,
        "model_calls": 0,
        "second_attempt_reason": None,
        "output_errors": [],
        "failures_per_attempt": [],
        "removed_statement_count": 0,
        "anomalies": [],
        "faults": [],
        "question_length": 0,
        "conversation_reset": False,
    }
    names = [item.name for item in dataclasses.fields(record)]
    assert len(names) == 36 and names[17:] == list(defaults)
    assert {name: getattr(record, name) for name in defaults} == defaults
    assert record.output_errors is not RunRecord("t", "q", record.selection, "c2").output_errors

    changed = {
        "log_version": 2,
        "run_id": "r1",
        "finished_at": "2026-12-15T00:00:05+00:00",
        "model": "openai.gpt-4o",
        "status": "cancelled",
        "error_code": "CANCELLED",
        "executed_tool_calls": 7,
        "repeated_tool_calls": 2,
        "blocked_tool_calls": 1,
        "budget_used": 9,
        "model_calls": 4,
        "second_attempt_reason": "check_failed",
        "output_errors": ["answer: field required"],
        "failures_per_attempt": [2, 0],
        "removed_statement_count": 1,
        "anomalies": ["limit guard used"],
        "faults": ["index empty"],
        "question_length": 1,
        "conversation_reset": True,
    }
    full = dataclasses.replace(record, **changed)
    assert {name: getattr(full, name) for name in changed} == changed
    with pytest.raises(dataclasses.FrozenInstanceError):
        full.status = "answered"  # type: ignore[misc]
