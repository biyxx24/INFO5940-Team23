"""Property-based tests of ``calculate`` (NFR-6.8)."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import assume, given
from hypothesis import strategies as st

from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import Passage
from reporttrace.tools.calculate import check_operands, compute, result_unit
from reporttrace.tools.errors import ToolError
from tests.fakes.custom_library import filed

amounts = st.decimals(
    min_value=Decimal("-1e13"), max_value=Decimal("1e13"), places=2, allow_nan=False
)


@given(amounts, amounts)
def test_difference_is_exact(a: Decimal, b: Decimal) -> None:
    assert compute("difference", [a, b], ["x", "y"]).result == b - a


@given(st.lists(amounts, min_size=2, max_size=10))
def test_sum_is_exact_and_order_does_not_matter(values: list[Decimal]) -> None:
    forward = compute("sum", values, ["x"] * len(values)).result
    backward = compute("sum", list(reversed(values)), ["x"] * len(values)).result
    assert forward == backward == sum(values, Decimal(0))


@given(amounts.filter(lambda v: v != 0))
def test_percent_change_of_a_value_to_itself_is_zero(a: Decimal) -> None:
    assert compute("percent_change", [a, a], ["x", "y"]).result == 0


@given(amounts.filter(lambda v: v != 0), amounts)
def test_percent_of_is_one_hundred_times_the_ratio(b: Decimal, a: Decimal) -> None:
    ratio = compute("ratio", [a, b], ["x", "y"]).result
    percent = compute("percent_of", [a, b], ["x", "y"]).result
    assert abs(percent - ratio * 100) <= abs(percent) * Decimal("1e-25") + Decimal("1e-25")


@given(st.text(max_size=12), st.lists(amounts, min_size=2, max_size=2))
def test_any_other_operation_name_is_refused(name: str, values: list[Decimal]) -> None:
    if name in {"difference", "percent_change", "ratio", "percent_of", "sum"}:
        return
    try:
        compute(name, values, ["x", "y"])
    except ToolError as error:
        assert error.code == "UNKNOWN_OPERATION"
    else:  # pragma: no cover - would be a failure
        raise AssertionError("an unknown operation was accepted")


# --- Peer review UC-3: reverse properties, the tool must refuse wrong operands --------------

REVENUE = "AAPL-FIG-REV-FY2025-R2025"
PASSAGE = "AAPL-FY2025-ITEM7-0000"


@given(amounts, amounts.filter(lambda delta: delta != 0))
def test_an_operand_that_is_not_the_value_of_its_figure_is_refused(
    value: Decimal, delta: Decimal
) -> None:
    evidence = EvidenceRecord()
    evidence.add_figures([filed("AAPL", "revenue", 2025, 2025, f"{value:f}")])
    assert check_operands([f"{value:f}"], [REVENUE], evidence).values == [value]
    try:
        check_operands([f"{value + delta:f}"], [REVENUE], evidence)
    except ToolError as error:
        assert error.code == "UNSUPPORTED_OPERAND"
    else:  # pragma: no cover - would be a failure
        raise AssertionError("a changed operand was accepted")


@given(amounts, amounts, st.sampled_from(["sum", "difference", "percent_change", "percent_of"]))
def test_dollars_and_dollars_per_share_are_never_combined(
    a: Decimal, b: Decimal, operation: str
) -> None:
    evidence = EvidenceRecord()
    revenue = filed("AAPL", "revenue", 2025, 2025, f"{a:f}")
    eps = filed("AAPL", "eps_diluted", 2025, 2025, f"{b:f}")
    evidence.add_figures([revenue, eps])
    for pair in ([revenue, eps], [eps, revenue]):
        checked = check_operands(
            [f"{figure.value:f}" for figure in pair], [f.figure_id for f in pair], evidence
        )
        try:
            result_unit(operation, checked.operands, evidence)
        except ToolError as error:
            assert error.code == "INCOMPATIBLE_UNITS"
        else:  # pragma: no cover - would be a failure
            raise AssertionError("values of different units were combined")


@given(st.integers(min_value=10**4, max_value=10**12), st.data())
def test_a_part_of_a_longer_number_is_never_a_quoted_operand(
    whole: int, data: st.DataObject
) -> None:
    evidence = EvidenceRecord()
    text = f"Net sales were ${whole:,} million in fiscal 2025, as Note 12 explains."
    evidence.add_passages([Passage(PASSAGE, "AAPL", 2025, "Item 7", 0, text, "https://x")])
    digits = str(whole)
    start = data.draw(st.integers(0, len(digits) - 1))
    end = data.draw(st.integers(start + 1, len(digits)))
    part = digits[start:end]
    assume(part != digits and not part.startswith("0"))
    for operand in (part, f"${part}", f"{part} million", f"${part} million"):
        try:
            check_operands([operand], [PASSAGE], evidence)
        except ToolError as error:
            assert error.code == "UNSUPPORTED_OPERAND"
        else:  # pragma: no cover - would be a failure
            raise AssertionError(f"{operand} was accepted as a part of {whole:,}")
    exact = Decimal(whole) * 10**6
    for operand in (f"${whole:,} million", f"{whole} million", f"{exact:f}"):
        assert check_operands([operand], [PASSAGE], evidence).values == [exact]
