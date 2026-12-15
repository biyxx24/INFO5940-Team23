"""``calculate``: a fixed list of operations on numbers from the evidence (BR-U2-15 to 19).

The operands are parsed with ``decimal.Decimal``; no text is ever evaluated as code (NFR-3.6).
Before anything is calculated, every operand is matched with its source, and the operands are
checked against each other: their units must fit the operation, a change must compare the same
measure with the earlier year first, and values that two reports state on different bases are
not mixed (BR-U2-57, BR-U2-59, BR-U2-60).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, localcontext

from langchain.tools import ToolRuntime, tool

from reporttrace.agent.context import AgentContext, EvidenceRecord
from reporttrace.domain import Calculation, Figure, Passage
from reporttrace.tools.errors import ToolError
from reporttrace.tools.formatting import (
    PERCENT_OPERATIONS,
    PERCENT_UNIT,
    RATIO_UNIT,
    format_calculation,
)
from reporttrace.tools.numbers import (
    ShownNumber,
    direction_of,
    find_numbers,
    same_as_written,
)

PRECISION = 28
MAX_SUM_OPERANDS = 10
CHANGE_OPERATIONS = frozenset({"difference", "percent_change"})


@dataclass(frozen=True)
class Operation:
    """One allowed operation: its operand counts, its function, and how to write it."""

    min_operands: int
    max_operands: int
    apply: Callable[[list[Decimal]], Decimal]
    template: Callable[[list[str]], str]
    divisor_index: int | None


def _percent_change(v: list[Decimal]) -> Decimal:
    return (v[1] - v[0]) / v[0] * 100


OPERATIONS: dict[str, Operation] = {
    "difference": Operation(2, 2, lambda v: v[1] - v[0], lambda t: f"{t[1]} - {t[0]}", None),
    "percent_change": Operation(
        2, 2, _percent_change, lambda t: f"({t[1]} - {t[0]}) / {t[0]} x 100", 0
    ),
    "ratio": Operation(2, 2, lambda v: v[0] / v[1], lambda t: f"{t[0]} / {t[1]}", 1),
    "percent_of": Operation(
        2, 2, lambda v: v[0] / v[1] * 100, lambda t: f"{t[0]} / {t[1]} x 100", 1
    ),
    "sum": Operation(2, MAX_SUM_OPERANDS, lambda v: sum(v, Decimal(0)), " + ".join, None),
}


def read_operand(text: str) -> ShownNumber:
    """Read one operand written by the model: one finite decimal number and nothing else.

    A sign, a dollar sign, thousands separators, a percent sign, and a scale ("104.2 billion",
    "$999B") may be part of it.
    """
    cleaned = re.sub(r"\$\s+", "$", text.strip())
    numbers = find_numbers(cleaned, mask_context=False)
    whole = (
        len(numbers) == 1
        and numbers[0].start == 0
        and numbers[0].end == len(cleaned)
        and numbers[0].known_scale
        and not re.search(r"\dx\)?$", cleaned, re.IGNORECASE)
    )
    if not whole:
        raise ToolError("BAD_OPERANDS", f"'{text}' is not a number.")
    return numbers[0]


def parse_operand(text: str) -> Decimal:
    """Parse one operand written by the model; only finite decimal numbers pass."""
    return read_operand(text).signed_value


def _spec(operation: str, count: int) -> Operation:
    spec = OPERATIONS.get(operation)
    if spec is None:
        names = ", ".join(OPERATIONS)
        raise ToolError("UNKNOWN_OPERATION", f"'{operation}' is not allowed. Use one of: {names}.")
    if not spec.min_operands <= count <= spec.max_operands:
        wanted = (
            str(spec.min_operands)
            if spec.min_operands == spec.max_operands
            else f"{spec.min_operands} to {spec.max_operands}"
        )
        raise ToolError("BAD_OPERANDS", f"{operation} needs {wanted} operands, not {count}.")
    return spec


def compute(
    operation: str,
    operands: list[Decimal],
    operand_sources: list[str],
    *,
    calculation_id: str = "CALC-000",
    labels: list[str] | None = None,
    based_on_quoted: bool = False,
    fiscal_year: int | None = None,
    unit: str | None = None,
) -> Calculation:
    """Apply one operation from the fixed list with 28 significant digits."""
    spec = _spec(operation, len(operands))
    if len(operand_sources) != len(operands):
        raise ToolError("BAD_OPERANDS", "Give exactly one source ID for each operand.")
    if spec.divisor_index is not None and operands[spec.divisor_index] == 0:
        raise ToolError("DIVISION_BY_ZERO", f"{operation} would divide by zero.")
    with localcontext() as context:
        context.prec = PRECISION
        result = +spec.apply(operands)
    shown = labels or [f"{value:f}" for value in operands]
    formula = f"{operation} = {spec.template(shown)}"
    return Calculation(
        calculation_id=calculation_id,
        operation=operation,
        operands=list(operands),
        operand_sources=list(operand_sources),
        result=result,
        formula=formula,
        based_on_quoted=based_on_quoted,
        fiscal_year=fiscal_year,
        unit=unit,
    )


@dataclass(frozen=True)
class Operand:
    """One operand after it was matched with its source.

    ``unit`` is ``None`` when it cannot be confirmed (a quoted number without a currency or
    percent sign). ``measure`` names what the value measures: a line item key for a filed
    figure, the operation and its inputs for a calculation, ``None`` for a quoted figure.
    """

    value: Decimal
    source: str
    label: str
    unit: str | None
    fiscal_year: int | None
    measure: str | None = None
    quoted: bool = False
    scale: Decimal = Decimal(1)
    figure: Figure | None = None


@dataclass(frozen=True)
class CheckedOperands:
    """Operands that match their sources, with what the calculation inherits from them."""

    values: list[Decimal]
    labels: list[str]
    based_on_quoted: bool
    fiscal_year: int | None
    operands: list[Operand] = field(default_factory=list)


def _measure(source: str, evidence: EvidenceRecord, depth: int = 0) -> str | None:
    figure = evidence.figure(source)
    if figure is not None:
        return figure.line_item
    calculation = evidence.calculation(source)
    if calculation is None or depth > MAX_SUM_OPERANDS:
        return None
    parts = [_measure(inner, evidence, depth + 1) for inner in calculation.operand_sources]
    if any(part is None for part in parts):
        return None
    return f"{calculation.operation}({', '.join(str(part) for part in parts)})"


def _quoted_operand(text: str, number: ShownNumber, passage: Passage) -> Operand:
    """Match a quoted figure with a whole number of its passage (BR-U2-60)."""
    source = passage.evidence_id
    candidates = find_numbers(passage.text)
    match = next((c for c in candidates if same_as_written(number, c)), None)
    if match is None and number.scale == 1 and not number.is_percent:
        # Written out in full: 104200000000 for "$104.2 billion".
        match = next(
            (
                c
                for c in candidates
                if c.known_scale
                and c.scale != 1
                and not c.is_percent
                and not c.looks_like_a_year
                and c.value == number.digits
                and (c.is_currency or not number.is_currency)
            ),
            None,
        )
    if match is None:
        near = next(
            (
                c
                for c in candidates
                if c.digits == number.digits and c.decimals == number.decimals and c.known_scale
            ),
            None,
        )
        if near is not None and (near.scale != number.scale or near.is_percent):
            raise ToolError(
                "UNSUPPORTED_OPERAND",
                f"The passage {source} writes {near.text}, not {text.strip()}. Give the operand "
                f"with its scale or percent sign as written, for example '{near.text}', or "
                "write the amount out in full.",
            )
        raise ToolError(
            "UNSUPPORTED_OPERAND",
            f"The passage {source} does not contain the number {text.strip()}. The operand "
            "must be a whole number of the passage: a part of a longer number, a year, a date, "
            "or a section number is not a figure.",
        )
    below_zero = match.negative or direction_of(passage.text, match).below_zero
    if match.negative and not number.negative:
        raise ToolError(
            "UNSUPPORTED_OPERAND",
            f"The passage {source} writes {match.text} as a negative amount. Give the operand "
            "with a minus sign.",
        )
    if number.negative and not below_zero:
        raise ToolError(
            "UNSUPPORTED_OPERAND",
            f"The passage {source} does not write {match.text} as a negative amount.",
        )
    unit = "USD" if match.is_currency else PERCENT_UNIT if match.is_percent else None
    return Operand(
        value=number.signed_value,
        source=source,
        label=f"quoted figure {text.strip()} from {source}",
        unit=unit,
        fiscal_year=passage.fiscal_year,
        quoted=True,
        scale=match.scale,
    )


def check_operands(
    operands: list[str],
    operand_sources: list[str],
    evidence: EvidenceRecord,
    line_item_labels: dict[str, str] | None = None,
) -> CheckedOperands:
    """Every operand must match its source in the evidence (BR-U2-17, BR-U2-18, BR-U2-60).

    A filed figure and a calculation must be given with their exact value. A figure quoted
    from a passage must be a whole number of that passage, with its scale.
    """
    if len(operands) != len(operand_sources):
        raise ToolError("BAD_OPERANDS", "Give exactly one source ID for each operand.")
    line_item_labels = line_item_labels or evidence.line_item_labels()
    resolved: list[Operand] = []
    for text, source in zip(operands, operand_sources, strict=True):
        number = read_operand(text)
        value = number.signed_value
        figure = evidence.figure(source)
        calculation = evidence.calculation(source)
        passage = evidence.passage(source)
        if figure is not None:
            if figure.value != value:
                raise ToolError(
                    "UNSUPPORTED_OPERAND",
                    f"The operand {text} is not the value of {source}, which is "
                    f"{figure.value:f}. Give the exact value.",
                )
            label = line_item_labels.get(figure.line_item, figure.line_item)
            resolved.append(
                Operand(
                    value=value,
                    source=source,
                    label=f"FY{figure.fiscal_year} {label} {value:f}",
                    unit=figure.unit,
                    fiscal_year=figure.fiscal_year,
                    measure=figure.line_item,
                    figure=figure,
                )
            )
        elif calculation is not None:
            if calculation.result != value:
                raise ToolError(
                    "UNSUPPORTED_OPERAND",
                    f"The operand {text} is not the result of {source}, which is "
                    f"{calculation.result:f}. Give the exact result.",
                )
            resolved.append(
                Operand(
                    value=value,
                    source=source,
                    label=f"{source} {value:f}",
                    unit=calculation.unit,
                    fiscal_year=calculation.fiscal_year,
                    measure=_measure(source, evidence),
                    quoted=calculation.based_on_quoted,
                )
            )
        elif passage is not None:
            resolved.append(_quoted_operand(text, number, passage))
        else:
            raise ToolError(
                "UNSUPPORTED_OPERAND",
                f"{source} is not in the evidence. Use a figure ID or calculation ID with its "
                "exact value, or the evidence ID of a passage that contains the number.",
            )
    years = {operand.fiscal_year for operand in resolved}
    return CheckedOperands(
        values=[operand.value for operand in resolved],
        labels=[operand.label for operand in resolved],
        based_on_quoted=any(operand.quoted for operand in resolved),
        fiscal_year=years.pop() if len(years) == 1 else None,
        operands=resolved,
    )


def _check_basis(operands: list[Operand], evidence: EvidenceRecord) -> None:
    """Refuse to mix values that two selected reports state on different bases (BR-U2-59)."""
    leaves: dict[str, Figure] = {}
    for operand in operands:
        for figure in evidence.source_figures(operand.source):
            leaves[figure.figure_id] = figure
    for figure in leaves.values():
        for other in evidence.differences(figure.figure_id):
            mixed = any(
                leaf.figure_id != figure.figure_id
                and leaf.source_fiscal_year == other.source_fiscal_year
                for leaf in leaves.values()
            )
            if mixed:
                label = evidence.line_item_label(figure.line_item)
                raise ToolError(
                    "NOT_COMPARABLE",
                    f"FY{figure.fiscal_year} {label} is {figure.value:f} in the "
                    f"FY{figure.source_fiscal_year} report, but the "
                    f"FY{other.source_fiscal_year} report, which another operand comes from, "
                    f"files {other.value:f} for the same year. The two reports do not state it "
                    "on the same basis (for example a restatement or a stock split), so this "
                    "calculation would mislead. State the values with their reports and name "
                    "the difference instead.",
                )


def _one_table(operands: list[Operand]) -> bool:
    """True for quoted numbers of one passage, written in one scale, with no unit sign."""
    return (
        all(operand.quoted and operand.unit is None for operand in operands)
        and len({operand.source for operand in operands}) == 1
        and len({operand.scale for operand in operands}) == 1
    )


def _unit_text(operand: Operand) -> str:
    return f"{operand.label} ({operand.unit or 'unit not known'})"


def _check_change(operation: str, first: Operand, second: Operand) -> None:
    """A change compares one measure, with the earlier year first (BR-U2-59)."""
    earlier, later = first.fiscal_year, second.fiscal_year
    if first.measure is None or second.measure is None:
        return
    if first.measure != second.measure:
        same_year = earlier is not None and earlier == later
        if operation == "percent_change" or not same_year:
            raise ToolError(
                "NOT_COMPARABLE",
                f"{operation} compares one measure across two years, but the operands are "
                f"{first.label} and {second.label}. Use two values of the same line item, or "
                "use ratio or percent_of to relate two different line items.",
            )
        return
    if earlier is not None and later is not None and earlier > later:
        raise ToolError(
            "NOT_COMPARABLE",
            f"{operation} measures the change from the first operand to the second. Give the "
            f"earlier year first: {second.label}, then {first.label}.",
        )


def result_unit(operation: str, operands: list[Operand], evidence: EvidenceRecord) -> str | None:
    """Check that the operands may be combined; return the unit of the result (BR-U2-57).

    ``sum``, ``difference``, ``percent_change``, and ``percent_of`` need operands of one unit;
    ``ratio`` may divide different units. A unit that cannot be confirmed is accepted only for
    numbers quoted from one passage in one scale. ``INCOMPATIBLE_UNITS`` and ``NOT_COMPARABLE``
    say what is wrong.
    """
    _spec(operation, len(operands))
    _check_basis(operands, evidence)
    units = {operand.unit for operand in operands}
    if None in units and not _one_table(operands):
        listing = "; ".join(_unit_text(operand) for operand in operands)
        raise ToolError(
            "INCOMPATIBLE_UNITS",
            f"The unit of an operand cannot be confirmed: {listing}. A number quoted without a "
            "currency or percent sign can only be combined with numbers from the same passage "
            "that are written in the same scale. Use filed figures where they exist.",
        )
    if operation == "ratio":
        if len(units) == 1:
            return RATIO_UNIT
        return f"{operands[0].unit} per {operands[1].unit}"
    if len(units) != 1:
        listing = "; ".join(_unit_text(operand) for operand in operands)
        raise ToolError(
            "INCOMPATIBLE_UNITS",
            f"{operation} needs operands of one unit, but got: {listing}. Use ratio to divide "
            "values of different units.",
        )
    if operation in CHANGE_OPERATIONS:
        _check_change(operation, operands[0], operands[1])
    if operation in PERCENT_OPERATIONS:
        return PERCENT_UNIT
    return operands[0].unit


@tool
def calculate(
    operation: str,
    operands: list[str],
    operand_sources: list[str],
    runtime: ToolRuntime[AgentContext],
) -> str:
    """Calculate a change, growth rate, ratio, share, or total from numbers in the evidence.

    Operations: difference (b - a), percent_change ((b - a) / a x 100), ratio (a / b),
    percent_of (a / b x 100), sum (2 to 10 operands). Each operand needs the ID it came from.
    The operands of difference, percent_change, percent_of, and sum must have the same unit.
    difference and percent_change compare one line item, with the earlier year first.

    Args:
        operation: One of difference, percent_change, ratio, percent_of, sum.
        operands: The numbers, exactly as returned by the tools, oldest year first for changes.
            A number quoted from a passage is written with its scale, for example
            "104.2 billion".
        operand_sources: For each operand, the figure ID, calculation ID, or evidence ID of the
            passage it came from.
    """
    context = runtime.context
    _spec(operation, len(operands))
    labels = context.figures.line_item_labels()
    context.evidence.set_line_item_labels(labels)
    checked = check_operands(operands, operand_sources, context.evidence, labels)
    unit = result_unit(operation, checked.operands, context.evidence)
    calculation = compute(
        operation,
        checked.values,
        operand_sources,
        calculation_id=context.evidence.next_calculation_id(),
        labels=checked.labels,
        based_on_quoted=checked.based_on_quoted,
        fiscal_year=checked.fiscal_year,
        unit=unit,
    )
    context.evidence.add_calculation(calculation)
    return format_calculation(calculation)
