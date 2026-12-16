"""Test support for the agent loop and the question service (U3).

``run_attempt`` runs one attempt of the real agent on a library with the recording fake
model, as the service does: the same factory, the same run config, the same stream modes.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from reporttrace.agent.answer_schema import AgentSentence
from reporttrace.agent.context import AgentContext
from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.factory import STREAM_MODES, build_agent, new_checkpointer, run_config
from reporttrace.agent.middleware import ToolGateState
from reporttrace.agent.run_log import RunLogWriter
from reporttrace.agent.service import QuestionService
from reporttrace.domain import (
    AnswerEvent,
    ErrorEvent,
    QuestionEvent,
    QuestionRequest,
    Selection,
    StepEvent,
)
from reporttrace.storage.companies import CompanyStore
from tests.conftest import TEST_KEY
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.fake_index import FakePassageIndex
from tests.fakes.library import SampleLibrary
from tests.fakes.recording_model import (
    RecordingModel,
    answer_message,
    recording_model,
    tool_calls,
)
from tests.fakes.runtime import make_context


@dataclass
class AttemptRun:
    """What one attempt of the agent did."""

    model: RecordingModel
    state: ToolGateState
    context: AgentContext
    checkpointer: InMemorySaver
    thread_id: str
    chunks: list[tuple[str, Any]] = field(default_factory=list)
    error: BaseException | None = None

    def events(self) -> list[dict[str, Any]]:
        """The custom events of the tool gate, in order."""
        return [chunk for mode, chunk in self.chunks if mode == "custom"]

    def event_trace(self) -> list[tuple[str, str]]:
        """``(event type, call ID)`` for each custom event."""
        return [(event["type"], event["call_id"]) for event in self.events()]

    def updates(self, node: str) -> list[dict[str, Any]]:
        """The updates of one graph node, in order."""
        return [
            chunk[node]
            for mode, chunk in self.chunks
            if mode == "updates" and node in chunk and chunk[node] is not None
        ]

    def answer(self) -> Any:
        """The structured answer of the attempt's last model update, or ``None``."""
        found = None
        for update in self.updates("model"):
            found = update.get("structured_response", found)
        return found

    def messages(self) -> list[BaseMessage]:
        """The messages of the thread as the checkpointer holds them."""
        saved = self.checkpointer.get_tuple(run_config(self.thread_id))
        if saved is None:
            return []
        return list(saved.checkpoint["channel_values"].get("messages", []))


def run_attempt(
    library: SampleLibrary,
    items: Sequence[Any],
    *,
    run_limit: int = 10,
    state: ToolGateState | None = None,
    context: AgentContext | None = None,
    checkpointer: InMemorySaver | None = None,
    thread_id: str = "thread-1",
    message: HumanMessage | None = None,
    system_prompt: str = "You answer questions about annual reports.",
    catch: bool = False,
    prompt: Callable[[int], str] | None = None,
) -> AttemptRun:
    """Run one attempt and return what happened. With ``catch``, an exception of the
    stream is kept in ``error`` instead of being raised."""
    run = AttemptRun(
        model=recording_model(items),
        state=state or ToolGateState(),
        context=context or make_context(library),
        checkpointer=checkpointer or new_checkpointer(),
        thread_id=thread_id,
    )
    agent = build_agent(
        run.model,
        run.checkpointer,
        run_limit=run_limit,
        system_prompt=system_prompt,
        tool_lock=threading.Lock(),
        gate_state=run.state,
        prompt=prompt,
    )
    question = message or HumanMessage("What was revenue?", id="q-test")
    try:
        for mode, chunk in agent.stream(
            {"messages": [question]},
            config=run_config(thread_id),
            context=run.context,
            stream_mode=STREAM_MODES,
        ):
            run.chunks.append((mode, chunk))
    except Exception as error:
        if not catch:
            raise
        run.error = error
    return run


# --- The question service on a test library ----------------------------------------------

BASE_URL = "https://api.example.test"
SEC_STRING = "ReportTrace tests test@example.test"
BOTH_YEARS = Selection("AAPL", (2024, 2025))


