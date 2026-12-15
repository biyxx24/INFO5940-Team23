"""Property-based tests of ``calculate`` (NFR-6.8)."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from reporttrace.tools.calculate import compute
from reporttrace.tools.errors import ToolError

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
