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
    result_unit,
)
from reporttrace.tools.errors import ToolError
from tests.fakes.custom_library import filed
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
    # Changed by UC-3: a quoted operand is given with its scale, as the passage writes it.
    checked = check_operands(["104.2 billion"], ["AAPL-FY2025-ITEM7-0000"], evidence)
    assert checked.based_on_quoted
    assert checked.fiscal_year == 2025
    assert checked.values == [D("104200000000")]
    assert checked.labels == ["quoted figure 104.2 billion from AAPL-FY2025-ITEM7-0000"]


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
        operands=["96.2 billion", "104.2 billion"],
        operand_sources=["AAPL-FY2025-ITEM7-0000", "AAPL-FY2025-ITEM7-0000"],
        runtime=make_runtime(context),
    )
    assert text.startswith("[CALC-001] difference = 8000000000")
    assert "Unit: USD" in text
    assert text.endswith("Based on a quoted figure.")


# --- Peer review UC-3: quoted operands are whole numbers with their scale (BR-U2-60) --------

QUOTED = (
    "In fiscal 2025, as described in Item 7 and Note 12, Services net sales reached a record "
    "$104.2 billion on September 27, 2025, or 25% of net sales."
)
TABLE = "Total net sales 391,035 383,285 Cost of sales 210,352 214,137"
PID = "AAPL-FY2025-ITEM7-0000"


def _quoted_evidence(text: str = QUOTED) -> EvidenceRecord:
    evidence = EvidenceRecord()
    evidence.add_passages([_passage(text)])
    return evidence


@pytest.mark.parametrize(
    "operand",
    [
        "104.2",  # the scale is missing: 104.2 is not 104.2 billion
        "$104.2",
        "104.2 million",  # another scale
        "104.2%",  # another unit
        "4.2 billion",  # a part of the number
        "04.2 billion",
        "2 billion",
        "2025",  # a year
        "27",  # a day of a date
        "7",  # Item 7
        "12",  # Note 12
        "25",  # 25% without its percent sign
        "99.9 billion",  # not in the passage at all
    ],
)
def test_a_quoted_operand_must_be_a_whole_number_of_the_passage(operand: str) -> None:
    with pytest.raises(ToolError) as error:
        check_operands([operand], [PID], _quoted_evidence())
    assert error.value.code == "UNSUPPORTED_OPERAND"


def test_a_quoted_operand_without_its_scale_is_told_how_to_write_it() -> None:
    with pytest.raises(ToolError) as error:
        check_operands(["104.2"], [PID], _quoted_evidence())
    assert "$104.2 billion" in error.value.message


@pytest.mark.parametrize(
    "operand",
    ["104.2 billion", "$104.2 billion", "$104.2B", "104200000000", "$104,200,000,000"],
)
def test_a_quoted_operand_carries_its_full_size_and_unit(operand: str) -> None:
    checked = check_operands([operand], [PID], _quoted_evidence())
    assert checked.values == [D("104200000000")]
    assert checked.operands[0].unit == "USD"
    assert checked.based_on_quoted


def test_a_quoted_percentage_has_the_unit_percent() -> None:
    checked = check_operands(["25%"], [PID], _quoted_evidence())
    assert checked.values == [D(25)]
    assert checked.operands[0].unit == "percent"


def test_a_quoted_operand_keeps_the_sign_of_the_passage() -> None:
    evidence = _quoted_evidence(
        "The company recorded a net loss of $(5.0) billion and a charge of $2.0 billion."
    )
    assert check_operands(["-5.0 billion"], [PID], evidence).values == [D("-5000000000")]
    for wrong in ("5.0 billion", "-2.0 billion"):
        with pytest.raises(ToolError) as error:
            check_operands([wrong], [PID], evidence)
        assert error.value.code == "UNSUPPORTED_OPERAND"
    worded = _quoted_evidence("The segment had an operating loss of $3.0 billion.")
    assert check_operands(["-3.0 billion"], [PID], worded).values == [D("-3000000000")]
    assert check_operands(["3.0 billion"], [PID], worded).values == [D("3000000000")]


