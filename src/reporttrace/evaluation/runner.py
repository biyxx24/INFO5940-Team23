"""The evaluation runner (C13, U4; BR-U4-109, BR-U4-111, BR-U4-114).

The runner asks each question through the one ``QuestionService``, as the backend does. It
builds no agent and calls no tool. After the final event of a question it reads the evidence
record of the conversation through the registry, copies what the metrics need, and never
writes to the registry or to the record (BR-U4-33).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol

from reporttrace.agent.checking import label_fits_calculation, quote_in_passage
from reporttrace.agent.context import EvidenceRecord, id_kind
from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.service import QuestionService
from reporttrace.domain import (
    AnswerEvent,
    CheckedAnswer,
    ErrorEvent,
    Passage,
    QuestionRequest,
    Selection,
)
from reporttrace.evaluation.question_set import EvalQuestion
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.passages import PassageStore

Status = Literal["answered", "error", "not_run"]

BUDGET_USED_UP = "the budget of model requests of this run was used up before this question"
BUDGET_USED_UP_DURING = (
    "the budget of model requests of this run was used up during this question, so it was "
    "not answered to its end"
)
NO_FINAL_EVENT = "the question service sent no final event"


@dataclass(frozen=True)
class FigureSource:
    """What the library or the evidence record holds for the source of one figure row.

    For a filed figure: the stored value and unit of its figure ID, and the names of its
    line item (the key, the label of the library, and the label it was filed under). For a
    calculation: the recorded result and its unit, and those expected labels of the question
    that fit the calculation by the rule of the answer check.
    """

    source_id: str
    kind: Literal["filed", "calculated"]
    value: Decimal
    unit: str
    names: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvalResult:
    """How one question of the set ended.

    ``retrieved_sections`` holds the section of every passage that the turn of this question
    put into the evidence record. For a question that starts a conversation these are all
    passages of the record. For a follow-up, a passage that only an earlier turn retrieved is
    left out, so that earlier evidence cannot count for the retrieval of a later question.

    ``figure_sources`` is not in the approved list of fields. It is needed because the
    stored value of a figure ID and the recorded result of a calculation exist only while
    the run is alive, and the report is written later.
    """

    question_id: str
    status: Status
    reason: str  # for not_run: why
    answer: CheckedAnswer | None
    error: ErrorEvent | None
    conversation_id: str | None
    retrieved_sections: list[str]
    quotes_checked: int
    quotes_matching: int
    seconds: float | None  # from the call of ask to the final event
    steps: int
    figure_sources: tuple[FigureSource, ...] = ()

    @property
    def was_run(self) -> bool:
        """True when the question was sent: it was answered or it ended with an error."""
        return self.status != "not_run"

    @property
    def failure(self) -> str:
        """The code of the error event, or the reason when there was no event."""
        return self.error.code if self.error is not None else self.reason


class ModelCallBudget(Protocol):
    """The part of the call budget of U3 that the runner reads."""

    refused: int

    def left(self) -> int: ...


def library_reason(question: EvalQuestion, companies: CompanyStore) -> str | None:
    """Why the library in use cannot answer a question, or ``None`` (BR-U4-114)."""
    if companies.get_company(question.ticker) is None:
        return f"the library in use does not hold the company {question.ticker}"
    held = {year.fiscal_year for year in companies.list_fiscal_years(question.ticker)}
    missing = [year for year in question.fiscal_years if year not in held]
    if missing:
        years = ", ".join(f"FY{year}" for year in missing)
        return f"the library in use does not hold {years} of {question.ticker}"
    return None


def not_sendable(questions: Sequence[EvalQuestion], companies: CompanyStore) -> dict[str, str]:
    """For each question that cannot be sent, the reason. Decided without any model call."""
    reasons: dict[str, str] = {}
    listed: set[str] = set()
    for question in questions:
        reason = library_reason(question, companies)
        if reason is None and question.follows is not None:
            if question.follows not in listed:
                reason = f"the question it follows ({question.follows}) is not part of this run"
            elif question.follows in reasons:
                reason = f"the question it follows ({question.follows}) cannot be run"
        if reason is not None:
            reasons[question.question_id] = reason
        listed.add(question.question_id)
    return reasons


def _not_run(question: EvalQuestion, reason: str, error: ErrorEvent | None = None) -> EvalResult:
    return EvalResult(
        question_id=question.question_id,
        status="not_run",
        reason=reason,
        answer=None,
        error=error,
        conversation_id=error.conversation_id if error is not None else None,
        retrieved_sections=[],
        quotes_checked=0,
        quotes_matching=0,
        seconds=None,
        steps=len(error.steps) if error is not None else 0,
    )


class EvaluationRunner:
    """Runs the questions of a set against the question service, in the order of the set."""

    def __init__(
        self,
        service: QuestionService,
        registry: ConversationRegistry,
        passages: PassageStore,
        figures: FigureStore,
        companies: CompanyStore,
        *,
        clock: Callable[[], float] = time.monotonic,
        budget: ModelCallBudget | None = None,
    ) -> None:
        self._service = service
        self._registry = registry
        self._passages = passages
        self._figures = figures
        self._companies = companies
        self._clock = clock
        self._budget = budget
        self._line_item_labels: dict[str, str] | None = None

    def run(
        self,
        questions: Sequence[EvalQuestion],
        on_result: Callable[[EvalResult], None] | None = None,
    ) -> list[EvalResult]:
        """Return one result for each question (business-logic-model.md, Section 7.2).

        ``on_result`` is called with each result as soon as its question has ended, so that
        the caller can keep it before the next question starts.
        """
        done: dict[str, EvalResult] = {}
        for question in questions:
            result = self._one(question, done)
            done[question.question_id] = result
            if on_result is not None:
                on_result(result)
        return [done[question.question_id] for question in questions]

    def _one(self, question: EvalQuestion, done: dict[str, EvalResult]) -> EvalResult:
        reason = library_reason(question, self._companies)
        if reason is not None:
            return _not_run(question, reason)
        conversation_id: str | None = None
        if question.follows is not None:
            parent = done.get(question.follows)
            if parent is None:
                return _not_run(
                    question,
                    f"the question it follows ({question.follows}) is not part of this run",
                )
            if parent.status != "answered" or parent.conversation_id is None:
                how = "was not run" if parent.status == "not_run" else "ended with an error"
                return _not_run(question, f"the question it follows ({question.follows}) {how}")
            conversation_id = parent.conversation_id
        if self._budget is not None and self._budget.left() <= 0:
            return _not_run(question, BUDGET_USED_UP)
        return self._ask(question, conversation_id)

    def _ask(self, question: EvalQuestion, conversation_id: str | None) -> EvalResult:
        # What earlier turns of the conversation retrieved, read before this turn starts.
        earlier = self._passages_of(conversation_id)
        refused_before = self._budget.refused if self._budget is not None else 0
        request = QuestionRequest(
            question.question,
            Selection(question.ticker, tuple(question.fiscal_years)),
            conversation_id,
        )
        final: AnswerEvent | ErrorEvent | None = None
        seconds: float | None = None
        started = self._clock()
        try:
            for event in self._service.ask(request):
                if isinstance(event, (AnswerEvent, ErrorEvent)):
                    final = event
                    seconds = self._clock() - started
        except Exception as error:
            # The service promises to raise for no question. If it ever does, the run goes on.
            final, reason = None, f"the question service raised {type(error).__name__}"
        else:
            reason = "" if final is not None else NO_FINAL_EVENT
        if isinstance(final, AnswerEvent):
            return self._answered(question, final, earlier, seconds)
        if self._budget is not None and self._budget.refused > refused_before:
            # The budget stopped the question, not the product: it counts in no metric.
            how = final.code if final is not None else reason
            return _not_run(question, f"{BUDGET_USED_UP_DURING} ({how})", final)
        if seconds is None:
            seconds = self._clock() - started
        return self._failed(question, reason, final, seconds)

    def _failed(
        self, question: EvalQuestion, reason: str, error: ErrorEvent | None, seconds: float
    ) -> EvalResult:
        """An error is kept in its result, and the run goes on (IT-E-02)."""
        return EvalResult(
            question_id=question.question_id,
            status="error",
            reason=reason,
            answer=None,
            error=error,
            conversation_id=error.conversation_id if error is not None else None,
            # The service puts the evidence back as it was before a failed question.
            retrieved_sections=[],
            quotes_checked=0,
            quotes_matching=0,
            seconds=seconds,
            steps=len(error.steps) if error is not None else 0,
        )

    def _answered(
        self,
        question: EvalQuestion,
        final: AnswerEvent,
        earlier: dict[str, Passage],
        seconds: float | None,
    ) -> EvalResult:
        answer = final.answer
        conversation = self._registry.get(final.conversation_id)
        # A conversation that is no longer there means "no details", not an error.
        evidence = conversation.evidence if conversation is not None else None
        retrieved: list[str] = []
        if evidence is not None:
            # A passage that a tool returned in this turn is a new copy in the record, also
            # when an earlier turn had it (BR-U2-56). The copy an earlier turn left is not
            # counted for this question.
            retrieved = [
                passage.section
                for passage in evidence.passages()
                if earlier.get(passage.evidence_id) is not passage
            ]
        matching = 0
        for quote in answer.quotes:
            stored = self._passages.get(quote.evidence_id)
            if stored is not None and quote_in_passage(quote.text, stored.text):
                matching += 1
        return EvalResult(
            question_id=question.question_id,
            status="answered",
            reason="",
            answer=answer,
            error=None,
            conversation_id=final.conversation_id,
            retrieved_sections=retrieved,
            quotes_checked=len(answer.quotes),
            quotes_matching=matching,
            seconds=seconds,
            steps=len(final.steps),
            figure_sources=self._figure_sources(question, answer, evidence),
        )

    def _passages_of(self, conversation_id: str | None) -> dict[str, Passage]:
        if conversation_id is None:
            return {}
        conversation = self._registry.get(conversation_id)
        if conversation is None:
            return {}
        return {passage.evidence_id: passage for passage in conversation.evidence.passages()}

    def _figure_sources(
        self, question: EvalQuestion, answer: CheckedAnswer, evidence: EvidenceRecord | None
    ) -> tuple[FigureSource, ...]:
        """What stands behind the figure rows of the answer, read while the run is alive."""
        sources: dict[str, FigureSource] = {}
        for row in answer.figures:
            if row.quoted or row.source_id in sources:
                continue
            kind = id_kind(row.source_id)
            if kind == "figure":
                stored = self._figures.get(row.source_id)
                if stored is None:
                    continue
                names = (
                    stored.line_item,
                    self._labels().get(stored.line_item, ""),
                    stored.filed_label,
                )
                sources[row.source_id] = FigureSource(
                    row.source_id,
                    "filed",
                    stored.value,
                    stored.unit,
                    tuple(name for name in names if name.strip()),
                )
            elif kind == "calculation" and evidence is not None:
                calculation = evidence.calculation(row.source_id)
                if calculation is None:
                    continue
                fitting = tuple(
                    expected.label
                    for expected in question.expected_figures
                    if expected.given_as == "calculated"
                    and label_fits_calculation(expected.label, calculation, evidence)
                )
                sources[row.source_id] = FigureSource(
                    row.source_id, "calculated", calculation.result, row.unit, fitting
                )
        return tuple(sources.values())

    def _labels(self) -> dict[str, str]:
        if self._line_item_labels is None:
            self._line_item_labels = self._figures.line_item_labels()
        return self._line_item_labels
