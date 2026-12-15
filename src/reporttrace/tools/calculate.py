"""``calculate``: a fixed list of operations on numbers from the evidence (BR-U2-15 to 19).

The operands are parsed with ``decimal.Decimal``; no text is ever evaluated as code (NFR-3.6).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext

from langchain.tools import ToolRuntime, tool

from reporttrace.agent.context import AgentContext, EvidenceRecord
from reporttrace.domain import Calculation
from reporttrace.tools.errors import ToolError
from reporttrace.tools.formatting import format_calculation

PRECISION = 28
MAX_SUM_OPERANDS = 10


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


def parse_operand(text: str) -> Decimal:
    """Parse one operand written by the model; only finite decimal numbers pass."""
    cleaned = text.replace(",", "").replace("$", "").replace(" ", "")
    if not re.fullmatch(r"[-+]?\d+(\.\d+)?", cleaned):
        raise ToolError("BAD_OPERANDS", f"'{text}' is not a number.")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as error:  # pragma: no cover - the pattern above prevents this
        raise ToolError("BAD_OPERANDS", f"'{text}' is not a number.") from error
    return value


def compute(
    operation: str,
    operands: list[Decimal],
    operand_sources: list[str],
    *,
    calculation_id: str = "CALC-000",
    labels: list[str] | None = None,
    based_on_quoted: bool = False,
    fiscal_year: int | None = None,
) -> Calculation:
    """Apply one operation from the fixed list with 28 significant digits."""
    spec = OPERATIONS.get(operation)
    if spec is None:
        names = ", ".join(OPERATIONS)
        raise ToolError("UNKNOWN_OPERATION", f"'{operation}' is not allowed. Use one of: {names}.")
    if not spec.min_operands <= len(operands) <= spec.max_operands:
        wanted = (
            str(spec.min_operands)
            if spec.min_operands == spec.max_operands
            else f"{spec.min_operands} to {spec.max_operands}"
        )
        raise ToolError(
            "BAD_OPERANDS", f"{operation} needs {wanted} operands, not {len(operands)}."
        )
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
    )


def _digits(text: str) -> str:
    return text.replace(",", "")


@dataclass(frozen=True)
class CheckedOperands:
    """Operands that match their sources, with what the calculation inherits from them."""

    values: list[Decimal]
    labels: list[str]
    based_on_quoted: bool
    fiscal_year: int | None


def check_operands(
    operands: list[str],
    operand_sources: list[str],
    evidence: EvidenceRecord,
    line_item_labels: dict[str, str] | None = None,
) -> CheckedOperands:
    """Every operand must match its source in the evidence (BR-U2-17, BR-U2-18)."""
    if len(operands) != len(operand_sources):
        raise ToolError("BAD_OPERANDS", "Give exactly one source ID for each operand.")
    line_item_labels = line_item_labels or {}
    values: list[Decimal] = []
    labels: list[str] = []
    quoted = False
    years: set[int | None] = set()
    for text, source in zip(operands, operand_sources, strict=True):
        value = parse_operand(text)
        figure = evidence.figure(source)
        calculation = evidence.calculation(source)
        passage = evidence.passage(source)
        if figure is not None and figure.value == value:
            label = line_item_labels.get(figure.line_item, figure.line_item)
            labels.append(f"FY{figure.fiscal_year} {label} {value:f}")
            years.add(figure.fiscal_year)
        elif calculation is not None and calculation.result == value:
            labels.append(f"{source} {value:f}")
            quoted = quoted or calculation.based_on_quoted
            years.add(calculation.fiscal_year)
        elif passage is not None and _digits(text.strip().lstrip("$")) in _digits(passage.text):
            labels.append(f"quoted figure {text.strip()} from {source}")
            quoted = True
            years.add(passage.fiscal_year)
        else:
            raise ToolError(
                "UNSUPPORTED_OPERAND",
                f"The operand {text} does not match {source}. Use a figure ID or calculation ID "
                "with its exact value, or the evidence ID of a passage that contains the number.",
            )
        values.append(value)
    fiscal_year = years.pop() if len(years) == 1 else None
    return CheckedOperands(values, labels, quoted, fiscal_year)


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

    Args:
        operation: One of difference, percent_change, ratio, percent_of, sum.
        operands: The numbers, exactly as returned by the tools, oldest year first for changes.
        operand_sources: For each operand, the figure ID, calculation ID, or evidence ID of the
            passage it came from.
    """
    context = runtime.context
    if operation not in OPERATIONS:
        compute(operation, [], [])  # raises UNKNOWN_OPERATION
    checked = check_operands(
        operands, operand_sources, context.evidence, context.figures.line_item_labels()
    )
    calculation = compute(
        operation,
        checked.values,
        operand_sources,
        calculation_id=context.evidence.next_calculation_id(),
        labels=checked.labels,
        based_on_quoted=checked.based_on_quoted,
        fiscal_year=checked.fiscal_year,
    )
    context.evidence.add_calculation(calculation)
    return format_calculation(calculation)
