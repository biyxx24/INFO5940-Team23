"""Domain types shared by every layer (C1).

All types are frozen dataclasses. Only ``Selection`` validates itself; the producers of the
other types (the ingestion script, the tools, the answer check) make them valid.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum

TICKER_PATTERN = r"^[A-Z]{1,5}$"
EVIDENCE_ID_PATTERN = r"^[A-Z]{1,5}-FY\d{4}-[A-Z0-9]{4,8}-\d{4}$"
FIGURE_ID_PATTERN = r"^[A-Z]{1,5}-FIG-[A-Z0-9]{2,12}-FY\d{4}-R\d{4}$"
CALCULATION_ID_PATTERN = r"^CALC-\d{3}$"

MIN_FISCAL_YEAR = 1990
MAX_FISCAL_YEAR = 2100
MAX_SELECTED_YEARS = 3

_TICKER_RE = re.compile(TICKER_PATTERN)


# --- Library entities (U1) ---------------------------------------------------------------


@dataclass(frozen=True)
class Company:
    """A company in the library."""

    ticker: str
    name: str
    cik: str


@dataclass(frozen=True)
class FiscalYear:
    """An available fiscal year, for example "FY2025 (ended Jan 31, 2025)" (FR-1.7)."""

    ticker: str
    fiscal_year: int
    label: str
    period_end: date


@dataclass(frozen=True)
class Filing:
    """One 10-K filing."""

    accession_number: str
    ticker: str
    fiscal_year: int
    period_end: date
    filed_on: date
    filing_url: str


@dataclass(frozen=True)
class Passage:
    """One stored passage; ``position`` orders the passages within a section."""

    evidence_id: str
    ticker: str
    fiscal_year: int
    section: str
    position: int
    text: str
    filing_url: str


@dataclass(frozen=True)
class Figure:
    """One filed value; ``source_fiscal_year`` names the report that filed it (FR-6.2).

    ``concept`` is the us-gaap concept the value was filed under, for example ``Revenues``;
    it is ``None`` when the library did not record it.
    """

    figure_id: str
    ticker: str
    line_item: str
    filed_label: str
    fiscal_year: int
    period_start: date | None
    period_end: date
    value: Decimal
    unit: str
    source_fiscal_year: int
    filing_url: str
    concept: str | None = None


# --- Question entities (U2 on) -----------------------------------------------------------


@dataclass(frozen=True)
class Selection:
    """The user's selection: one company and one to three fiscal years.

    The years are stored as a tuple in ascending order, so a checked selection cannot be
    changed and two selections with the same years are equal whatever order the years were
    given in. A list of years is accepted and converted.
    """

    ticker: str
    fiscal_years: tuple[int, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ticker, str) or not _TICKER_RE.match(self.ticker):
            raise ValueError(f"Ticker {self.ticker!r} must be 1 to 5 capital letters.")
        years = list(self.fiscal_years)
        if not 1 <= len(years) <= MAX_SELECTED_YEARS:
            raise ValueError(f"Select 1 to {MAX_SELECTED_YEARS} fiscal years, not {len(years)}.")
        if len(set(years)) != len(years):
            raise ValueError("A fiscal year may be selected only once.")
        for year in years:
            if isinstance(year, bool) or not isinstance(year, int):
                raise ValueError(f"Fiscal year {year!r} must be a whole number.")
            if not MIN_FISCAL_YEAR <= year <= MAX_FISCAL_YEAR:
                raise ValueError(
                    f"Fiscal year {year} must be between {MIN_FISCAL_YEAR} and {MAX_FISCAL_YEAR}."
                )
        object.__setattr__(self, "fiscal_years", tuple(sorted(years)))

    @property
    def is_comparison(self) -> bool:
        """True when two or three years are selected (FR-2.3)."""
        return len(self.fiscal_years) > 1


@dataclass(frozen=True)
class QuestionRequest:
    """One question to answer."""

    question: str
    selection: Selection
    conversation_id: str | None = None


@dataclass(frozen=True)
class Calculation:
    """One result of the ``calculate`` tool.

    ``unit`` is the unit of the result (``USD``, ``USD/shares``, ``percent``, ``ratio``, ...), so
    that a later calculation can check it; ``None`` when the unit of the inputs is not known.
    """

    calculation_id: str
    operation: str
    operands: list[Decimal]
    operand_sources: list[str]
    result: Decimal
    formula: str
    based_on_quoted: bool = False
    fiscal_year: int | None = None
    unit: str | None = None


class StepKind(Enum):
    """The kind of a step shown to the user."""

    SEARCH = "search"
    READ_SECTION = "read_section"
    FIGURE_LOOKUP = "figure_lookup"
    CALCULATION = "calculation"
    TOOL_ERROR = "tool_error"
    LIMIT_REACHED = "limit_reached"
    SECOND_ATTEMPT = "second_attempt"
    ANSWER_CHECK = "answer_check"


@dataclass(frozen=True)
class Step:
    """One step shown to the user (FR-4.1); ``index`` starts at 1 for each question."""

    index: int
    kind: StepKind
    description: str
    fiscal_year: int | None
    elapsed_ms: int


# --- Answer, check, event, and log entities (U2 on) --------------------------------------


@dataclass(frozen=True)
class AnswerSentence:
    """One sentence of the Answer part."""

    text: str
    citations: list[str]
    topic: str


@dataclass(frozen=True)
class FigureRow:
    """One row of the Figures part (FR-6.5, FR-6.6).

    ``source_report`` is the fiscal year of the report that filed the value (FR-6.2); it is
    ``None`` for a calculated value and for rows built before the field existed.
    """

    label: str
    fiscal_year: int
    display_value: str
    unit: str
    source_id: str
    formula: str | None
    quoted: bool
    based_on_quoted: bool
    source_report: int | None = None


@dataclass(frozen=True)
class QuoteItem:
    """One quote with its citation."""

    text: str
    evidence_id: str
    fiscal_year: int
    topic: str


@dataclass(frozen=True)
class ComparisonRow:
    """One row of a side-by-side comparison (FR-5.2)."""

    aspect: str
    status: str
    cells: dict[int, list[AnswerSentence]]


@dataclass(frozen=True)
class GapItem:
    """One line under "Not found in the reports"."""

    text: str


@dataclass(frozen=True)
class CheckedAnswer:
    """The answer that is shown; it holds no removed text."""

    sentences: list[AnswerSentence]
    figures: list[FigureRow]
    quotes: list[QuoteItem]
    comparison: list[ComparisonRow]
    gaps: list[GapItem]
    notes: list[str]
    scope: str
    suggestions: list[str]


@dataclass(frozen=True)
class CheckFailure:
    """One item that failed the answer check."""

    part: str
    item_index: int
    reason: str
    text: str
    topic: str


@dataclass(frozen=True)
class CheckResult:
    """The result of the answer check."""

    failures: list[CheckFailure]

    @property
    def passed(self) -> bool:
        """True when no item failed."""
        return not self.failures


@dataclass(frozen=True)
class RemovedItem:
    """One removed item, for the run log only (FR-8.7)."""

    part: str
    text: str
    reason: str
    attempt: int


@dataclass(frozen=True)
class StepEvent:
    """Sent as soon as a step happens."""

    conversation_id: str
    step: Step


@dataclass(frozen=True)
class AnswerEvent:
    """Sent once, at the end of a question."""

    conversation_id: str
    selection: Selection
    answer: CheckedAnswer
    steps: list[Step]
    limit_reached: bool


@dataclass(frozen=True)
class ErrorEvent:
    """Sent instead of an answer when the run fails (NFR-5.2)."""

    conversation_id: str | None
    code: str
    message: str
    steps: list[Step]


type QuestionEvent = StepEvent | AnswerEvent | ErrorEvent


@dataclass(frozen=True)
class TokenUsage:
    """Token usage of one or more model calls."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    def plus(self, other: TokenUsage) -> TokenUsage:
        """Return the sum of this usage and another."""
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
        )


