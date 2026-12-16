"""Test support for the evaluation (U4).

Three things: builders for questions, answers, and results that a test constructs (with an
invented company, invented years, and invented IDs); the script that answers the fixture set
on the sample library; and a runtime builder that gives ``reporttrace-eval run`` the scripted
model, so that no test reaches a real model.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from reporttrace.agent.answer_schema import AgentQuote
from reporttrace.agent.live_check import CallBudget, attach_budget
from reporttrace.domain import (
    AnswerSentence,
    CheckedAnswer,
    ComparisonRow,
    ErrorEvent,
    FigureRow,
    GapItem,
    QuoteItem,
)
from reporttrace.evaluation.question_set import EvalQuestion, ExpectedFigure
from reporttrace.evaluation.runner import EvalResult, FigureSource
from reporttrace.runtime import Runtime, build_runtime
from reporttrace.settings import Settings
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.embeddings import make_fake_embeddings
from tests.fakes.question_service import (
    GOOD,
    NETINC25,
    OUTSIDE,
    REV24,
    REV25,
    SUPPORTED,
    calc,
    lookup,
    read,
    sentence,
)
from tests.fakes.recording_model import RecordingModel, answer_message, recording_model, tool_calls

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "evaluation" / "fixture_questions.json"

# --- Constructed data: an invented company and invented years -------------------------------

TICKER = "TEST"
YEAR, EARLIER_YEAR = 2032, 2031
FIGURE_ID = f"{TICKER}-FIG-REV-FY{YEAR}-R{YEAR}"
PASSAGE_ID = f"{TICKER}-FY{YEAR}-ITEM7-0000"
CALCULATION_ID = "CALC-001"


def expected(
    label: str, value: str, unit: str = "USD", given_as: str = "filed", year: int = YEAR
) -> ExpectedFigure:
    return ExpectedFigure(
        label=label,
        fiscal_year=year,
        value=value,  # type: ignore[arg-type]
        unit=unit,
        given_as=given_as,  # type: ignore[arg-type]
    )


def question(
    question_id: str = "Q-1",
    kind: str = "text",
    *,
    years: Sequence[int] = (YEAR,),
    follows: str | None = None,
    figures: Sequence[ExpectedFigure] = (),
    sections: Sequence[str] = (),
    tags: Sequence[str] = (),
    author: str = "Test Author A",
    checked_by: str | None = "Test Checker B",
    ticker: str = TICKER,
    text: str = "An invented question?",
) -> EvalQuestion:
    return EvalQuestion(
        question_id=question_id,
        kind=kind,  # type: ignore[arg-type]
        ticker=ticker,
        fiscal_years=list(years),
        question=text,
        follows=follows,
        expected_figures=list(figures),
        expected_sections=list(sections),
        reference_answer="An invented reference answer.",
        tags=list(tags),
        author=author,
        checked_by=checked_by,
        checked_on=date(2026, 1, 1) if checked_by else None,
    )


def full_set(per_kind: dict[str, int] | None = None) -> list[EvalQuestion]:
    """Verified questions with the numbers of FR-11.1 for each kind, or the numbers given."""
    counts = per_kind or {"text": 10, "figure": 8, "comparison": 6, "unanswerable": 6}
    questions = []
    for kind, count in counts.items():
        for number in range(1, count + 1):
            figures = [expected("Revenue", "100")] if kind == "figure" else []
            years = (EARLIER_YEAR, YEAR) if kind == "comparison" else (YEAR,)
            questions.append(
                question(f"{kind[:1].upper()}-{number:02d}", kind, years=years, figures=figures)
            )
    return questions


def said(text: str = "An invented statement.", *citations: str) -> AnswerSentence:
    return AnswerSentence(text=text, citations=list(citations or (PASSAGE_ID,)), topic="a topic")


def figure_row(
    label: str,
    shown: str,
    source_id: str = FIGURE_ID,
    *,
    year: int = YEAR,
    unit: str = "USD",
    formula: str | None = None,
    quoted: bool = False,
) -> FigureRow:
    return FigureRow(
        label=label,
        fiscal_year=year,
        display_value=shown,
        unit=unit,
        source_id=source_id,
        formula=formula,
        quoted=quoted,
        based_on_quoted=False,
        source_report=year,
    )


def answer(
    *,
    sentences: Sequence[AnswerSentence] = (),
    figures: Sequence[FigureRow] = (),
    quotes: Sequence[QuoteItem] = (),
    comparison: Sequence[ComparisonRow] = (),
    gaps: Sequence[str] = (),
    notes: Sequence[str] = (),
    scope: str = "answered",
) -> CheckedAnswer:
    return CheckedAnswer(
        sentences=list(sentences),
        figures=list(figures),
        quotes=list(quotes),
        comparison=list(comparison),
        gaps=[GapItem(text) for text in gaps],
        notes=list(notes),
        scope=scope,
        suggestions=[],
    )


def filed_source(
    value: str, unit: str = "USD", names: Sequence[str] = ("revenue", "Revenue"), **kwargs: Any
) -> FigureSource:
    return FigureSource(
        kwargs.get("source_id", FIGURE_ID), "filed", Decimal(value), unit, tuple(names)
    )


def calculated_source(
    value: str, unit: str = "%", names: Sequence[str] = (), source_id: str = CALCULATION_ID
) -> FigureSource:
    return FigureSource(source_id, "calculated", Decimal(value), unit, tuple(names))


def answered(
    question_id: str = "Q-1",
    checked: CheckedAnswer | None = None,
    *,
    sections: Sequence[str] = (),
    quotes: tuple[int, int] = (0, 0),
    seconds: float | None = 1.0,
    sources: Sequence[FigureSource] = (),
    conversation_id: str | None = None,
) -> EvalResult:
    return EvalResult(
        question_id=question_id,
        status="answered",
        reason="",
        answer=checked if checked is not None else answer(sentences=[said()]),
        error=None,
        conversation_id=conversation_id or f"conversation-{question_id}",
        retrieved_sections=list(sections),
        quotes_checked=quotes[0],
        quotes_matching=quotes[1],
        seconds=seconds,
        steps=2,
        figure_sources=tuple(sources),
    )


def errored(
    question_id: str = "Q-1", code: str = "MODEL_ERROR", seconds: float = 3.0
) -> EvalResult:
    event = ErrorEvent(f"conversation-{question_id}", code, "An invented error message.", [])
    return EvalResult(
        question_id=question_id,
        status="error",
        reason="",
        answer=None,
        error=event,
        conversation_id=event.conversation_id,
        retrieved_sections=[],
        quotes_checked=0,
        quotes_matching=0,
        seconds=seconds,
        steps=0,
    )


def not_run(
    question_id: str = "Q-1", reason: str = "the library in use does not hold it"
) -> EvalResult:
    return EvalResult(
        question_id=question_id,
        status="not_run",
        reason=reason,
        answer=None,
        error=None,
        conversation_id=None,
        retrieved_sections=[],
        quotes_checked=0,
        quotes_matching=0,
        seconds=None,
        steps=0,
    )


class FakeClock:
    """A clock that moves by a fixed step at each reading."""

    def __init__(self, step: float = 1.5) -> None:
        self.step = step
        self.now = 0.0

    def __call__(self) -> float:
        self.now += self.step
        return self.now


# --- The fixture set on the sample library --------------------------------------------------

ITEM7_24 = "AAPL-FY2024-ITEM7-0000"
ITEM7_25 = "AAPL-FY2025-ITEM7-0000"
ITEM1A_25 = "AAPL-FY2025-ITEM1A-0000"
SALES_QUOTE = "driven by higher net sales of Services and iPhone"
COMPETITION = (
    "The report says that the markets for its products and services are highly competitive."
)


def _fx01() -> list[Any]:
    quoted = sentence("Total net sales increased 6% in FY2025.", ITEM7_25, topic="net sales")
    quote = AgentQuote(text=SALES_QUOTE, evidence_id=ITEM7_25, topic="the growth of sales")
    return [
        tool_calls(read("Item 7", 2025)),
        answer_message(make_answer(answer=[quoted], quotes=[quote])),
    ]


def _fx02() -> list[Any]:
    said_so = sentence(COMPETITION, ITEM1A_25, topic="competition")
    return [tool_calls(read("Item 1A", 2025)), answer_message(make_answer(answer=[said_so]))]


def _fx03() -> list[Any]:
    return [tool_calls(lookup("revenue", 2025)), answer_message(GOOD)]


def _fx04() -> list[Any]:
    share = sentence(
        "Net income was 24.4% of revenue in FY2025.", "CALC-001", topic="the share of net income"
    )
    row = make_figure("Net income as a percentage of revenue", "CALC-001")
    return [
        tool_calls(lookup("revenue", 2025), lookup("net_income", 2025)),
        tool_calls(calc("percent_of", ["101050000000", "414530000000"], [NETINC25, REV25])),
        answer_message(make_answer(answer=[share], figures=[row])),
    ]


def _fx05() -> list[Any]:
    rows = [make_figure("Revenue", REV24), make_figure("Revenue", REV25)]
    return [
        tool_calls(read("Item 7", 2024), read("Item 7", 2025)),
        tool_calls(lookup("revenue", 2024), lookup("revenue", 2025)),
        answer_message(make_answer(answer=[SUPPORTED], figures=rows)),
    ]


def _fx06() -> list[Any]:
    return [answer_message(OUTSIDE)]


FIXTURE_SCRIPTS = {
    "FX-01": _fx01,
    "FX-02": _fx02,
    "FX-03": _fx03,
    "FX-04": _fx04,
    "FX-05": _fx05,
    "FX-06": _fx06,
}


def fixture_script(*question_ids: str) -> list[Any]:
    """The model messages that answer the fixture questions, in the order of the set.

    Without IDs: FX-01 to FX-06. FX-07 is never sent, so it has no message.
    """
    items: list[Any] = []
    for question_id in question_ids or tuple(FIXTURE_SCRIPTS):
        items.extend(FIXTURE_SCRIPTS[question_id]())
    return items


class ScriptedBuilder:
    """Builds the runtime of a run as ``reporttrace-eval`` does, but with the scripted model.

    It is what a test passes to ``main`` as ``build``: the real ``build_runtime`` on the
    settings of a test library, the recording fake model under the call budget, and the
    fake embeddings.
    """

    def __init__(self, items: Sequence[Any]) -> None:
        self.model: RecordingModel = recording_model(items)
        self.budget: CallBudget | None = None
        self.runtime: Runtime | None = None

    def __call__(self, settings: Settings, budget: CallBudget) -> Runtime:
        attach_budget(self.model, budget)
        self.budget = budget
        self.runtime = build_runtime(
            settings, chat_model=self.model, embeddings=make_fake_embeddings()
        )
        return self.runtime