class PausingStore:
    """Wraps a store. One call of the named method signals ``entered`` and waits for
    ``release``, so that a test can act while a tool call is open, without a sleep."""

    def __init__(self, inner: Any, method: str, pause_on: int = 1) -> None:
        self._inner = inner
        self._method = method
        self._pause_on = pause_on
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = 0

    def __getattr__(self, name: str) -> Any:
        target = getattr(self._inner, name)
        if name != self._method:
            return target

        def paused(*args: Any, **kwargs: Any) -> Any:
            self.calls += 1
            if self.calls == self._pause_on:
                self.entered.set()
                if not self.release.wait(timeout=20):
                    raise TimeoutError("the test did not release the tool call")
            return target(*args, **kwargs)

        return paused


class FailingStore:
    """Wraps a store. The named method raises the given error, from its nth call on."""

    def __init__(self, inner: Any, method: str, error: Exception, fail_from: int = 1) -> None:
        self._inner = inner
        self._method = method
        self._error = error
        self._fail_from = fail_from
        self.calls = 0

    def __getattr__(self, name: str) -> Any:
        target = getattr(self._inner, name)
        if name != self._method:
            return target

        def failing(*args: Any, **kwargs: Any) -> Any:
            self.calls += 1
            if self.calls >= self._fail_from:
                raise self._error
            return target(*args, **kwargs)

        return failing


def read_log(log_dir: Path) -> list[dict[str, Any]]:
    """Every line of the run log, in the order of the files and of the lines."""
    lines: list[dict[str, Any]] = []
    for path in sorted(log_dir.glob("runs-*.jsonl")):
        lines.extend(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())
    return lines


@dataclass
class ServiceKit:
    """A question service on a test library, with what a test wants to look at."""

    service: QuestionService
    model: RecordingModel
    registry: ConversationRegistry
    checkpointer: InMemorySaver
    log_dir: Path

    def ask(
        self,
        question: str = "What was revenue?",
        selection: Selection = BOTH_YEARS,
        conversation_id: str | None = None,
    ) -> list[QuestionEvent]:
        """Ask one question and return all its events."""
        return list(self.service.ask(QuestionRequest(question, selection, conversation_id)))

    def start(
        self,
        question: str = "What was revenue?",
        selection: Selection = BOTH_YEARS,
        conversation_id: str | None = None,
    ) -> Iterator[QuestionEvent]:
        """The iterator of one question, not yet read."""
        return self.service.ask(QuestionRequest(question, selection, conversation_id))

    def lines(self) -> list[dict[str, Any]]:
        return read_log(self.log_dir)

    def thread(self, conversation_id: str) -> list[BaseMessage]:
        """The messages of a conversation's thread; empty for an unknown conversation."""
        conversation = self.registry.get(conversation_id)
        if conversation is None:
            return []
        return self.thread_of(conversation.thread_id)

    def thread_of(self, thread_id: str) -> list[BaseMessage]:
        saved = self.checkpointer.get_tuple(run_config(thread_id))
        if saved is None:
            return []
        return list(saved.checkpoint["channel_values"].get("messages", []))

    def last(self) -> dict[str, Any]:
        """The newest line of the run log."""
        return self.lines()[-1]

    def message_ids(self, conversation_id: str) -> list[str]:
        return [str(message.id) for message in self.thread(conversation_id)]

    def evidence_ids(self, conversation_id: str) -> list[str]:
        """The IDs of everything in the evidence record of a conversation."""
        conversation = self.registry.get(conversation_id)
        assert conversation is not None
        evidence = conversation.evidence
        return [
            *(item.evidence_id for item in evidence.passages()),
            *(item.figure_id for item in evidence.figures()),
            *(item.calculation_id for item in evidence.calculations()),
        ]


