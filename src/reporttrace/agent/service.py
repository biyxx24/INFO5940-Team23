"""The question service: one question in, events out (C6, U3).

``ask`` yields a ``StepEvent`` for each real step and then exactly one ``AnswerEvent`` or
``ErrorEvent``. Every request goes through the phases created, validated, admitted, running,
and finalized, and it ends through the one function ``_finish``, which is the only code that
writes the log line and the only code that releases a conversation (BR-U3-82).
"""

from __future__ import annotations

import copy
import logging
import threading
import time
from collections.abc import Generator, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from langchain.agents.structured_output import StructuredOutputValidationError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, RemoveMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import ValidationError

from reporttrace.agent.answer_schema import AgentAnswer
from reporttrace.agent.checking import AnswerChecker
from reporttrace.agent.context import AgentContext, EvidenceRecord
from reporttrace.agent.conversations import Conversation, ConversationBusy, ConversationRegistry
from reporttrace.agent.factory import STREAM_MODES, Agent, build_agent, run_config
from reporttrace.agent.middleware import (
    QUESTION_LIMIT,
    ModelCallFailed,
    QuestionStopped,
    ToolFailure,
    ToolGateState,
)
from reporttrace.agent.prompts import (
    QuestionFacts,
    build_facts,
    build_format_retry_message,
    build_retry_message,
    render_checked_answer,
    render_system_prompt,
)
from reporttrace.agent.run_log import RunLogWriter
from reporttrace.agent.steps import (
    LIMIT_GUARD,
    REPEATED_CALL,
    UNKNOWN_TOOL,
    StepRecorder,
    blocked_calls,
    describe_check,
    describe_limit,
    describe_second_attempt,
    describe_tool_call,
    describe_tool_error,
    token_usage,
)
from reporttrace.agent.tables import with_table_failures
from reporttrace.agent.wording import plain_wording
from reporttrace.domain import (
    AnswerEvent,
    CheckedAnswer,
    CheckResult,
    ErrorEvent,
    QuestionEvent,
    QuestionRequest,
    RemovedItem,
    RunRecord,
    Selection,
    StepEvent,
    StepKind,
    TokenUsage,
    ToolCallRecord,
)
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.vectors import PassageIndex
from reporttrace.tools.errors import LibraryFault

logger = logging.getLogger(__name__)

QUESTION_MAX_LENGTH = 1000
ERROR_TEXT_LIMIT = 300
OUTPUT_ERROR_PARTS = 5
NO_ANSWER_SUMMARY = "no answer was returned"
LIMIT_GUARD_ANOMALY = "limit guard used"
REPEAT_STOP_ANOMALY = "repeat stop used"
# The node of the agent graph that runs the tool calls; it sends one update for each call.
TOOLS_NODE = "tools"

MODEL_ERROR = "MODEL_ERROR"
ANSWER_FORMAT_ERROR = "ANSWER_FORMAT_ERROR"
LIBRARY_FAULT = "LIBRARY_FAULT"
TOOL_FAILURE = "TOOL_FAILURE"
CONVERSATION_BUSY = "CONVERSATION_BUSY"
CONVERSATION_CLOSED = "CONVERSATION_CLOSED"
INVALID_QUESTION = "INVALID_QUESTION"
INTERNAL_ERROR = "INTERNAL_ERROR"
CANCELLED = "CANCELLED"

ERROR_MESSAGES = {
    MODEL_ERROR: (
        "The AI service did not respond after several tries, so no answer can be shown. The "
        "steps completed so far are listed. Please try again in a moment."
    ),
    ANSWER_FORMAT_ERROR: (
        "The AI service returned its answer in a form that could not be read, twice, so no "
        "answer can be shown. Please ask again."
    ),
    LIBRARY_FAULT: (
        "The report library has a technical fault: its search index does not match the stored "
        "text of the {year} annual report. This is not a gap in the report. Rebuild the "
        "library with `uv run reporttrace-ingest`, then restart ReportTrace."
    ),
    TOOL_FAILURE: (
        "A part of ReportTrace that reads the report library failed, so this question could "
        "not be answered. This is a technical problem, not a gap in the reports. Please try "
        "again; if it happens again, check the library and the run log."
    ),
    CONVERSATION_BUSY: (
        "This conversation is still answering an earlier question. Wait for that answer, then "
        "ask again."
    ),
    CONVERSATION_CLOSED: (
        "This conversation was cleared or replaced before the answer was ready, so no answer "
        "is shown."
    ),
    INVALID_QUESTION: "A question must have 1 to 1,000 characters.",
    INTERNAL_ERROR: (
        "ReportTrace could not finish this question because of an internal error. Please try "
        "again. The run log has the details."
    ),
}
_CANCELLED_TEXT = "The caller stopped reading the events before the request was finalized."

