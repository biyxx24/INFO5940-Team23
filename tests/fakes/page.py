"""Test support for the page of U4: events, answers, and sources as the API sends them.

The builders make the schema objects of ``reporttrace.api.schemas`` directly, so a test of
the page can show any answer without a model and without a question.
"""

from __future__ import annotations

from typing import Any

from reporttrace.api.schemas import (
    AnswerEventSchema,
    AnswerSentenceSchema,
    AnswerSources,
    CalculationSource,
    CheckedAnswerSchema,
    ComparisonRowSchema,
    ErrorEventSchema,
    FigureMark,
    FigureRowSchema,
    GapItemSchema,
    OperandSource,
    QuoteItemSchema,
    QuoteMark,
    SelectionSchema,
    SourceItem,
    Span,
    StepEventSchema,
    StepSchema,
)

CONVERSATION = "conversation-one"


def step(index: int, description: str = "", kind: str = "search", year: int | None = None) -> Any:
    return StepSchema(
        index=index,
        kind=kind,
        description=description or f"Step number {index}",
        fiscal_year=year,
        elapsed_ms=5,
    )


def step_event(index: int, conversation_id: str = CONVERSATION, **options: Any) -> Any:
    return StepEventSchema(conversation_id=conversation_id, step=step(index, **options))


def sentence(text: str, *citations: str, topic: str = "general") -> AnswerSentenceSchema:
    return AnswerSentenceSchema(text=text, citations=list(citations), topic=topic)


def figure_row(
    label: str,
    year: int,
    value: str,
    source_id: str,
    *,
    unit: str = "USD",
    formula: str | None = None,
    quoted: bool = False,
    based_on_quoted: bool = False,
    source_report: int | None = None,
) -> FigureRowSchema:
    return FigureRowSchema(
        label=label,
        fiscal_year=year,
        display_value=value,
        unit=unit,
        source_id=source_id,
        formula=formula,
        quoted=quoted,
        based_on_quoted=based_on_quoted,
        source_report=source_report,
    )


def quote(text: str, evidence_id: str, year: int, topic: str = "general") -> QuoteItemSchema:
    return QuoteItemSchema(text=text, evidence_id=evidence_id, fiscal_year=year, topic=topic)


def comparison_row(
    aspect: str, status: str, cells: dict[int, list[AnswerSentenceSchema]]
) -> ComparisonRowSchema:
    return ComparisonRowSchema(aspect=aspect, status=status, cells=cells)


def answer(
    sentences: list[AnswerSentenceSchema] | None = None,
    figures: list[FigureRowSchema] | None = None,
    quotes: list[QuoteItemSchema] | None = None,
    comparison: list[ComparisonRowSchema] | None = None,
    gaps: list[str] | None = None,
    notes: list[str] | None = None,
    scope: str = "reports",
    suggestions: list[str] | None = None,
) -> CheckedAnswerSchema:
    return CheckedAnswerSchema(
        sentences=sentences or [],
        figures=figures or [],
        quotes=quotes or [],
        comparison=comparison or [],
        gaps=[GapItemSchema(text=text) for text in gaps or []],
        notes=notes or [],
        scope=scope,
        suggestions=suggestions or [],
    )


def passage_item(
    evidence_id: str, section: str = "Item 7", title: str | None = "Discussion", **changes: Any
) -> SourceItem:
    ticker, year = evidence_id.split("-")[0], int(evidence_id.split("-")[1][2:])
    values: dict[str, Any] = {
        "id": evidence_id,
        "kind": "passage",
        "found": True,
        "ticker": ticker,
        "fiscal_year": year,
        "report_year": year,
        "section": section,
        "section_title": title,
        "label": None,
        "unit": None,
    }
    return SourceItem(**{**values, **changes})


def figure_item(figure_id: str, label: str = "Revenues", **changes: Any) -> SourceItem:
    parts = figure_id.split("-")
    values: dict[str, Any] = {
        "id": figure_id,
        "kind": "figure",
        "found": True,
        "ticker": parts[0],
        "fiscal_year": int(parts[3][2:]),
        "report_year": int(parts[4][1:]),
        "section": None,
        "section_title": None,
        "label": label,
        "unit": "USD",
    }
    return SourceItem(**{**values, **changes})


def calculation_item(calculation_id: str, label: str = "percent_of", **changes: Any) -> SourceItem:
    values: dict[str, Any] = {
        "id": calculation_id,
        "kind": "calculation",
        "found": True,
        "ticker": None,
        "fiscal_year": None,
        "report_year": None,
        "section": None,
        "section_title": None,
        "label": label,
        "unit": "%",
    }
    return SourceItem(**{**values, **changes})


def calculation(
    calculation_id: str,
    operands: list[tuple[str, str, str]],
    *,
    operation: str = "percent_of",
    formula: str = "a / b x 100",
    result: str = "24.3770",
    unit: str | None = "%",
    based_on_quoted: bool = False,
) -> CalculationSource:
    """``operands`` are ``(value, value_text, source_id)``."""
    return CalculationSource(
        calculation_id=calculation_id,
        operation=operation,
        formula=formula,
        result=result,
        unit=unit,
        fiscal_year=None,
        based_on_quoted=based_on_quoted,
        operands=[
            OperandSource(value=value, value_text=text, source_id=source_id)
            for value, text, source_id in operands
        ],
    )


def span(start: int, end: int) -> Span:
    return Span(start=start, end=end)


def quote_mark(start: int | None = None, end: int | None = None) -> QuoteMark:
    if start is None or end is None:
        return QuoteMark(found=False, span=None)
    return QuoteMark(found=True, span=span(start, end))


def figure_mark(
    level: str = "none",
    row: tuple[int, int] | None = None,
    cell: tuple[int, int] | None = None,
    column_year: int | None = None,
) -> FigureMark:
    return FigureMark.model_validate(
        {
            "level": level,
            "row": span(*row) if row else None,
            "cell": span(*cell) if cell else None,
            "column_year": column_year,
        }
    )


def sources(
    items: list[SourceItem] | None = None,
    quote_marks: list[QuoteMark] | None = None,
    figure_marks: list[FigureMark] | None = None,
    calculations: list[CalculationSource] | None = None,
    complete: bool = True,
) -> AnswerSources:
    return AnswerSources(
        complete=complete,
        items={item.id: item for item in items or []},
        quote_marks=quote_marks or [],
        figure_marks=figure_marks or [],
        calculations={item.calculation_id: item for item in calculations or []},
    )


def answer_event(
    checked: CheckedAnswerSchema | None = None,
    found: AnswerSources | None = None,
    *,
    ticker: str = "QQQ",
    years: tuple[int, ...] = (2030,),
    conversation_id: str = CONVERSATION,
    steps: int = 2,
    limit_reached: bool = False,
) -> AnswerEventSchema:
    return AnswerEventSchema(
        conversation_id=conversation_id,
        selection=SelectionSchema(ticker=ticker, fiscal_years=list(years)),
        answer=checked or answer(),
        steps=[step(number) for number in range(1, steps + 1)],
        limit_reached=limit_reached,
        sources=found or sources(),
    )


def error_event(
    code: str = "MODEL_ERROR",
    message: str = "The AI service did not respond. Try again.",
    *,
    conversation_id: str | None = CONVERSATION,
    steps: int = 1,
) -> ErrorEventSchema:
    return ErrorEventSchema(
        conversation_id=conversation_id,
        code=code,
        message=message,
        steps=[step(number) for number in range(1, steps + 1)],
    )


def lines(*events: Any) -> list[str]:
    """The lines of a stream answer for these events."""
    return [event.model_dump_json() + "\n" for event in events]
