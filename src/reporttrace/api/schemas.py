"""Every request, response, and stream schema of the API (U4).

The page imports this module too, so that both sides read one definition. It imports of
the package only ``reporttrace.domain``: no setting, no store, and no model is loaded with
it (BR-U4-6, BR-U4-99). A ``Decimal`` is sent as text and is never turned into a float.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic_core import PydanticCustomError

from reporttrace.domain import (
    EVIDENCE_ID_PATTERN,
    FIGURE_ID_PATTERN,
    MAX_FISCAL_YEAR,
    MAX_SELECTED_YEARS,
    MIN_FISCAL_YEAR,
    TICKER_PATTERN,
    AnswerEvent,
    AnswerSentence,
    CheckedAnswer,
    ErrorEvent,
    Step,
    StepEvent,
)

CONVERSATION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
QUESTION_MAX_LENGTH = 1000
SPAN_PATTERN = r"^\d{1,7}-\d{1,7}$"
ZOOM_LEVELS = (90, 100, 110, 125, 150)
SEARCH_MIN_LENGTH = 2
SEARCH_MAX_LENGTH = 100
SEARCH_MAX_HITS = 50
FORM_NAME: Final = "10-K"

# The error type of the checks below. Its message is a fixed reason, which the error
# handler shows as it is; every other message of a validation error is replaced.
REASON_TYPE = "reporttrace_reason"
QUESTION_REASON = "must have 1 to 1,000 characters"
YEARS_COUNT_REASON = "must name 1 to 3 fiscal years"
YEARS_REPEATED_REASON = "must not name a fiscal year twice"

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

Ticker = Annotated[str, StringConstraints(pattern=TICKER_PATTERN)]
EvidenceId = Annotated[str, StringConstraints(pattern=EVIDENCE_ID_PATTERN)]
FigureId = Annotated[str, StringConstraints(pattern=FIGURE_ID_PATTERN)]
ConversationId = Annotated[str, StringConstraints(pattern=CONVERSATION_ID_PATTERN)]
FiscalYearNumber = Annotated[int, Field(ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)]


def english_date(value: date) -> str:
    """A date in English, as "Jan 31, 2025", whatever the language of the laptop is."""
    return f"{MONTHS[value.month - 1]} {value.day}, {value.year}"


def plain_number(value: Decimal) -> str:
    """A ``Decimal`` in plain notation: no exponent, no rounding."""
    return format(value, "f")


def grouped_number(value: Decimal) -> str:
    """The same digits grouped with commas: no exponent, no rounding."""
    return format(value, ",f")


def year_label(label: str, period_end: date) -> str:
    """The label of a fiscal year with its end date in English, written once: a label that
    already holds the date is kept as it is (BR-U4-64)."""
    ended = english_date(period_end)
    return label if ended in label else f"{label} (ended {ended})"


# --- Shared types -------------------------------------------------------------------------


class Span(BaseModel):
    """Characters of the stored text of one passage: 0 <= start < end <= len(text)."""

    start: int
    end: int


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


# --- Health and library -------------------------------------------------------------------


class ProblemSchema(BaseModel):
    code: Literal["LIBRARY_MISSING", "LIBRARY_EMPTY", "INDEX_MISSING", "EMBEDDING_MODEL_MISMATCH"]
    message: str
    recovery: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    library_loaded: bool
    index_ready: bool
    embedding_model_matches: bool
    questions_enabled: bool
    companies: int
    reports: int
    library_built_at: str | None
    library_embedding_model: str | None
    configured_embedding_model: str
    problems: list[ProblemSchema]


class FiscalYearSchema(BaseModel):
    fiscal_year: int
    label: str
    period_end: date


class CompanySchema(BaseModel):
    ticker: str
    name: str
    fiscal_years: list[FiscalYearSchema]


class CompaniesResponse(BaseModel):
    companies: list[CompanySchema]


# --- Questions ----------------------------------------------------------------------------


class AskRequest(BaseModel):
    """The body of ``POST /api/questions`` (BR-U4-15)."""

    model_config = ConfigDict(extra="forbid")

    question: str
    ticker: Ticker
    fiscal_years: list[FiscalYearNumber]
    conversation_id: ConversationId | None = None

    @field_validator("question")
    @classmethod
    def _strip_question(cls, value: str) -> str:
        text = value.strip()
        if not 1 <= len(text) <= QUESTION_MAX_LENGTH:
            raise PydanticCustomError(REASON_TYPE, QUESTION_REASON)
        return text

    @field_validator("fiscal_years")
    @classmethod
    def _order_years(cls, value: list[int]) -> list[int]:
        if not 1 <= len(value) <= MAX_SELECTED_YEARS:
            raise PydanticCustomError(REASON_TYPE, YEARS_COUNT_REASON)
        if len(set(value)) != len(value):
            raise PydanticCustomError(REASON_TYPE, YEARS_REPEATED_REASON)
        return sorted(value)


# --- Evidence and figures -----------------------------------------------------------------


class EvidenceResponse(BaseModel):
    evidence_id: str
    ticker: str
    company_name: str
    fiscal_year: int
    fiscal_year_label: str | None
    period_end: date | None
    section: str
    section_title: str | None
    position: int
    text: str
    filing_url: str


class PassageBrief(BaseModel):
    evidence_id: str
    section: str
    position: int
    text: str


class EvidenceContextResponse(BaseModel):
    evidence_id: str
    before: PassageBrief | None
    after: PassageBrief | None


class FigureResponse(BaseModel):
    figure_id: str
    ticker: str
    company_name: str
    line_item: str
    line_item_label: str
    filed_label: str
    fiscal_year: int
    fiscal_year_label: str | None
    period_start: date | None
    period_end: date
    value: str
    value_text: str
    unit: str
    source_fiscal_year: int
    source_report_label: str | None
    filing_url: str


# --- Reports and documents ----------------------------------------------------------------


class SectionSchema(BaseModel):
    index: int
    section: str
    title: str
    first_evidence_id: str
    passage_count: int


class ReportResponse(BaseModel):
    ticker: str
    company_name: str
    fiscal_year: int
    fiscal_year_label: str
    period_end: date
    filed_on: date
    accession_number: str
    filing_url: str
    form: Literal["10-K"]
    passage_count: int
    sections: list[SectionSchema]


class SearchHit(BaseModel):
    evidence_id: str
    section: str
    section_title: str | None
    span: Span
    snippet: str
    snippet_span: Span


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit]
    truncated: bool


class FigureLocationResponse(BaseModel):
    figure_id: str
    located: bool
    ticker: str | None
    fiscal_year: int | None
    evidence_id: str | None
    row: Span | None
    cell: Span | None
    places: int


# --- The sources of an answer (the one addition of U4 to the answer line) -----------------


class SourceItem(BaseModel):
    id: str
    kind: Literal["passage", "figure", "calculation"]
    found: bool
    ticker: str | None = None
    fiscal_year: int | None = None
    report_year: int | None = None
    section: str | None = None
    section_title: str | None = None
    label: str | None = None
    unit: str | None = None


class QuoteMark(BaseModel):
    found: bool
    span: Span | None = None


class FigureMark(BaseModel):
    level: Literal["cell", "row", "value", "passage", "none"]
    row: Span | None = None
    cell: Span | None = None
    column_year: int | None = None


class OperandSource(BaseModel):
    value: str
    value_text: str
    source_id: str


class CalculationSource(BaseModel):
    calculation_id: str
    operation: str
    formula: str
    result: str
    unit: str | None
    fiscal_year: int | None
    based_on_quoted: bool
    operands: list[OperandSource]


class AnswerSources(BaseModel):
    complete: bool
    items: dict[str, SourceItem]
    quote_marks: list[QuoteMark]
    figure_marks: list[FigureMark]
    calculations: dict[str, CalculationSource]


# --- The stream ---------------------------------------------------------------------------


class SelectionSchema(BaseModel):
    ticker: str
    fiscal_years: list[int]


class StepSchema(BaseModel):
    index: int
    kind: str
    description: str
    fiscal_year: int | None
    elapsed_ms: int


class AnswerSentenceSchema(BaseModel):
    text: str
    citations: list[str]
    topic: str


class FigureRowSchema(BaseModel):
    label: str
    fiscal_year: int
    display_value: str
    unit: str
    source_id: str
    formula: str | None
    quoted: bool
    based_on_quoted: bool
    source_report: int | None


class QuoteItemSchema(BaseModel):
    text: str
    evidence_id: str
    fiscal_year: int
    topic: str


class ComparisonRowSchema(BaseModel):
    aspect: str
    status: str
    cells: dict[int, list[AnswerSentenceSchema]]


class GapItemSchema(BaseModel):
    text: str


class CheckedAnswerSchema(BaseModel):
    sentences: list[AnswerSentenceSchema]
    figures: list[FigureRowSchema]
    quotes: list[QuoteItemSchema]
    comparison: list[ComparisonRowSchema]
    gaps: list[GapItemSchema]
    notes: list[str]
    scope: str
    suggestions: list[str]


class StepEventSchema(BaseModel):
    type: Literal["step"] = "step"
    conversation_id: str
    step: StepSchema


class AnswerEventSchema(BaseModel):
    type: Literal["answer"] = "answer"
    conversation_id: str
    selection: SelectionSchema
    answer: CheckedAnswerSchema
    steps: list[StepSchema]
    limit_reached: bool
    sources: AnswerSources


class ErrorEventSchema(BaseModel):
    type: Literal["error"] = "error"
    conversation_id: str | None
    code: str
    message: str
    steps: list[StepSchema]


QuestionEventSchema = Annotated[
    StepEventSchema | AnswerEventSchema | ErrorEventSchema, Field(discriminator="type")
]


# --- From the entities of U0 to the schemas (BR-U4-23) ------------------------------------
# Each function copies every field with its name and changes no value.


def step_schema(step: Step) -> StepSchema:
    return StepSchema(
        index=step.index,
        kind=step.kind.value,
        description=step.description,
        fiscal_year=step.fiscal_year,
        elapsed_ms=step.elapsed_ms,
    )


def _sentence_schema(sentence: AnswerSentence) -> AnswerSentenceSchema:
    return AnswerSentenceSchema(
        text=sentence.text, citations=list(sentence.citations), topic=sentence.topic
    )


def checked_answer_schema(answer: CheckedAnswer) -> CheckedAnswerSchema:
    return CheckedAnswerSchema(
        sentences=[_sentence_schema(sentence) for sentence in answer.sentences],
        figures=[
            FigureRowSchema(
                label=row.label,
                fiscal_year=row.fiscal_year,
                display_value=row.display_value,
                unit=row.unit,
                source_id=row.source_id,
                formula=row.formula,
                quoted=row.quoted,
                based_on_quoted=row.based_on_quoted,
                source_report=row.source_report,
            )
            for row in answer.figures
        ],
        quotes=[
            QuoteItemSchema(
                text=quote.text,
                evidence_id=quote.evidence_id,
                fiscal_year=quote.fiscal_year,
                topic=quote.topic,
            )
            for quote in answer.quotes
        ],
        comparison=[
            ComparisonRowSchema(
                aspect=row.aspect,
                status=row.status,
                cells={
                    year: [_sentence_schema(sentence) for sentence in sentences]
                    for year, sentences in row.cells.items()
                },
            )
            for row in answer.comparison
        ],
        gaps=[GapItemSchema(text=gap.text) for gap in answer.gaps],
        notes=list(answer.notes),
        scope=answer.scope,
        suggestions=list(answer.suggestions),
    )


def step_event_schema(event: StepEvent) -> StepEventSchema:
    return StepEventSchema(conversation_id=event.conversation_id, step=step_schema(event.step))


def answer_event_schema(event: AnswerEvent, sources: AnswerSources) -> AnswerEventSchema:
    return AnswerEventSchema(
        conversation_id=event.conversation_id,
        selection=SelectionSchema(
            ticker=event.selection.ticker, fiscal_years=list(event.selection.fiscal_years)
        ),
        answer=checked_answer_schema(event.answer),
        steps=[step_schema(step) for step in event.steps],
        limit_reached=event.limit_reached,
        sources=sources,
    )


def error_event_schema(event: ErrorEvent) -> ErrorEventSchema:
    return ErrorEventSchema(
        conversation_id=event.conversation_id,
        code=event.code,
        message=event.message,
        steps=[step_schema(step) for step in event.steps],
    )