STATUS_ANSWERED = "answered"
STATUS_ERROR = "error"
STATUS_CANCELLED = "cancelled"

REASON_CHECK_FAILED = "check_failed"
REASON_INVALID_ANSWER = "invalid_answer"

# Removed items that are not failures of the check (BR-U3-62).
_NOT_A_FAILURE = frozenset(
    {"label_replaced", "suggestion_with_claim", "too_many_suggestions", "outside_scope"}
)
_STATEMENT_PARTS = frozenset({"answer", "comparison", "quotes", "figures"})
_EXECUTED = frozenset({"ok", "error", "failed"})


def _cut(text: str, limit: int = ERROR_TEXT_LIMIT) -> str:
    return text if len(text) <= limit else text[:limit]


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Outcome:
    """How a request ended: its status, its code, and the text for the log."""

    status: str
    code: str | None = None
    error_text: str | None = None
    message: str = ""


class _Ended(Exception):
    """Ends the body of a question with an outcome that is already known."""

    def __init__(self, outcome: Outcome) -> None:
        super().__init__(outcome.code)
        self.outcome = outcome


@dataclass
class _OpenCall:
    """A tool call that has started and has not finished yet."""

    call_id: str
    name: str
    arguments: dict[str, Any]
    attempt: int
    started_ms: int
    fiscal_year: int | None


@dataclass
class QuestionRun:
    """The state of one request. It is made by the first statement of ``ask`` (BR-U3-81)."""

    request: QuestionRequest
    # identity and time
    run_id: str = field(default_factory=lambda: uuid4().hex)
    started_at: datetime = field(default_factory=_utc_now)
    clock: float = field(default_factory=time.monotonic)
    finished_at: datetime | None = None
    # life cycle
    phase: str = "created"
    acquired: bool = False
    finalized: bool = False
    conversation: Conversation | None = None
    stream: Iterator[Any] | None = None
    # budget
    gate: ToolGateState | None = None
    limit_reached: bool = False
    limit_step_sent: bool = False
    # The permitted calls of a partly blocked model message that have not run yet, and the
    # records of its blocked calls, held until those calls have run (BR-U3-54).
    waiting_calls: set[str] = field(default_factory=set)
    held_blocked: list[ToolCallRecord] = field(default_factory=list)
    # record
    recorder: StepRecorder = field(init=False)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    open_call: _OpenCall | None = None
    dropped_call_ids: set[str] = field(default_factory=set)
    drafts: list[str] = field(default_factory=list)
    check_results: list[CheckResult] = field(default_factory=list)
    removed: list[RemovedItem] = field(default_factory=list)
    usage: list[TokenUsage] = field(default_factory=list)
    output_errors: list[str] = field(default_factory=list)
    final_answer: CheckedAnswer | None = None
    second_attempt_reason: str | None = None
    attempt: int = 1
    model_message: AIMessage | None = None
    answer: AgentAnswer | None = None
    failed_year: int | None = None
    faults: list[str] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)
    conversation_reset: bool = False
    # roll-back
    message_ids: set[str] | None = None
    evidence_copy: EvidenceRecord | None = None
    faults_before: int = 0
    anomalies_before: int = 0

    def __post_init__(self) -> None:
        self.recorder = StepRecorder(self.clock)

    def elapsed_ms(self) -> int:
        """Milliseconds since the request started."""
        return self.recorder.elapsed_ms()


_Events = Generator[StepEvent, None, None]