def test_a_figure_operand_may_be_written_with_a_scale_but_must_be_exact() -> None:
    evidence = EvidenceRecord()
    evidence.add_figures([_figure(2024, "391035000000")])
    source = ["AAPL-FIG-REV-FY2024-R2024"]
    assert check_operands(["391.035 billion"], source, evidence).values == [D("391035000000")]
    assert check_operands(["$391,035,000,000"], source, evidence).values == [D("391035000000")]
    for rounded in ("391.0 billion", "391 billion", "-391035000000"):
        with pytest.raises(ToolError) as error:
            check_operands([rounded], source, evidence)
        assert error.value.code == "UNSUPPORTED_OPERAND"


# --- Peer review UC-3: units and comparable operands (BR-U2-57, BR-U2-59) -------------------


def _unit(operation: str, figures: list[Figure], evidence: EvidenceRecord | None = None) -> str:
    evidence = evidence or EvidenceRecord()
    evidence.add_figures(figures)
    checked = check_operands(
        [f"{f.value:f}" for f in figures], [f.figure_id for f in figures], evidence
    )
    unit = result_unit(operation, checked.operands, evidence)
    assert unit is not None
    return unit


def _code(operation: str, figures: list[Figure]) -> str:
    with pytest.raises(ToolError) as error:
        _unit(operation, figures)
    return error.value.code


REV24 = filed("AAPL", "revenue", 2024, 2024, "391035000000")
REV25 = filed("AAPL", "revenue", 2025, 2025, "414530000000")
COST24 = filed("AAPL", "cost_of_revenue", 2024, 2024, "210352000000")
COST25 = filed("AAPL", "cost_of_revenue", 2025, 2025, "220960000000")
GROSS24 = filed("AAPL", "gross_profit", 2024, 2024, "180683000000")
GROSS25 = filed("AAPL", "gross_profit", 2025, 2025, "193570000000")
RND25 = filed("AAPL", "research_and_development", 2025, 2025, "34550000000")
EPS24 = filed("AAPL", "eps_diluted", 2024, 2024, "6.08")
EPS25 = filed("AAPL", "eps_diluted", 2025, 2025, "6.75")


@pytest.mark.parametrize("operation", ["sum", "difference", "percent_change", "percent_of"])
def test_dollars_and_dollars_per_share_are_not_combined(operation: str) -> None:
    assert _code(operation, [REV25, EPS25]) == "INCOMPATIBLE_UNITS"


def test_the_unit_of_the_result_follows_the_operation() -> None:
    assert _unit("sum", [REV24, REV25]) == "USD"
    assert _unit("difference", [REV24, REV25]) == "USD"
    assert _unit("difference", [EPS24, EPS25]) == "USD/shares"
    assert _unit("percent_change", [REV24, REV25]) == "percent"
    assert _unit("percent_of", [GROSS25, REV25]) == "percent"
    assert _unit("ratio", [GROSS25, REV25]) == "ratio"
    assert _unit("ratio", [REV25, EPS25]) == "USD per USD/shares"


def test_a_change_compares_one_line_item_with_the_earlier_year_first() -> None:
    assert _code("percent_change", [REV25, COST25]) == "NOT_COMPARABLE"
    assert _code("percent_change", [REV24, COST25]) == "NOT_COMPARABLE"
    assert _code("percent_change", [REV25, REV24]) == "NOT_COMPARABLE"
    assert _code("difference", [REV25, REV24]) == "NOT_COMPARABLE"
    assert _code("difference", [COST24, REV25]) == "NOT_COMPARABLE"
    # Two line items of one year may be subtracted: revenue minus cost of revenue.
    assert _unit("difference", [COST25, REV25]) == "USD"
    with pytest.raises(ToolError) as error:
        _unit("percent_change", [REV25, REV24])
    assert "earlier year first" in error.value.message