@dataclass(frozen=True)
class ToolCallRecord:
    """One tool call in the run log (FR-10.1).

    The fields after ``error`` were added by change UC-4 (U3). ``status`` is ``ok``,
    ``error`` (an error result went back to the model), ``repeated`` (refused as a repeat),
    ``blocked`` (over the limit, not run and not counted), or ``failed`` (the call ended
    the question).
    """

    name: str
    arguments: dict[str, object]
    returned_ids: list[str]
    error: str | None
    call_id: str = ""
    attempt: int = 1
    status: str = "ok"
    error_code: str | None = None
    started_ms: int = 0
    duration_ms: int = 0


@dataclass(frozen=True)
class RunRecord:
    """One line of the run log (FR-10.1).

    The fields from ``log_version`` on were added by change UC-4 (U3). ``status`` is
    ``answered``, ``error``, or ``cancelled``. ``budget_used`` is ``executed_tool_calls``
    plus ``repeated_tool_calls`` and never more than the limit of the question.
    """

    started_at: str
    question: str
    selection: Selection
    conversation_id: str
    steps: list[Step] = field(default_factory=list)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    drafts: list[str] = field(default_factory=list)
    check_results: list[CheckResult] = field(default_factory=list)
    removed: list[RemovedItem] = field(default_factory=list)
    final_answer: CheckedAnswer | None = None
    step_ms: list[int] = field(default_factory=list)
    total_ms: int = 0
    token_usage_per_call: list[TokenUsage] = field(default_factory=list)
    token_usage_total: TokenUsage = field(default_factory=TokenUsage)
    limit_reached: bool = False
    second_attempt_used: bool = False
    error: str | None = None
    log_version: int = 1
    run_id: str = ""
    finished_at: str = ""
    model: str = ""
    status: str = ""
    error_code: str | None = None
    executed_tool_calls: int = 0
    repeated_tool_calls: int = 0
    blocked_tool_calls: int = 0
    budget_used: int = 0
    model_calls: int = 0
    second_attempt_reason: str | None = None
    output_errors: list[str] = field(default_factory=list)
    failures_per_attempt: list[int] = field(default_factory=list)
    removed_statement_count: int = 0
    anomalies: list[str] = field(default_factory=list)
    faults: list[str] = field(default_factory=list)
    question_length: int = 0
    conversation_reset: bool = False