class QuestionService:
    """Answers questions about the selected annual reports. U4 calls ``ask`` and ``clear``."""

    def __init__(
        self,
        model: BaseChatModel,
        index: PassageIndex,
        passages: PassageStore,
        figures: FigureStore,
        companies: CompanyStore,
        registry: ConversationRegistry,
        run_log: RunLogWriter,
        checkpointer: InMemorySaver,
        *,
        model_name: str = "",
        tool_call_limit: int = QUESTION_LIMIT,
    ) -> None:
        self._model = model
        self._index = index
        self._passages = passages
        self._figures = figures
        self._companies = companies
        self._registry = registry
        self._run_log = run_log
        self._checkpointer = checkpointer
        self._model_name = model_name
        self._limit = max(0, tool_call_limit)
        # Used only to read and to update the state of a thread; it never calls the model.
        self._state_graph: Agent = build_agent(
            model,
            checkpointer,
            run_limit=0,
            system_prompt="",
            tool_lock=threading.Lock(),
            gate_state=ToolGateState(limit=0),
        )

    # --- The public interface -----------------------------------------------------------------

    def ask(self, request: QuestionRequest) -> Iterator[QuestionEvent]:
        """Yield StepEvents as they happen, then exactly one AnswerEvent or ErrorEvent.

        It raises for no question: every failure becomes an ``ErrorEvent``. Closing the
        iterator before the final event cancels the question.
        """
        run = QuestionRun(request)
        try:
            outcome = yield from self._answer(run)
            self._finish(run, outcome)
            yield self._final_event(run, outcome)
        finally:
            # No effect for a finalized run; it cancels a run whose generator was closed.
            self._finish(run, Outcome(STATUS_CANCELLED, CANCELLED, _CANCELLED_TEXT))

    def clear(self, conversation_id: str) -> None:
        """Delete a conversation; an unknown ID does nothing (BR-U3-44)."""
        self._registry.clear(conversation_id)

    # --- One question -------------------------------------------------------------------------

    def _answer(self, run: QuestionRun) -> Generator[StepEvent, None, Outcome]:
        """Run the question; a LIMIT_REACHED step still held when it ends is sent last."""
        outcome = yield from self._outcome(run)
        yield from self._release_limit(run)
        return outcome

    def _outcome(self, run: QuestionRun) -> Generator[StepEvent, None, Outcome]:
        """Run the question and turn every exception into an outcome (logic model 7)."""
        try:
            yield from self._run_question(run)
        except _Ended as ended:
            return ended.outcome
        except ModelCallFailed as error:
            return _error(MODEL_ERROR, f"{error.exception_type}: {error.message}")
        except LibraryFault as error:
            year = f"FY{run.failed_year}" if run.failed_year is not None else "a selected"
            return Outcome(
                STATUS_ERROR,
                LIBRARY_FAULT,
                _cut(f"{LIBRARY_FAULT}: {error.message}"),
                ERROR_MESSAGES[LIBRARY_FAULT].format(year=year),
            )
        except ToolFailure as error:
            text = f"{error.tool_name}: {error.exception_type}: {error.message}"
            return _error(TOOL_FAILURE, text)
        except Exception as error:
            if run.conversation is not None and run.conversation.closed:
                return _closed()
            logger.error("question %s failed with %s", run.run_id, type(error).__name__)
            return _error(INTERNAL_ERROR, f"{type(error).__name__}: {error}")
        return Outcome(STATUS_ANSWERED)

    def _run_question(self, run: QuestionRun) -> _Events:
        request = run.request
        question = request.question.strip() if isinstance(request.question, str) else ""
        if not question or len(question) > QUESTION_MAX_LENGTH:
            raise _Ended(_error(INVALID_QUESTION, ERROR_MESSAGES[INVALID_QUESTION]))
        run.phase = "validated"

        try:
            conversation = self._registry.start_question(
                request.conversation_id, request.selection, run.run_id
            )
        except ConversationBusy:
            raise _Ended(_error(CONVERSATION_BUSY, ERROR_MESSAGES[CONVERSATION_BUSY])) from None
        run.conversation = conversation
        run.acquired = True
        run.phase = "admitted"

        # What the roll-back needs is taken before anything is read or written (BR-U3-51).
        evidence = conversation.evidence
        run.faults_before = len(evidence.faults())
        run.anomalies_before = len(evidence.anomalies())
        run.evidence_copy = copy.deepcopy(evidence)
        run.message_ids = {str(message.id) for message in self._thread(conversation)}
        run.gate = ToolGateState(
            limit=self._limit, started=run.clock, closed=lambda: conversation.closed
        )
        checker = AnswerChecker(request.selection)
        facts = build_facts(request.selection, self._companies, self._figures)
        run.phase = "running"

        # Attempt 1.
        first = HumanMessage(question, id=f"q-{run.run_id}")
        summary = yield from self._attempt(run, 1, first, facts, self._limit)
        if summary is None:
            result = yield from self._check(run, checker, 1)
            if result.passed:
                self._build(run, checker, result, 1)
                return
            run.second_attempt_reason = REASON_CHECK_FAILED
        else:
            run.second_attempt_reason = REASON_INVALID_ANSWER

        # Attempt 2: at most one, within what is left of the budget (BR-U3-7, BR-U3-35).
        remaining = run.gate.remaining()
        yield self._step(
            run,
            StepKind.SECOND_ATTEMPT,
            describe_second_attempt(run.second_attempt_reason, remaining),
        )
        if summary is None:
            text = build_retry_message(
                result.failures, conversation.evidence, remaining, run.answer
            )
        else:
            text = build_format_retry_message(summary, remaining)
        retry = HumanMessage(text, id=f"retry-{run.run_id}")
        summary = yield from self._attempt(run, 2, retry, facts, remaining)
        if summary is not None:
            raise _Ended(_error(ANSWER_FORMAT_ERROR, "; ".join(run.output_errors)))
        result = yield from self._check(run, checker, 2)
        self._build(run, checker, result, 2)

    def _attempt(
        self,
        run: QuestionRun,
        attempt: int,
        message: HumanMessage,
        facts: QuestionFacts,
        run_limit: int,
    ) -> Generator[StepEvent, None, str | None]:
        """Run one attempt of the agent. Return ``None`` when it gave an answer, otherwise
        the summary of why the answer could not be read (BR-U3-34)."""
        conversation = _conversation_of(run)
        gate = run.gate if run.gate is not None else ToolGateState()
        run.attempt = attempt
        run.model_message = None
        run.answer = None
        agent = build_agent(
            self._model,
            self._checkpointer,
            run_limit=run_limit,
            system_prompt=render_system_prompt(facts, run_limit),
            tool_lock=conversation.tool_lock,
            gate_state=gate,
            # Rendered again before every model request, for the calls left then (BR-U3-99).
            prompt=lambda calls: render_system_prompt(facts, calls),
        )
        context = AgentContext(
            selection=conversation.selection,
            index=self._index,
            passages=self._passages,
            figures=self._figures,
            evidence=conversation.evidence,
        )
        stream = agent.stream(
            {"messages": [message]},
            config=run_config(conversation.thread_id),
            context=context,
            stream_mode=STREAM_MODES,
        )
        run.stream = stream
        try:
            for mode, chunk in stream:
                self._stop_if_closed(run)
                if mode == "custom":
                    yield from self._on_tool_event(run, chunk)
                else:
                    yield from self._on_update(run, chunk)
        except StructuredOutputValidationError as error:
            # The answer could not be read: its text and its tokens come with the error.
            run.usage.append(token_usage(error.ai_message))
            run.drafts.append(_text_of(error.ai_message))
            summary = _cut(_summary_of(error.source))
            run.output_errors.append(summary)
            run.stream = None
            yield from self._release_limit(run)
            return summary
        except QuestionStopped:
            # The gate ran nothing because the conversation was closed (BR-U3-78).
            raise _Ended(_closed()) from None
        except Exception:
            self._fail_open_call(run)
            raise
        run.stream = None
        self._stop_if_closed(run)
        yield from self._release_limit(run)
        if run.answer is None:
            run.output_errors.append(NO_ANSWER_SUMMARY)
            return NO_ANSWER_SUMMARY
        return None

    def _check(
        self, run: QuestionRun, checker: AnswerChecker, attempt: int
    ) -> Generator[StepEvent, None, CheckResult]:
        """Send the check step, then check the answer of the attempt (BR-U3-33).

        The years in the topics and the suggestions are written in words first (BR-U3-106).
        The table guard then adds its failures to those of the answer check; it removes
        none (BR-U3-103).
        """
        yield self._step(run, StepKind.ANSWER_CHECK, describe_check(attempt))
        if run.answer is None:  # pragma: no cover - _attempt returns a summary instead
            raise RuntimeError("an attempt without an answer reached the check")
        conversation = _conversation_of(run)
        run.answer = plain_wording(run.answer, conversation.selection)
        result = checker.check(run.answer, conversation.evidence)
        result = with_table_failures(result, run.answer, conversation.evidence)
        run.check_results.append(result)
        return result

    def _build(
        self, run: QuestionRun, checker: AnswerChecker, result: CheckResult, attempt: int
    ) -> None:
        """Build the shown answer and clean the thread (logic model 3.1, steps 9 and 10)."""
        conversation = _conversation_of(run)
        self._stop_if_closed(run)
        if run.answer is None:  # pragma: no cover - guarded by _attempt
            raise RuntimeError("no answer to build")
        checked, removed = checker.build_checked_answer(
            run.answer, result, conversation.evidence, run.limit_reached, attempt=attempt
        )
        run.final_answer = checked
        run.removed = removed
        try:
            self._clean_thread(run, checked)
        except Exception as error:
            # The answer passed the check, so it is still shown (BR-U3-79).
            logger.error("cleaning for %s failed with %s", run.run_id, type(error).__name__)
            run.conversation_reset = True
            self._registry.close(conversation)
        conversation.questions += 1

    # --- Stream chunks (logic model 4) ----------------------------------------------------------

    def _on_tool_event(self, run: QuestionRun, event: object) -> _Events:
        if not isinstance(event, Mapping):
            return
        kind = event.get("type")
        if kind == "tool_started":
            yield from self._tool_started(run, event)
        elif kind == "tool_finished":
            yield from self._tool_finished(run, event)
        elif kind == "tool_refused":
            yield from self._tool_refused(run, event)

    def _tool_started(self, run: QuestionRun, event: Mapping[str, Any]) -> _Events:
        name = str(event.get("name") or "")
        arguments = dict(event.get("arguments") or {})
        described = describe_tool_call(name, arguments, _conversation_of(run).evidence)
        year = described.fiscal_year if described is not None else None
        run.open_call = _OpenCall(
            call_id=str(event.get("call_id") or ""),
            name=name,
            arguments=arguments,
            attempt=run.attempt,
            started_ms=int(event.get("at_ms") or 0),
            fiscal_year=year,
        )
        if described is not None:
            yield self._step(run, described.kind, described.description, year)

    def _tool_finished(self, run: QuestionRun, event: Mapping[str, Any]) -> _Events:
        call = run.open_call
        if call is None or call.call_id != str(event.get("call_id") or ""):
            return
        run.open_call = None
        status = "error" if event.get("status") == "error" else "ok"
        code = event.get("error_code")
        message = event.get("error_message")
        run.tool_calls.append(
            ToolCallRecord(
                name=call.name,
                arguments=call.arguments,
                returned_ids=list(event.get("returned_ids") or []),
                error=_cut(str(message)) if message else None,
                call_id=call.call_id,
                attempt=call.attempt,
                status=status,
                error_code=str(code) if code else None,
                started_ms=call.started_ms,
                duration_ms=int(event.get("duration_ms") or 0),
            )
        )
        if status == "error":
            text = describe_tool_error(str(code) if code else None, call.arguments)
            yield self._step(run, StepKind.TOOL_ERROR, text, call.fiscal_year)

    def _tool_refused(self, run: QuestionRun, event: Mapping[str, Any]) -> _Events:
        code = str(event.get("code") or "")
        call_id = str(event.get("call_id") or "")
        name = str(event.get("name") or "")
        arguments = dict(event.get("arguments") or {})
        at_ms = int(event.get("at_ms") or 0)
        if code == LIMIT_GUARD:
            # The second guard of BR-U3-70 answered the call like a blocked call.
            run.anomalies.append(LIMIT_GUARD_ANOMALY)
            run.tool_calls.append(self._blocked_record(run, call_id, name, arguments, at_ms))
            run.limit_reached = True
            if not run.waiting_calls:
                yield from self._release_limit(run)
            return
        if code == REPEATED_CALL:
            # Its exchange is taken out of the thread when the thread is cleaned.
            run.dropped_call_ids.add(call_id)
        status = "repeated" if code == REPEATED_CALL else "error"
        run.tool_calls.append(
            ToolCallRecord(
                name=name,
                arguments=arguments,
                returned_ids=[],
                error=None,
                call_id=call_id,
                attempt=run.attempt,
                status=status,
                error_code=code if code in (REPEATED_CALL, UNKNOWN_TOOL) else None,
                started_ms=at_ms,
            )
        )
        described = describe_tool_call(name, arguments, _conversation_of(run).evidence)
        year = described.fiscal_year if described is not None else None
        yield self._step(run, StepKind.TOOL_ERROR, describe_tool_error(code, arguments), year)

    def _on_update(self, run: QuestionRun, chunk: object) -> _Events:
        if not isinstance(chunk, Mapping):
            return
        for node, update in chunk.items():
            if not isinstance(update, Mapping):
                continue
            if node == "model":
                # A held LIMIT_REACHED step is sent before the next model turn at the latest.
                yield from self._release_limit(run)
                self._model_update(run, update)
            elif node == TOOLS_NODE:
                # One update for each call that ran or was refused, after it ended.
                run.waiting_calls.difference_update(_tool_call_ids(update))
                if not run.waiting_calls:
                    yield from self._release_limit(run)
            elif str(node).startswith("ToolCallLimitMiddleware"):
                yield from self._limit_update(run, update)

    def _model_update(self, run: QuestionRun, update: Mapping[str, Any]) -> None:
        messages = update.get("messages") or []
        message = next((item for item in reversed(messages) if isinstance(item, AIMessage)), None)
        if message is not None:
            run.usage.append(token_usage(message))
            run.model_message = message
        answer = update.get("structured_response")
        if isinstance(answer, AgentAnswer):
            # The answer of an attempt is that of its last model update (BR-U3-32).
            run.answer = answer
            run.drafts.append(answer.model_dump_json())

    def _limit_update(self, run: QuestionRun, update: Mapping[str, Any]) -> _Events:
        """The calls of one model message that the limit blocked (BR-U3-8, BR-U3-54).

        The limit update arrives before the permitted calls of the same message run. The
        records of the blocked calls and the LIMIT_REACHED step are held until those calls
        have run, so that the steps and the log follow the order of what happened.
        """
        blocked = blocked_calls(update, run.model_message)
        if not blocked:
            return
        at_ms = run.elapsed_ms()
        for call in blocked:
            run.held_blocked.append(
                self._blocked_record(run, call.call_id, call.name, call.arguments, at_ms)
            )
        run.limit_reached = True
        blocked_ids = {call.call_id for call in blocked}
        requested = run.model_message.tool_calls if run.model_message is not None else []
        run.waiting_calls = {
            str(call["id"]) for call in requested if str(call["id"]) not in blocked_ids
        }
        if not run.waiting_calls:
            yield from self._release_limit(run)

    def _blocked_record(
        self, run: QuestionRun, call_id: str, name: str, arguments: dict[str, Any], at_ms: int
    ) -> ToolCallRecord:
        """A call that was not run and not counted (BR-U3-8, BR-U3-10)."""
        run.dropped_call_ids.add(call_id)
        return ToolCallRecord(
            name=name,
            arguments=arguments,
            returned_ids=[],
            error=None,
            call_id=call_id,
            attempt=run.attempt,
            status="blocked",
            started_ms=at_ms,
        )

    def _release_limit(self, run: QuestionRun) -> _Events:
        """Record the held blocked calls and send LIMIT_REACHED once (BR-U3-54)."""
        run.waiting_calls.clear()
        run.tool_calls.extend(run.held_blocked)
        run.held_blocked.clear()
        if run.limit_reached and not run.limit_step_sent:
            run.limit_step_sent = True
            yield self._step(run, StepKind.LIMIT_REACHED, describe_limit(self._limit))

    def _fail_open_call(self, run: QuestionRun) -> None:
        """Close the record of the call that ended the question (logic model 4)."""
        call = run.open_call
        if call is None:
            return
        run.open_call = None
        run.failed_year = call.fiscal_year
        run.tool_calls.append(
            ToolCallRecord(
                name=call.name,
                arguments=call.arguments,
                returned_ids=[],
                error=None,
                call_id=call.call_id,
                attempt=call.attempt,
                status="failed",
                started_ms=call.started_ms,
                duration_ms=max(0, run.elapsed_ms() - call.started_ms),
            )
        )

    def _step(
        self, run: QuestionRun, kind: StepKind, description: str, fiscal_year: int | None = None
    ) -> StepEvent:
        step = run.recorder.add(kind, description, fiscal_year)
        return StepEvent(_conversation_of(run).conversation_id, step)

    def _stop_if_closed(self, run: QuestionRun) -> None:
        """A closed conversation never gets an answer (BR-U3-78)."""
        if run.conversation is not None and run.conversation.closed:
            raise _Ended(_closed())

    # --- The thread ----------------------------------------------------------------------------

    def _thread(self, conversation: Conversation) -> list[AnyMessage]:
        """The messages of the conversation's thread."""
        config = run_config(conversation.thread_id)
        if self._checkpointer.get_tuple(config) is None:
            return []
        return list(self._state_graph.get_state(config).values.get("messages", []))

    def _clean_thread(self, run: QuestionRun, checked: CheckedAnswer) -> None:
        """One update after an answer (BR-U3-48): the drafts, the retry message, and the
        blocked and repeated exchanges go; the compact checked answer is added."""
        conversation = _conversation_of(run)
        known = run.message_ids or set()
        dropped = run.dropped_call_ids
        changes: list[AnyMessage | RemoveMessage] = []
        for message in self._thread(conversation):
            message_id = str(message.id)
            if message_id in known or message_id == f"q-{run.run_id}":
                continue
            if isinstance(message, ToolMessage):
                if message.tool_call_id in dropped:
                    changes.append(RemoveMessage(id=message_id))
            elif isinstance(message, AIMessage):
                kept = [call for call in message.tool_calls if call["id"] not in dropped]
                if not kept:
                    # A draft answer, or a message whose calls were all blocked or repeated.
                    changes.append(RemoveMessage(id=message_id))
                elif len(kept) < len(message.tool_calls):
                    changes.append(
                        AIMessage(content=message.content, tool_calls=kept, id=message_id)
                    )
            else:
                # The retry message.
                changes.append(RemoveMessage(id=message_id))
        changes.append(AIMessage(content=render_checked_answer(checked), id=f"ans-{run.run_id}"))
        self._state_graph.update_state(run_config(conversation.thread_id), {"messages": changes})

    def _roll_back(self, run: QuestionRun) -> None:
        """Put the thread and the evidence back as they were before the question
        (BR-U3-51; the method is Section 7 of the logic model)."""
        conversation = _conversation_of(run)
        config = run_config(conversation.thread_id)
        if run.message_ids is not None and self._checkpointer.get_tuple(config) is not None:
            # A tool result of an unfinished step is still a pending write; this writes it
            # into the thread, so that it has an ID and can be removed.
            self._state_graph.update_state(config, {"messages": []})
            added = [
                RemoveMessage(id=str(message.id))
                for message in self._thread(conversation)
                if str(message.id) not in run.message_ids
            ]
            if added:
                self._state_graph.update_state(config, {"messages": added})
        if run.evidence_copy is not None:
            conversation.evidence = run.evidence_copy

    # --- The one end of every request (logic model 3.2) --------------------------------------

    def _finish(self, run: QuestionRun, outcome: Outcome) -> None:
        """Write the log line and release the conversation, once for each request."""
        if run.finalized:
            return
        run.finalized = True
        conversation = run.conversation
        try:
            if conversation is not None:
                if outcome.status != STATUS_ANSWERED:
                    self._stop(run)
                self._take_faults(run, conversation)
                if outcome.status != STATUS_ANSWERED and not conversation.closed:
                    try:
                        self._roll_back(run)
                    except Exception as error:
                        # A conversation is never left half rolled back (BR-U3-79).
                        logger.error(
                            "roll-back for %s failed with %s", run.run_id, type(error).__name__
                        )
                        run.conversation_reset = True
                        self._registry.close(conversation)
            # Blocked calls still held when the question was stopped (BR-U3-54).
            run.tool_calls.extend(run.held_blocked)
            run.held_blocked.clear()
            run.finished_at = _utc_now()
            self._run_log.write(self._record(run, outcome))
        except Exception as error:  # pragma: no cover - nothing above is expected to raise
            logger.error("finishing %s failed with %s", run.run_id, type(error).__name__)
        finally:
            if run.acquired and conversation is not None:
                self._registry.finish_question(conversation, run.run_id)
            run.phase = "finalized"

    def _stop(self, run: QuestionRun) -> None:
        """Stop the agent of a question that ends without an answer (logic model 7, step 1).

        The stop flag comes first: it keeps the other calls of the same model message from
        running while the stream is being closed.
        """
        if run.gate is not None:
            run.gate.stop = True
        self._close_stream(run)
        self._fail_open_call(run)

    def _close_stream(self, run: QuestionRun) -> None:
        """Close the agent stream if it is open; closing waits for a tool that is running."""
        stream, run.stream = run.stream, None
        close = getattr(stream, "close", None)
        if close is None:
            return
        try:
            close()
        except Exception as error:
            logger.warning("closing the stream of %s raised %s", run.run_id, type(error).__name__)

    def _take_faults(self, run: QuestionRun, conversation: Conversation) -> None:
        """What the tools recorded during this question, taken before the roll-back
        (BR-U3-18)."""
        evidence = conversation.evidence
        run.faults.extend(evidence.faults()[run.faults_before :])
        run.anomalies.extend(evidence.anomalies()[run.anomalies_before :])

    def _final_event(self, run: QuestionRun, outcome: Outcome) -> QuestionEvent:
        steps = list(run.recorder.steps)
        conversation = run.conversation
        if outcome.status == STATUS_ANSWERED and conversation and run.final_answer is not None:
            return AnswerEvent(
                conversation_id=conversation.conversation_id,
                selection=conversation.selection,
                answer=run.final_answer,
                steps=steps,
                limit_reached=run.limit_reached,
            )
        code = outcome.code or INTERNAL_ERROR
        sent = run.request.conversation_id or None
        return ErrorEvent(
            conversation_id=conversation.conversation_id if conversation else sent,
            code=code,
            message=outcome.message or ERROR_MESSAGES.get(code, ERROR_MESSAGES[INTERNAL_ERROR]),
            steps=steps,
        )

    def _record(self, run: QuestionRun, outcome: Outcome) -> RunRecord:
        """The line of the run log (BR-U3-61, BR-U3-85, BR-U3-88)."""
        request = run.request
        conversation = run.conversation
        question = request.question if isinstance(request.question, str) else ""
        steps = list(run.recorder.steps)
        calls = _with_failure(run.tool_calls, outcome)
        repeated = sum(1 for call in calls if call.status == "repeated")
        executed = sum(1 for call in calls if call.status in _EXECUTED)
        # The counter of the gate is the source of the budget (BR-U3-70). After a cancel it
        # can be ahead of the events that were read.
        budget = run.gate.counted if run.gate is not None else 0
        executed = max(executed, budget - repeated)
        total = TokenUsage()
        for usage in run.usage:
            total = total.plus(usage)
        finished = run.finished_at or _utc_now()
        anomalies = list(run.anomalies)
        if run.gate is not None and run.gate.repeat_stop:
            anomalies.append(REPEAT_STOP_ANOMALY)
        return RunRecord(
            started_at=run.started_at.isoformat(),
            question=question[:QUESTION_MAX_LENGTH],
            selection=_selection_of(request),
            conversation_id=(
                conversation.conversation_id if conversation else request.conversation_id or ""
            ),
            steps=steps,
            tool_calls=calls,
            drafts=list(run.drafts),
            check_results=list(run.check_results),
            removed=list(run.removed),
            final_answer=run.final_answer if outcome.status == STATUS_ANSWERED else None,
            step_ms=[step.elapsed_ms for step in steps],
            total_ms=run.elapsed_ms(),
            token_usage_per_call=list(run.usage),
            token_usage_total=total,
            limit_reached=run.limit_reached,
            second_attempt_used=run.second_attempt_reason is not None,
            error=_cut(outcome.error_text) if outcome.error_text else None,
            run_id=run.run_id,
            finished_at=finished.isoformat(),
            model=self._model_name,
            status=outcome.status,
            error_code=outcome.code,
            executed_tool_calls=executed,
            repeated_tool_calls=repeated,
            blocked_tool_calls=sum(1 for call in calls if call.status == "blocked"),
            budget_used=executed + repeated,
            model_calls=len(run.usage),
            second_attempt_reason=run.second_attempt_reason,
            output_errors=list(run.output_errors),
            failures_per_attempt=[len(result.failures) for result in run.check_results],
            removed_statement_count=sum(
                1
                for item in run.removed
                if item.part in _STATEMENT_PARTS and item.reason not in _NOT_A_FAILURE
            ),
            anomalies=anomalies,
            faults=list(run.faults),
            question_length=len(question),
            conversation_reset=run.conversation_reset,
        )