def test_a_quoted_number_and_a_filed_figure_need_the_same_unit() -> None:
    evidence = _quoted_evidence()
    evidence.add_figures([REV25])
    amount = check_operands(
        ["104.2 billion", "414530000000"], [PID, REV25.figure_id], evidence
    ).operands
    assert result_unit("percent_of", amount, evidence) == "percent"
    assert result_unit("difference", amount, evidence) == "USD"
    share = check_operands(["25%", "414530000000"], [PID, REV25.figure_id], evidence).operands
    for operation in ("sum", "difference", "percent_change", "percent_of"):
        with pytest.raises(ToolError) as error:
            result_unit(operation, share, evidence)
        assert error.value.code == "INCOMPATIBLE_UNITS"


def test_numbers_without_a_unit_sign_only_combine_within_one_passage() -> None:
    evidence = _quoted_evidence(TABLE)
    evidence.add_passages(
        [Passage("AAPL-FY2024-ITEM7-0000", "AAPL", 2024, "Item 7", 0, TABLE, "https://x")]
    )
    evidence.add_figures([REV25])
    same = check_operands(["383,285", "391,035"], [PID, PID], evidence).operands
    assert same[0].unit is None
    assert result_unit("percent_change", same, evidence) == "percent"
    assert result_unit("difference", same, evidence) is None
    other_passage = check_operands(
        ["383,285", "391,035"], ["AAPL-FY2024-ITEM7-0000", PID], evidence
    ).operands
    with_figure = check_operands(
        ["391,035", "414530000000"], [PID, REV25.figure_id], evidence
    ).operands
    for operands in (other_passage, with_figure):
        for operation in ("sum", "difference", "percent_change", "percent_of", "ratio"):
            with pytest.raises(ToolError) as error:
                result_unit(operation, operands, evidence)
            assert error.value.code == "INCOMPATIBLE_UNITS"
            assert "cannot be confirmed" in error.value.message


def test_a_result_passes_its_unit_and_its_measure_on(context: AgentContext) -> None:
    context.evidence.add_figures([REV24, REV25, GROSS24, GROSS25, RND25])
    runtime = make_runtime(context)

    def run(operation: str, *sources: str) -> str:
        values = []
        for source in sources:
            figure = context.evidence.figure(source)
            calculation = context.evidence.calculation(source)
            value = figure.value if figure else calculation.result if calculation else None
            values.append(f"{value:f}")
        return calculate.func(  # type: ignore[attr-defined]
            operation=operation, operands=values, operand_sources=list(sources), runtime=runtime
        )

    assert "Unit: percent" in run("percent_of", GROSS24.figure_id, REV24.figure_id)  # CALC-001
    assert "Unit: percent" in run("percent_of", GROSS25.figure_id, REV25.figure_id)  # CALC-002
    assert "Unit: percent" in run("percent_of", RND25.figure_id, REV25.figure_id)  # CALC-003
    assert "Unit: USD" in run("difference", REV24.figure_id, REV25.figure_id)  # CALC-004
    # The margins of two years are the same measure in the same unit.
    assert "Unit: percent" in run("difference", "CALC-001", "CALC-002")
    assert "Unit: percent" in run("percent_of", "CALC-004", REV24.figure_id)
    calculation = context.evidence.calculation("CALC-005")
    assert calculation is not None and calculation.unit == "percent"
    for operation, sources, code in [
        ("sum", ("CALC-002", REV25.figure_id), "INCOMPATIBLE_UNITS"),  # percent + dollars
        ("difference", ("CALC-002", "CALC-004"), "INCOMPATIBLE_UNITS"),
        ("percent_change", ("CALC-002", "CALC-003"), "NOT_COMPARABLE"),  # margin vs R&D share
        ("difference", ("CALC-002", "CALC-001"), "NOT_COMPARABLE"),  # later year first
    ]:
        with pytest.raises(ToolError) as error:
            run(operation, *sources)
        assert error.value.code == code, (operation, sources)
    assert len(context.evidence.calculations()) == 6


def test_operands_and_sources_must_pair_up() -> None:
    with pytest.raises(ToolError) as error:
        check_operands(["1", "2"], [PID], _quoted_evidence())
    assert error.value.code == "BAD_OPERANDS"
