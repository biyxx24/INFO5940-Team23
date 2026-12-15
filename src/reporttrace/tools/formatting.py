"""Tool output text and the display rule for numbers (BR-U2-20 to BR-U2-22, BR-U2-33)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from reporttrace.domain import Calculation, Figure, Passage

_BILLION = Decimal(10) ** 9
_MILLION = Decimal(10) ** 6
PERCENT_OPERATIONS = frozenset({"percent_change", "percent_of"})
PERCENT_UNIT = "percent"
RATIO_UNIT = "ratio"


def round_half_up(value: Decimal, decimals: int) -> Decimal:
    """Round to a number of decimals, half up."""
    return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def _grouped(value: Decimal, decimals: int) -> str:
    return f"{round_half_up(value, decimals):,.{decimals}f}"


def display_value(value: Decimal, unit: str, operation: str | None = None) -> str:
    """Return a value rounded for reading, for example ``$391.0 billion`` (BR-U2-33).

    The unit decides the form; ``operation`` is used when a calculation carries no unit.
    """
    sign = "-" if value < 0 else ""
    size = abs(value)
    if unit in (PERCENT_UNIT, "%") or (not unit and operation in PERCENT_OPERATIONS):
        return f"{sign}{_grouped(size, 1)}%"
    if unit == RATIO_UNIT or (not unit and operation == "ratio"):
        return f"{sign}{_grouped(size, 2)}"
    if unit == "USD":
        if size >= _BILLION:
            return f"{sign}${_grouped(size / _BILLION, 1)} billion"
        if size >= _MILLION:
            return f"{sign}${_grouped(size / _MILLION, 1)} million"
        return f"{sign}${_grouped(size, 0)}"
    if unit == "USD/shares":
        return f"{sign}${_grouped(size, 2)}"
    if size == size.to_integral_value():
        return f"{sign}{_grouped(size, 0)}"
    return f"{sign}{_grouped(size, 2)}"


def format_passages(passages: list[Passage], titles: dict[str, str] | None = None) -> str:
    """One block per passage, starting with its evidence ID (BR-U2-20)."""
    titles = titles or {}
    blocks = []
    for passage in passages:
        title = titles.get(passage.section)
        heading = f"[{passage.evidence_id}] FY{passage.fiscal_year}, {passage.section}"
        if title:
            heading += f" ({title})"
        blocks.append(f"{heading}\n{passage.text}")
    return "\n\n".join(blocks)


def format_figures(
    figures: list[Figure],
    labels: dict[str, str] | None = None,
    differences: dict[str, list[Figure]] | None = None,
) -> str:
    """One line per figure, starting with its figure ID (BR-U2-21).

    The us-gaap concept is shown when the library recorded it. A figure for which another
    selected report filed a different value gets one more line that says so (BR-U2-58).
    """
    labels = labels or {}
    differences = differences or {}
    lines = []
    for figure in figures:
        label = labels.get(figure.line_item, figure.line_item)
        period = (
            f"period {figure.period_start.isoformat()} to {figure.period_end.isoformat()}"
            if figure.period_start
            else f"as of {figure.period_end.isoformat()}"
        )
        concept = f", us-gaap concept {figure.concept}" if figure.concept else ""
        lines.append(
            f"[{figure.figure_id}] {label}, FY{figure.fiscal_year} ({period}), "
            f'{figure.value:f} {figure.unit}, filed label "{figure.filed_label}"{concept}, '
            f"from the FY{figure.source_fiscal_year} report"
        )
        for other in differences.get(figure.figure_id, []):
            lines.append(
                f"  Different value: the FY{other.source_fiscal_year} report files "
                f"{other.value:f} {other.unit} for FY{figure.fiscal_year}. The two reports do not "
                "state this line item on the same basis (for example a restatement or a stock "
                "split). Say so in the answer, and do not calculate a change between values "
                "that come from different reports."
            )
    return "\n".join(lines)


def format_calculation(calculation: Calculation) -> str:
    """The result, the formula, the unit, and the quoted-figure label (BR-U2-22)."""
    lines = [
        f"[{calculation.calculation_id}] {calculation.operation} = {calculation.result:f}",
        f"Formula: {calculation.formula}",
    ]
    if calculation.unit:
        lines.append(f"Unit: {calculation.unit}")
    if calculation.based_on_quoted:
        lines.append("Based on a quoted figure.")
    return "\n".join(lines)