def _error(code: str, error_text: str) -> Outcome:
    return Outcome(STATUS_ERROR, code, _cut(error_text), ERROR_MESSAGES[code])


def _closed() -> Outcome:
    message = ERROR_MESSAGES[CONVERSATION_CLOSED]
    return Outcome(STATUS_CANCELLED, CONVERSATION_CLOSED, message, message)


def _conversation_of(run: QuestionRun) -> Conversation:
    if run.conversation is None:  # pragma: no cover - only called after admission
        raise RuntimeError("the request has no conversation yet")
    return run.conversation


def _selection_of(request: QuestionRequest) -> Selection:
    return request.selection


def _tool_call_ids(update: Mapping[str, Any]) -> set[str]:
    """The IDs of the calls whose results a tools update carries."""
    messages = update.get("messages")
    if not isinstance(messages, list):
        return set()
    return {str(item.tool_call_id) for item in messages if isinstance(item, ToolMessage)}


def _text_of(message: AIMessage) -> str:
    content = message.content
    return content if isinstance(content, str) else str(content)


def _summary_of(source: BaseException) -> str:
    """Why an answer could not be read: field paths and messages, never the text of the
    answer (plan Section 3.3, detail 7)."""
    error: BaseException | None = source
    for _ in range(4):
        if error is None or isinstance(error, ValidationError):
            break
        error = error.__cause__
    if isinstance(error, ValidationError):
        parts = []
        for item in error.errors(include_input=False, include_url=False)[:OUTPUT_ERROR_PARTS]:
            path = ".".join(str(part) for part in item.get("loc", ())) or "answer"
            parts.append(f"{path}: {item.get('msg', 'invalid')}")
        more = error.error_count() - len(parts)
        if more > 0:
            parts.append(f"and {more} more")
        return "; ".join(parts)
    if isinstance(source.__cause__, ValueError) and "JSON" in type(source.__cause__).__name__:
        return "the answer is not valid JSON"
    return f"{type(source).__name__}: {source}"


def _with_failure(calls: list[ToolCallRecord], outcome: Outcome) -> list[ToolCallRecord]:
    """Give the call that ended the question its code and its text."""
    if outcome.code not in (LIBRARY_FAULT, TOOL_FAILURE):
        return list(calls)
    result = []
    for call in calls:
        if call.status == "failed" and call.error_code is None:
            call = ToolCallRecord(
                name=call.name,
                arguments=call.arguments,
                returned_ids=call.returned_ids,
                error=outcome.error_text,
                call_id=call.call_id,
                attempt=call.attempt,
                status=call.status,
                error_code=outcome.code,
                started_ms=call.started_ms,
                duration_ms=call.duration_ms,
            )
        result.append(call)
    return result