def make_service(
    library: Any,
    items: Sequence[Any],
    tmp_path: Path,
    *,
    tool_call_limit: int = 10,
    index: Any = None,
    passages: Any = None,
    figures: Any = None,
    companies: Any = None,
) -> ServiceKit:
    """Build a service as U4 does, on a sample or custom library, with the recording fake
    model, a checkpointer in memory, and a run log in ``tmp_path``."""
    checkpointer = new_checkpointer()
    registry = ConversationRegistry(checkpointer)
    model = recording_model(items)
    log_dir = tmp_path / "logs"
    service = QuestionService(
        model,
        index or getattr(library, "index", None) or FakePassageIndex(),
        passages or library.passages,
        figures or library.figures,
        companies or getattr(library, "companies", None) or CompanyStore(library.connection),
        registry,
        RunLogWriter(log_dir, secrets=[TEST_KEY, BASE_URL, SEC_STRING]),
        checkpointer,
        model_name="fake-model",
        tool_call_limit=tool_call_limit,
    )
    return ServiceKit(service, model, registry, checkpointer, log_dir)


# --- Scripted tool calls, answers, and what the events say ---------------------------------

REV24, REV25 = "AAPL-FIG-REV-FY2024-R2024", "AAPL-FIG-REV-FY2025-R2025"
NETINC24, NETINC25 = "AAPL-FIG-NETINC-FY2024-R2024", "AAPL-FIG-NETINC-FY2025-R2025"
ONE_YEAR = Selection("AAPL", (2025,))


def _call(name: str, arguments: dict[str, Any], call_id: str | None) -> tuple[Any, ...]:
    return (name, arguments, call_id) if call_id else (name, arguments)


def lookup(line_item: str, year: int, call_id: str | None = None) -> tuple[Any, ...]:
    """A call of ``find_financial_data`` for ``tool_calls``."""
    return _call("find_financial_data", {"line_item": line_item, "fiscal_year": year}, call_id)


def search(query: str, year: int, call_id: str | None = None) -> tuple[Any, ...]:
    """A call of ``search_report`` for ``tool_calls``."""
    return _call("search_report", {"query": query, "fiscal_year": year}, call_id)


def read(section: str, year: int, call_id: str | None = None) -> tuple[Any, ...]:
    """A call of ``read_section`` for ``tool_calls``."""
    return _call("read_section", {"section": section, "fiscal_year": year}, call_id)


def calc(
    operation: str, operands: list[str], sources: list[str], call_id: str | None = None
) -> tuple[Any, ...]:
    """A call of ``calculate`` for ``tool_calls``."""
    arguments = {"operation": operation, "operands": operands, "operand_sources": sources}
    return _call("calculate", arguments, call_id)


def sentence(text: str, *citations: str, topic: str = "the figure") -> AgentSentence:
    return AgentSentence(text=text, citations=list(citations), topic=topic)


SUPPORTED = sentence("Revenue was $414.5 billion in FY2025.", REV25, topic="revenue")
UNSUPPORTED = sentence("Revenue grew 12.5% from FY2024.", REV25, topic="the growth of revenue")
GOOD = make_answer(answer=[SUPPORTED], figures=[make_figure("Revenue", REV25)])
BAD = make_answer(answer=[SUPPORTED, UNSUPPORTED])
OUTSIDE = make_answer("outside_reports")


def one_good_question() -> list[Any]:
    """The script of a question that looks up one figure and answers with it."""
    return [tool_calls(lookup("revenue", 2025)), answer_message(GOOD)]


def kinds(events: Sequence[QuestionEvent]) -> list[str]:
    """The kinds of the step events, in order."""
    return [event.step.kind.value for event in events if isinstance(event, StepEvent)]


def final(events: Sequence[QuestionEvent]) -> AnswerEvent | ErrorEvent:
    """The one final event: it is the last event, and no other event is final."""
    last = events[-1]
    assert isinstance(last, (AnswerEvent, ErrorEvent))
    assert all(isinstance(event, StepEvent) for event in events[:-1])
    return last


def answered(events: Sequence[QuestionEvent]) -> AnswerEvent:
    last = final(events)
    assert isinstance(last, AnswerEvent), last
    return last


def failed(events: Sequence[QuestionEvent], code: str) -> ErrorEvent:
    last = final(events)
    assert isinstance(last, ErrorEvent), last
    assert last.code == code, last
    return last
