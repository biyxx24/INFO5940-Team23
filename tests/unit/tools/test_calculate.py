from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from reporttrace.agent.context import AgentContext, EvidenceRecord
from reporttrace.domain import Figure, Passage
from reporttrace.tools.calculate import (
    OPERATIONS,
    calculate,
    check_operands,
    compute,
    parse_operand,
)
from reporttrace.tools.errors import ToolError
from tests.fakes.runtime import make_runtime

D = Decimal


def _figure(year: int, value: str, item: str = "revenue") -> Figure:
    return Figure(
        figure_id=f"AAPL-FIG-REV-FY{year}-R{year}",
        ticker="AAPL",
        line_item=item,
        filed_label="Net sales",
        fiscal_year=year,
        period_start=date(year - 1, 10, 1),
        period_end=date(year, 9, 30),
        value=D(value),
        unit="USD",
        source_fiscal_year=year,
        filing_url="https://www.sec.gov/x",
    )


def _passage(text: str) -> Passage:
    return Passage("AAPL-FY2025-ITEM7-0000", "AAPL", 2025, "Item 7", 0, text, "https://x")


def test_the_operation_list_is_fixed() -> None:
    assert list(OPERATIONS) == ["difference", "percent_change", "ratio", "percent_of", "sum"]


@pytest.mark.parametrize(
    ("operation", "operands", "expected"),
    [
        ("difference", ["100", "130"], D(30)),
        ("percent_change", ["200", "150"], D(-25)),
        ("ratio", ["3", "4"], D("0.75")),
        ("percent_of", ["45", "180"], D(25)),
        ("sum", ["1", "2", "3.5"], D("6.5")),
    ],
)
def test_each_operation_gives_the_exact_result(
    operation: str, operands: list[str], expected: Decimal
) -> None:
    values = [D(v) for v in operands]
    result = compute(operation, values, ["CALC-001"] * len(values))
    assert result.result == expected
    assert result.formula.startswith(f"{operation} = ")


def test_results_are_kept_exact_with_28_digits() -> None:
    result = compute("ratio", [D(1), D(3)], ["a", "b"])
    assert str(result.result) == "0.3333333333333333333333333333"


@pytest.mark.parametrize(
    ("operation", "operands", "code"),
    [
        ("power", [D(1), D(2)], "UNKNOWN_OPERATION"),
        ("difference", [D(1)], "BAD_OPERANDS"),
        ("sum", [D(1)] * 11, "BAD_OPERANDS"),
        ("percent_change", [D(0), D(5)], "DIVISION_BY_ZERO"),
        ("ratio", [D(5), D(0)], "DIVISION_BY_ZERO"),
        ("percent_of", [D(5), D(0)], "DIVISION_BY_ZERO"),
    ],
)
def test_rule_breaks_are_tool_errors(operation: str, operands: list[Decimal], code: str) -> None:
    with pytest.raises(ToolError) as error:
        compute(operation, operands, ["x"] * len(operands))
    assert error.value.code == code


def test_sources_must_have_one_entry_per_operand() -> None:
    with pytest.raises(ToolError) as error:
        compute("difference", [D(1), D(2)], ["x"])
    assert error.value.code == "BAD_OPERANDS"


@pytest.mark.parametrize("text", ["1e5", "NaN", "Infinity", "__import__('os')", "2+2", ""])
def test_operands_that_are_not_plain_numbers_are_refused(text: str) -> None:
    with pytest.raises(ToolError) as error:
        parse_operand(text)
    assert error.value.code == "BAD_OPERANDS"


@pytest.mark.parametrize(
    ("text", "value"), [("1,234.5", "1234.5"), ("$6.11", "6.11"), ("-3", "-3")]
)
def test_operands_may_carry_commas_and_dollar_signs(text: str, value: str) -> None:
    assert parse_operand(text) == D(value)


def test_an_operand_must_equal_its_figure() -> None:
    evidence = EvidenceRecord()
    evidence.add_figures([_figure(2024, "391035000000")])
    with pytest.raises(ToolError) as error:
        check_operands(["400000000000"], ["AAPL-FIG-REV-FY2024-R2024"], evidence)
    assert error.value.code == "UNSUPPORTED_OPERAND"


def test_an_operand_from_an_unknown_source_is_refused() -> None:
    with pytest.raises(ToolError) as error:
        check_operands(["5"], ["AAPL-FIG-REV-FY2024-R2024"], EvidenceRecord())
    assert error.value.code == "UNSUPPORTED_OPERAND"


def test_a_quoted_operand_marks_the_result_based_on_a_quoted_figure() -> None:
    evidence = EvidenceRecord()
    evidence.add_passages([_passage("Services net sales reached a record $104.2 billion.")])
    checked = check_operands(["104.2"], ["AAPL-FY2025-ITEM7-0000"], evidence)
    assert checked.based_on_quoted
    assert checked.fiscal_year == 2025
    assert checked.labels == ["quoted figure 104.2 from AAPL-FY2025-ITEM7-0000"]


def test_a_calculation_can_feed_another_and_passes_on_the_quoted_label() -> None:
    evidence = EvidenceRecord()
    first = compute(
        "sum", [D(1), D(2)], ["a", "b"], calculation_id="CALC-001", based_on_quoted=True
    )
    evidence.add_calculation(first)
    checked = check_operands(["3"], ["CALC-001"], evidence)
    assert checked.based_on_quoted
    assert checked.fiscal_year is None


def test_wrapper_numbers_calculations_and_writes_the_formula(context: AgentContext) -> None:
    context.evidence.add_figures([_figure(2024, "391035000000"), _figure(2025, "414530000000")])
    runtime = make_runtime(context)
    text = calculate.func(  # type: ignore[attr-defined]
        operation="percent_change",
        operands=["391035000000", "414530000000"],
        operand_sources=["AAPL-FIG-REV-FY2024-R2024", "AAPL-FIG-REV-FY2025-R2025"],
        runtime=runtime,
    )
    assert text.startswith("[CALC-001] percent_change = 6.0084135691178539")
    assert (
        "Formula: percent_change = (FY2025 Revenue 414530000000 - FY2024 Revenue 391035000000)"
        " / FY2024 Revenue 391035000000 x 100" in text
    )
    calculation = context.evidence.calculation("CALC-001")
    assert calculation is not None and calculation.fiscal_year is None
    second = calculate.func(  # type: ignore[attr-defined]
        operation="difference",
        operands=["391035000000", "414530000000"],
        operand_sources=["AAPL-FIG-REV-FY2024-R2024", "AAPL-FIG-REV-FY2025-R2025"],
        runtime=runtime,
    )
    assert second.startswith("[CALC-002] difference = 23495000000")


def test_wrapper_refuses_an_unknown_operation_before_checking_operands(
    context: AgentContext,
) -> None:
    with pytest.raises(ToolError) as error:
        calculate.func(  # type: ignore[attr-defined]
            operation="eval", operands=["1"], operand_sources=["x"], runtime=make_runtime(context)
        )
    assert error.value.code == "UNKNOWN_OPERATION"


def test_wrapper_shows_the_quoted_label(context: AgentContext) -> None:
    context.evidence.add_passages([_passage("Services reached $104.2 billion and $96.2 billion.")])
    text = calculate.func(  # type: ignore[attr-defined]
        operation="difference",
        operands=["96.2", "104.2"],
        operand_sources=["AAPL-FY2025-ITEM7-0000", "AAPL-FY2025-ITEM7-0000"],
        runtime=make_runtime(context),
    )
    assert text.endswith("Based on a quoted figure.")
