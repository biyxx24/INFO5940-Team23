"""The middleware of the agent (UT-M1 to UT-M17)."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from langchain.agents.middleware import ToolCallLimitMiddleware
from langchain.agents.middleware.types import ModelRequest, ModelResponse
from langchain.agents.structured_output import StructuredOutputValidationError
from langchain.tools import ToolRuntime
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langgraph.prebuilt.tool_node import ToolCallRequest

from reporttrace.agent.context import AgentContext
from reporttrace.agent.middleware import (
    LIMIT_MESSAGE,
    REPEAT_STOP,
    REPEATED_PASSAGE_TEXT,
    AnswerAtLimitMiddleware,
    ContextWindowMiddleware,
    ModelCallFailed,
    ModelCallGuardMiddleware,
    QuestionStopped,
    ToolFailure,
    ToolGateMiddleware,
    ToolGateState,
    build_middleware,
    call_key,
    drop_repeated_passages,
)
from reporttrace.tools import ALL_TOOLS
from reporttrace.tools.errors import LibraryFault
from tests.fakes.answers import make_answer
from tests.fakes.library import SampleLibrary
from tests.fakes.question_service import AttemptRun, run_attempt
from tests.fakes.recording_model import answer_message, recording_model, text_message, tool_calls
from tests.fakes.runtime import make_context

TOOLS = {tool.name: tool for tool in ALL_TOOLS}
REV24, REV25 = "AAPL-FIG-REV-FY2024-R2024", "AAPL-FIG-REV-FY2025-R2025"
Handler = Callable[[ToolCallRequest], ToolMessage]


class Gate:
    """One tool gate with its state, its context, and the events it wrote."""

    def __init__(self, library: SampleLibrary, state: ToolGateState | None = None) -> None:
        self.context: AgentContext = make_context(library)
        self.state = state or ToolGateState()
        self.events: list[dict[str, Any]] = []
        self.ran: list[str] = []
        self.gate = ToolGateMiddleware(threading.Lock(), self.state)
        self._ids = 0

    def new_question(self) -> None:
        self.state = ToolGateState()
        self.gate = ToolGateMiddleware(threading.Lock(), self.state)

    def call(self, name: str, handler: Handler | None = None, **arguments: Any) -> ToolMessage:
        self._ids += 1
        call_id = f"c{self._ids}"
        runtime: ToolRuntime[AgentContext] = ToolRuntime(
            state={},
            context=self.context,
            config={},
            stream_writer=self.events.append,
            tool_call_id=call_id,
            store=None,
        )
        request = ToolCallRequest(
            tool_call={"name": name, "args": arguments, "id": call_id, "type": "tool_call"},
            tool=TOOLS.get(name),
            state={},
            runtime=runtime,
        )
        result = self.gate.wrap_tool_call(request, handler or self._execute)
        assert isinstance(result, ToolMessage)
        return result

    def _execute(self, request: ToolCallRequest) -> ToolMessage:
        call = request.tool_call
        self.ran.append(call["name"])
        text = request.tool.func(**call["args"], runtime=request.runtime)  # type: ignore[union-attr]
        return ToolMessage(content=text, tool_call_id=call["id"], name=call["name"])

    def kinds(self) -> list[str]:
        return [event["type"] for event in self.events]


def raising(error: Exception) -> Handler:
    def handler(_request: ToolCallRequest) -> ToolMessage:
        raise error

    return handler


# UT-M1 ---------------------------------------------------------------------------------


def test_tool_error_goes_back_to_the_model_as_code_and_message(library: SampleLibrary) -> None:
    gate = Gate(library)
    message = gate.call("search_report", query="revenue", fiscal_year=2023)

    assert message.status == "error" and message.tool_call_id == "c1"
    assert str(message.content).startswith(
        "YEAR_NOT_SELECTED: FY2023 is not one of the selected years."
    )
    started, finished = gate.events
    assert (started["type"], started["name"], started["call_id"]) == (
        "tool_started",
        "search_report",
        "c1",
    )
    assert started["arguments"] == {"query": "revenue", "fiscal_year": 2023}
    assert finished["type"] == "tool_finished" and finished["status"] == "error"
    assert finished["error_code"] == "YEAR_NOT_SELECTED" and finished["returned_ids"] == []
    assert finished["error_message"] == message.content and finished["duration_ms"] >= 0
    assert gate.state.counted == 1


def test_a_result_is_passed_on_with_its_ids(library: SampleLibrary) -> None:
    gate = Gate(library)
    message = gate.call("find_financial_data", line_item="revenue", fiscal_year=2025)
    assert message.status == "success" and REV25 in str(message.content)
    assert gate.kinds() == ["tool_started", "tool_finished"]
    assert gate.events[1]["status"] == "ok" and gate.events[1]["returned_ids"] == [REV25]
    assert gate.events[1]["error_code"] is None


def test_arguments_that_do_not_fit_are_reported_as_invalid_arguments(
    library: SampleLibrary,
) -> None:
    gate = Gate(library)
    langchain_error = ToolMessage(
        content="Error invoking tool 'search_report' with kwargs {} ...",
        tool_call_id="c1",
        name="search_report",
        status="error",
    )
    message = gate.call("search_report", handler=lambda _request: langchain_error)
    assert message is langchain_error
    assert gate.events[1]["status"] == "error"
    assert gate.events[1]["error_code"] == "INVALID_ARGUMENTS" and gate.state.counted == 1


# UT-M2 ---------------------------------------------------------------------------------


def test_library_fault_is_raised_again(library: SampleLibrary) -> None:
    gate = Gate(library)
    fault = LibraryFault("the index has no entries for FY2025", ["index empty"])
    with pytest.raises(LibraryFault) as caught:
        gate.call("search_report", handler=raising(fault), query="x", fiscal_year=2025)
    assert caught.value is fault
    assert gate.kinds() == ["tool_started"] and gate.state.counted == 1


# UT-M3 ---------------------------------------------------------------------------------


def test_another_exception_becomes_tool_failure(library: SampleLibrary) -> None:
    gate = Gate(library)
    original = sqlite3.OperationalError("disk I/O error at C:/secret/path")
    with pytest.raises(ToolFailure) as caught:
        gate.call("read_section", handler=raising(original), section="Item 7", fiscal_year=2025)
    failure = caught.value
    assert (failure.tool_name, failure.call_id, failure.exception_type) == (
        "read_section",
        "c1",
        "OperationalError",
    )
    assert failure.message == "disk I/O error at C:/secret/path"
    assert failure.__cause__ is original and "secret" not in str(failure)
    assert gate.kinds() == ["tool_started"] and gate.state.counted == 1


# UT-M6 ---------------------------------------------------------------------------------


def question(number: int, tool: str, result: str, status: str = "success") -> list[AnyMessage]:
    return [
        HumanMessage(f"question {number}", id=f"q-run{number}"),
        AIMessage(
            content="",
            id=f"ai-{number}",
            tool_calls=[{"name": tool, "args": {}, "id": f"t{number}", "type": "tool_call"}],
        ),
        ToolMessage(result, tool_call_id=f"t{number}", id=f"tool-{number}", status=status),
        AIMessage(content=f"Answer {number} [AAPL-FY2025-ITEM7-0000]", id=f"ans-run{number}"),
    ]


def sent_by(middleware: Any, messages: list[AnyMessage]) -> list[AnyMessage]:
    seen: list[ModelRequest[AgentContext]] = []

    def handler(request: ModelRequest[AgentContext]) -> ModelResponse[Any]:
        seen.append(request)
        return ModelResponse(result=[AIMessage(content="ok")])

    request: ModelRequest[AgentContext] = ModelRequest(
        model=recording_model([]), messages=messages, state={"messages": messages}
    )
    middleware.wrap_model_call(request, handler)
    return seen[0].messages


def test_older_tool_results_are_shortened_in_the_request_only() -> None:
    first = "[AAPL-FY2025-ITEM7-0012] FY2025, Item 7\ntext\n\n[AAPL-FY2025-ITEM7-0013] more text"
    messages = [
        *question(1, "search_report", first),
        *question(2, "read_section", "UNKNOWN_SECTION: no such section", "error"),
        *question(3, "find_financial_data", f"[{REV25}] Revenue, FY2025, 414530000000 USD"),
        *question(4, "search_report", "[AAPL-FY2024-ITEM7-0000] the current question"),
    ]
    before = [message.model_copy() for message in messages]

    sent = sent_by(ContextWindowMiddleware(), messages)

    assert sent[2].content == (
        "[Earlier result of search_report: AAPL-FY2025-ITEM7-0012, AAPL-FY2025-ITEM7-0013. "
        "These IDs can still be cited. Call the tool again to read the text.]"
    )
    assert sent[6].content == "[Earlier result of read_section: no evidence.]"
    assert sent[2].id == "tool-1" and sent[2].tool_call_id == "t1"
    # the previous and the current question are sent in full, like every question and answer
    assert sent[10].content == messages[10].content and sent[14].content == messages[14].content
    assert [m.content for m in sent if not isinstance(m, ToolMessage)] == [
        m.content for m in messages if not isinstance(m, ToolMessage)
    ]
    # the thread is not changed
    assert messages == before and len(sent) == len(messages)


def test_two_questions_are_sent_as_they_are() -> None:
    messages = [*question(1, "search_report", "[AAPL-FY2025-ITEM7-0012] a"), *question(2, "x", "b")]
    assert sent_by(ContextWindowMiddleware(), messages) is messages
    retry = [*messages, HumanMessage("please revise", id="retry-run2")]
    assert sent_by(ContextWindowMiddleware(), retry) is retry


# UT-M9 ---------------------------------------------------------------------------------


def test_a_repeated_call_is_refused_and_counts(library: SampleLibrary) -> None:
    gate = Gate(library)
    first = gate.call("find_financial_data", line_item="revenue", fiscal_year=2025)
    figures = [figure.figure_id for figure in gate.context.evidence.figures()]

    again = gate.call("find_financial_data", line_item="revenue", fiscal_year=2025)

    assert again.status == "error" and again.content == (
        "REPEATED_CALL: This call was already made for this question. Its result is above "
        f"(IDs: {REV25}), and this repeat used one of your calls. Do not send it again: use "
        "that result, change the call, or write the answer."
    )
    assert gate.ran == ["find_financial_data"] and gate.state.counted == 2
    assert [figure.figure_id for figure in gate.context.evidence.figures()] == figures
    assert gate.kinds() == ["tool_started", "tool_finished", "tool_refused"]
    refused = gate.events[2]
    assert (refused["code"], refused["name"], refused["call_id"]) == (
        "REPEATED_CALL",
        "find_financial_data",
        "c2",
    )
    assert refused["arguments"] == {"line_item": "revenue", "fiscal_year": 2025}
    assert first.status == "success"


def test_what_is_a_repeat_and_what_is_not(library: SampleLibrary) -> None:
    gate = Gate(library)
    gate.call("search_report", query="gross margin", fiscal_year=2025)
    # another year and another query are new calls
    assert gate.call("search_report", query="gross margin", fiscal_year=2024).status == "success"
    assert gate.call("search_report", query="net sales", fiscal_year=2025).status == "success"
    # case and white space do not make a call new
    changed = gate.call("search_report", query="  Gross   MARGIN ", fiscal_year=2025)
    assert changed.status == "error" and str(changed.content).startswith("REPEATED_CALL:")
    assert gate.ran == ["search_report"] * 3 and gate.state.counted == 4

    # a call that returned an error is refused as well, with the code it returned
    gate.call("read_section", section="Item 7", fiscal_year=2023)
    refused = gate.call("read_section", section="item 7", fiscal_year=2023)
    assert refused.content == (
        "REPEATED_CALL: This call was already made for this question and returned "
        "YEAR_NOT_SELECTED. Nothing it depends on has changed, and this repeat used one of "
        "your calls. Do not send it again: change the call, first retrieve the source it "
        "needs, or write the answer from the evidence you have."
    )

    # the same call is allowed again in the next question
    gate.new_question()
    assert gate.call("search_report", query="gross margin", fiscal_year=2025).status == "success"
    assert gate.state.counted == 1


def test_the_key_of_a_call_keeps_the_order_of_lists() -> None:
    one = call_key("calculate", {"operands": ["1", "2"], "operation": "ratio"})
    assert one == call_key("calculate", {"operation": " RATIO ", "operands": ["1", "2"]})
    assert one != call_key("calculate", {"operation": "ratio", "operands": ["2", "1"]})
    assert one != call_key("search_report", {"operation": "ratio", "operands": ["1", "2"]})


def test_a_failed_calculation_runs_again_once_its_source_is_there(
    library: SampleLibrary,
) -> None:
    """BR-U3-87: a justified new try."""
    gate = Gate(library)
    change = {
        "operation": "percent_change",
        "operands": ["391035000000", "414530000000"],
        "operand_sources": [REV24, REV25],
    }
    first = gate.call("calculate", **change)
    assert str(first.content).startswith(f"UNSUPPORTED_OPERAND: {REV24} is not in the evidence")

    # nothing was retrieved: the same call is an invalid repeat
    refused = gate.call("calculate", **change)
    assert "returned UNSUPPORTED_OPERAND" in str(refused.content)
    assert gate.ran == ["calculate"]

    # one missing source is retrieved: the calculation runs again (and still lacks the other)
    gate.call("find_financial_data", line_item="revenue", fiscal_year=2024)
    second = gate.call("calculate", **change)
    assert str(second.content).startswith(f"UNSUPPORTED_OPERAND: {REV25} is not in the evidence")
    assert gate.ran == ["calculate", "find_financial_data", "calculate"]
    # nothing new since: refused again
    assert str(gate.call("calculate", **change).content).startswith("REPEATED_CALL:")

    gate.call("find_financial_data", line_item="revenue", fiscal_year=2025)
    third = gate.call("calculate", **change)
    assert third.status == "success" and "CALC-001" in str(third.content)
    assert gate.events[-1]["returned_ids"][0] == "CALC-001"

    # a calculation that returned a result is never run twice
    last = gate.call("calculate", **change)
    assert str(last.content).startswith(
        "REPEATED_CALL: This call was already made for this question. Its result is above "
        "(IDs: CALC-001"
    )
    assert gate.ran.count("calculate") == 3 and gate.state.counted == 8
    assert len(gate.context.evidence.calculations()) == 1


# UT-M11 --------------------------------------------------------------------------------


def test_after_the_stop_flag_no_tool_runs(library: SampleLibrary) -> None:
    gate = Gate(library)
    gate.call("find_financial_data", line_item="revenue", fiscal_year=2025)
    gate.state.stop = True
    with pytest.raises(QuestionStopped):
        gate.call("find_financial_data", line_item="revenue", fiscal_year=2024)
    assert gate.ran == ["find_financial_data"] and gate.state.counted == 1
    assert gate.kinds() == ["tool_started", "tool_finished"]


def test_a_closed_conversation_stops_the_gate(library: SampleLibrary) -> None:
    closed = {"value": False}
    gate = Gate(library, ToolGateState(closed=lambda: closed["value"]))
    gate.call("find_financial_data", line_item="revenue", fiscal_year=2025)
    closed["value"] = True
    with pytest.raises(QuestionStopped):
        gate.call("search_report", query="net sales", fiscal_year=2025)
    assert gate.ran == ["find_financial_data"] and gate.state.counted == 1


# UT-M12 --------------------------------------------------------------------------------


def test_the_limit_guard_runs_nothing_and_counts_nothing(library: SampleLibrary) -> None:
    gate = Gate(library, ToolGateState(limit=1))
    gate.call("find_financial_data", line_item="revenue", fiscal_year=2025)

    blocked = gate.call("find_financial_data", line_item="revenue", fiscal_year=2024)

    assert blocked.status == "error" and blocked.content == LIMIT_MESSAGE
    assert gate.ran == ["find_financial_data"] and gate.state.counted == 1
    assert gate.state.remaining() == 0
    refused = gate.events[-1]
    assert (refused["type"], refused["code"]) == ("tool_refused", "LIMIT_GUARD")
    assert not gate.context.evidence.contains(REV24)


# The list of BR-U3-12 ------------------------------------------------------------------


def test_build_middleware_gives_the_five_in_order() -> None:
    state = ToolGateState()
    built = build_middleware(7, threading.Lock(), state)
    assert [type(item) for item in built] == [
        ToolCallLimitMiddleware,
        AnswerAtLimitMiddleware,
        ContextWindowMiddleware,
        ModelCallGuardMiddleware,
        ToolGateMiddleware,
    ]
    limit = built[0]
    assert isinstance(limit, ToolCallLimitMiddleware)
    assert (limit.run_limit, limit.thread_limit, limit.exit_behavior) == (7, None, "continue")


# --- Through the agent loop (Step 5) ---------------------------------------------------

FIGURE = "find_financial_data"


def lookup(line_item: str, year: int, call_id: str) -> tuple[str, dict[str, Any], str]:
    return (FIGURE, {"line_item": line_item, "fiscal_year": year}, call_id)


# UT-M4 ---------------------------------------------------------------------------------


def test_calls_of_one_message_run_one_at_a_time_in_order(library: SampleLibrary) -> None:
    run = run_attempt(
        library,
        [
            tool_calls(
                lookup("revenue", 2025, "a"),
                ("search_report", {"query": "net sales", "fiscal_year": 2024}, "b"),
                lookup("net_income", 2025, "c"),
            ),
            answer_message(make_answer()),
        ],
    )
    assert run.event_trace() == [
        ("tool_started", "a"),
        ("tool_finished", "a"),
        ("tool_started", "b"),
        ("tool_finished", "b"),
        ("tool_started", "c"),
        ("tool_finished", "c"),
    ]
    assert run.state.counted == 3
    starts = [event["at_ms"] for event in run.events() if event["type"] == "tool_started"]
    assert starts == sorted(starts)
    # every call has its result in the thread, in the order of the calls
    assert [m.tool_call_id for m in run.messages() if isinstance(m, ToolMessage)] == [
        "a",
        "b",
        "c",
    ]


# UT-M5 ---------------------------------------------------------------------------------


def test_no_tools_at_limit_zero_and_the_schema_stays_bound(library: SampleLibrary) -> None:
    run = run_attempt(
        library,
        [tool_calls(lookup("revenue", 2025, "a")), answer_message(make_answer())],
        run_limit=0,
    )
    # both model calls have no tools; the scripted call is blocked and never reaches the gate
    assert [call.tools for call in run.model.calls] == [[], []]
    assert all(
        call.strict is True and call.schema_name == "AgentAnswer" for call in run.model.calls
    )
    assert run.events() == [] and run.state.counted == 0
    (limit_update,) = run.updates("ToolCallLimitMiddleware.after_model")
    assert [str(m.content) for m in limit_update["messages"]] == [LIMIT_MESSAGE]
    assert run.answer() is not None


def test_no_tools_after_a_blocked_call(library: SampleLibrary) -> None:
    run = run_attempt(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a"), lookup("revenue", 2024, "b")),
            answer_message(make_answer()),
        ],
        run_limit=1,
    )
    first, second = run.model.calls
    assert len(first.tools) == 4 and second.tools == []
    assert (second.strict, second.schema_name) == (True, "AgentAnswer")
    # the first call of the message ran, and the later one was blocked
    assert run.event_trace() == [("tool_started", "a"), ("tool_finished", "a")]
    assert run.state.counted == 1 and not run.context.evidence.contains(REV24)
    blocked = [m for m in run.messages() if isinstance(m, ToolMessage) and m.tool_call_id == "b"]
    assert [str(m.content) for m in blocked] == [LIMIT_MESSAGE]


def test_tools_stay_while_calls_are_left(library: SampleLibrary) -> None:
    run = run_attempt(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a")),
            tool_calls(lookup("revenue", 2024, "b")),
            answer_message(make_answer()),
        ],
        run_limit=2,
    )
    # exactly at the limit, with nothing blocked, the tools are still bound
    assert [len(call.tools) for call in run.model.calls] == [4, 4, 4]
    assert run.state.counted == 2


# UT-M7 ---------------------------------------------------------------------------------


def test_the_guard_turns_a_model_failure_into_model_call_failed(library: SampleLibrary) -> None:
    run = run_attempt(library, [RuntimeError("provider down, key sk-abc")], catch=True)
    assert isinstance(run.error, ModelCallFailed)
    assert run.error.exception_type == "RuntimeError"
    assert run.error.message == "provider down, key sk-abc" and "sk-abc" not in str(run.error)


def test_the_guard_lets_an_unreadable_answer_through(library: SampleLibrary) -> None:
    run = run_attempt(library, [text_message("this is not JSON")], catch=True)
    assert isinstance(run.error, StructuredOutputValidationError)
    assert run.error.ai_message.content == "this is not JSON"


@pytest.mark.parametrize("broken", [AnswerAtLimitMiddleware, ContextWindowMiddleware])
def test_the_guard_is_the_innermost_hook(
    library: SampleLibrary, monkeypatch: pytest.MonkeyPatch, broken: type
) -> None:
    def defect(self: object, request: object, handler: object) -> None:
        raise ValueError("a defect in a middleware")

    monkeypatch.setattr(broken, "wrap_model_call", defect)
    run = run_attempt(library, [answer_message(make_answer())], catch=True)
    assert isinstance(run.error, ValueError) and not isinstance(run.error, ModelCallFailed)
    assert run.model.calls == []


# UT-M10 --------------------------------------------------------------------------------


def test_a_tool_name_that_does_not_exist(library: SampleLibrary) -> None:
    run = run_attempt(
        library,
        [
            tool_calls(("lookup_price", {"ticker": "AAPL"}, "a"), lookup("revenue", 2025, "b")),
            answer_message(make_answer()),
        ],
    )
    refused, *_ = run.events()
    assert (refused["type"], refused["code"], refused["name"]) == (
        "tool_refused",
        "UNKNOWN_TOOL",
        "lookup_price",
    )
    (message,) = [m for m in run.messages() if isinstance(m, ToolMessage) and m.tool_call_id == "a"]
    assert message.status == "error"
    assert str(message.content).startswith("Error: lookup_price is not a valid tool, try one of [")
    # it counts, and the call after it still runs
    assert run.state.counted == 2 and run.context.evidence.contains(REV25)
    assert run.event_trace()[1:] == [("tool_started", "b"), ("tool_finished", "b")]


# UT-M8 ---------------------------------------------------------------------------------

_POOL: list[tuple[str, dict[str, Any]]] = [
    (FIGURE, {"line_item": "revenue", "fiscal_year": 2025}),
    (FIGURE, {"line_item": "revenue", "fiscal_year": 2024}),
    (FIGURE, {"line_item": "net_income", "fiscal_year": 2025}),
    ("search_report", {"query": "net sales", "fiscal_year": 2025}),
    ("search_report", {"query": "Net  Sales", "fiscal_year": 2025}),
    ("search_report", {"query": "gross margin", "fiscal_year": 2024}),
    ("read_section", {"section": "Item 7", "fiscal_year": 2025}),
    # calls that return an error to the model
    ("search_report", {"query": "net sales", "fiscal_year": 2023}),
    (FIGURE, {"line_item": "ebitda", "fiscal_year": 2025}),
    ("search_report", {"query": "net sales"}),
    (
        "calculate",
        {
            "operation": "percent_change",
            "operands": ["391035000000", "414530000000"],
            "operand_sources": [REV24, REV25],
        },
    ),
    # a tool name that does not exist
    ("lookup_price", {"ticker": "AAPL"}),
]
_BATCHES = st.lists(st.lists(st.sampled_from(_POOL), min_size=1, max_size=6), max_size=5)


def scripted(batches: list[list[tuple[str, dict[str, Any]]]], prefix: str) -> list[AIMessage]:
    messages = []
    for number, batch in enumerate(batches):
        calls = [
            (name, args, f"{prefix}{number}-{place}") for place, (name, args) in enumerate(batch)
        ]
        messages.append(tool_calls(*calls))
    return [*messages, answer_message(make_answer())]


def started(run: AttemptRun) -> int:
    return sum(1 for event in run.events() if event["type"] == "tool_started")


def check_budget_over_two_attempts(
    library: SampleLibrary,
    first: list[list[tuple[str, dict[str, Any]]]],
    second: list[list[tuple[str, dict[str, Any]]]],
) -> None:
    state = ToolGateState()
    one = run_attempt(library, scripted(first, "a"), run_limit=10, state=state)
    asked_one = sum(len(batch) for batch in first)
    counted_one = state.counted
    assert counted_one == min(10, asked_one)

    limit_two = 10 - counted_one
    two = run_attempt(
        library,
        scripted(second, "b"),
        run_limit=limit_two,
        state=state,
        context=one.context,
        checkpointer=one.checkpointer,
        message=HumanMessage("Please revise the answer.", id="retry-test"),
    )
    asked_two = sum(len(batch) for batch in second)
    # the limit of the second attempt is 10 minus the calls counted in the first
    assert state.counted - counted_one == min(limit_two, asked_two)
    assert state.counted <= 10 and started(one) + started(two) <= state.counted
    refusals = [event["code"] for run in (one, two) for event in run.events() if "code" in event]
    assert "LIMIT_GUARD" not in refusals
    if limit_two == 0:
        assert all(call.tools == [] for call in two.model.calls) and two.events() == []
    # every call that was asked for has exactly one result in the thread
    asked_ids = [
        call["id"] for m in two.messages() if isinstance(m, AIMessage) for call in m.tool_calls
    ]
    answered = [m.tool_call_id for m in two.messages() if isinstance(m, ToolMessage)]
    assert sorted(asked_ids) == sorted(answered) and len(asked_ids) == asked_one + asked_two
    assert one.answer() is not None and two.answer() is not None


@settings(deadline=None)
@given(first=_BATCHES, second=_BATCHES)
def test_at_most_ten_calls_over_two_attempts(
    library: SampleLibrary,
    first: list[list[tuple[str, dict[str, Any]]]],
    second: list[list[tuple[str, dict[str, Any]]]],
) -> None:
    check_budget_over_two_attempts(library, first, second)


def test_budget_edges_as_fixed_cases(library: SampleLibrary) -> None:
    """The edges of Section 6 of the logic model, kept beside the property."""
    one, repeat = _POOL[0], _POOL[0]
    seven = [[_POOL[i]] for i in range(7)]
    # exactly 10, then nothing left; a batch of 5 with 3 left; a repeat as the 10th call
    check_budget_over_two_attempts(library, [[_POOL[i] for i in range(5)]] * 2, [[one]])
    check_budget_over_two_attempts(library, seven, [[_POOL[i] for i in range(7, 12)]])
    check_budget_over_two_attempts(library, [*seven, [one], [repeat], [repeat], [one]], [])
    check_budget_over_two_attempts(library, [], [[_POOL[i] for i in range(6)]] * 2)


# --- Change request UC-7 -----------------------------------------------------------------

# UT-M13: an ID of the evidence is compared exactly (BR-U3-98) ------------------------------


def test_the_key_of_a_call_keeps_an_evidence_id_as_it_is_written() -> None:
    ratio = {"operation": "ratio", "operands": ["1", "2"], "operand_sources": [REV24, REV25]}
    lower = {**ratio, "operand_sources": [REV24.lower(), REV25]}
    spaced = {**ratio, "operand_sources": [f" {REV24}", REV25]}
    assert call_key("calculate", lower) != call_key("calculate", ratio)
    assert call_key("calculate", spaced) != call_key("calculate", ratio)
    # free text is still compared without regard to case and white space
    assert call_key("calculate", {**ratio, "operation": " RATIO "}) == call_key("calculate", ratio)
    assert call_key("search_report", {"query": " Gross  MARGIN", "fiscal_year": 2025}) == call_key(
        "search_report", {"query": "gross margin", "fiscal_year": 2025}
    )
    assert call_key("read_section", {"section": "item 8", "fiscal_year": 2025}) == call_key(
        "read_section", {"section": "Item 8", "fiscal_year": 2025}
    )


def test_a_calculation_with_a_corrected_evidence_id_runs_and_succeeds(
    library: SampleLibrary,
) -> None:
    """The regression of UC-7: a wrong ID in lower case, then the ID as the tool returned it."""
    gate = Gate(library)
    gate.call("find_financial_data", line_item="revenue", fiscal_year=2024)
    gate.call("find_financial_data", line_item="revenue", fiscal_year=2025)
    change = {"operation": "percent_change", "operands": ["391035000000", "414530000000"]}

    wrong = gate.call("calculate", **change, operand_sources=[REV24.lower(), REV25])
    assert wrong.status == "error"
    assert str(wrong.content).startswith(
        f"UNSUPPORTED_OPERAND: {REV24.lower()} is not in the evidence"
    )

    corrected = gate.call("calculate", **change, operand_sources=[REV24, REV25])
    assert corrected.status == "success" and "CALC-001" in str(corrected.content)
    assert "REPEATED_CALL" not in str(corrected.content)
    # both calculations ran, nothing was refused as a repeat, and each call was counted once
    assert gate.ran == ["find_financial_data", "find_financial_data", "calculate", "calculate"]
    assert gate.state.repeats == 0 and gate.state.counted == 4
    assert gate.events[-1]["type"] == "tool_finished" and gate.events[-1]["status"] == "ok"
    # the wrong call sent once more is still a repeat
    again = gate.call("calculate", **change, operand_sources=[REV24.lower(), REV25])
    assert str(again.content).startswith("REPEATED_CALL:") and gate.state.repeats == 1


# UT-M14: the calls that are left, before every model request (BR-U3-99) --------------------


def budget_prompt(calls: int) -> str:
    return f"Calls left: {calls}."


def blocked_updates(run: AttemptRun) -> list[dict[str, Any]]:
    """The updates of the limit of LangChain that block a call."""
    updates = run.updates("ToolCallLimitMiddleware.after_model")
    return [update for update in updates if update.get("messages")]


def system_texts(run: AttemptRun) -> list[str]:
    return [str(call.messages[0].content) for call in run.model.calls]


def test_the_budget_in_the_prompt_goes_from_two_to_one_to_none(library: SampleLibrary) -> None:
    run = run_attempt(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a")),
            tool_calls(lookup("revenue", 2024, "b")),
            answer_message(make_answer()),
        ],
        run_limit=2,
        state=ToolGateState(limit=2),
        prompt=budget_prompt,
    )
    assert system_texts(run) == ["Calls left: 2.", "Calls left: 1.", "Calls left: 0."]
    # the budget is used up, but no call was blocked: the tools stay bound, and the model
    # answers because the prompt tells it that no call is left (BR-U3-9)
    assert [len(call.tools) for call in run.model.calls] == [4, 4, 4]
    assert blocked_updates(run) == []
    assert run.state.counted == 2 and run.state.remaining() == 0
    assert run.answer() is not None


def test_a_call_at_no_budget_is_blocked_and_the_next_request_has_no_tools(
    library: SampleLibrary,
) -> None:
    run = run_attempt(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a")),
            tool_calls(lookup("revenue", 2024, "b")),
            answer_message(make_answer()),
        ],
        run_limit=1,
        state=ToolGateState(limit=1),
        prompt=budget_prompt,
    )
    assert system_texts(run) == ["Calls left: 1.", "Calls left: 0.", "Calls left: 0."]
    # used up after the first call; blocked only by the second: then the tools are taken out
    assert [len(call.tools) for call in run.model.calls] == [4, 4, 0]
    (limit_update,) = blocked_updates(run)
    assert [str(m.content) for m in limit_update["messages"]] == [LIMIT_MESSAGE]
    assert run.event_trace() == [("tool_started", "a"), ("tool_finished", "a")]


def test_the_budget_counts_a_refused_repeat_and_is_shared_by_two_attempts(
    library: SampleLibrary,
) -> None:
    state = ToolGateState(limit=4)
    first = run_attempt(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a")),
            tool_calls(lookup("revenue", 2025, "b")),  # a repeat: refused, and counted
            answer_message(make_answer()),
        ],
        run_limit=4,
        state=state,
        prompt=budget_prompt,
    )
    assert system_texts(first) == ["Calls left: 4.", "Calls left: 3.", "Calls left: 2."]
    second = run_attempt(
        library,
        [tool_calls(lookup("revenue", 2024, "c")), answer_message(make_answer())],
        run_limit=state.remaining(),
        state=state,
        context=first.context,
        checkpointer=first.checkpointer,
        message=HumanMessage("please revise", id="retry-test"),
        prompt=budget_prompt,
    )
    assert system_texts(second) == ["Calls left: 2.", "Calls left: 1."]
    assert state.counted == 3


def test_without_a_renderer_the_system_prompt_is_not_changed(library: SampleLibrary) -> None:
    run = run_attempt(library, [answer_message(make_answer())], system_prompt="The fixed text.")
    assert system_texts(run) == ["The fixed text."]
    # the middleware works without the state of the gate, as before
    sent: list[ModelRequest[AgentContext]] = []

    def handler(request: ModelRequest[AgentContext]) -> ModelResponse[Any]:
        sent.append(request)
        return ModelResponse(result=[AIMessage(content="ok")])

    request: ModelRequest[AgentContext] = ModelRequest(
        model=recording_model([]),
        messages=[],
        tools=list(ALL_TOOLS),
        state={"messages": [], "run_tool_call_count": {"__all__": 1}},
    )
    AnswerAtLimitMiddleware(3, prompt=budget_prompt).wrap_model_call(request, handler)
    assert str(sent[0].system_message.content) == "Calls left: 2." and len(sent[0].tools) == 4  # type: ignore[union-attr]


# UT-M15: the tools are taken out after two refused repeats (BR-U3-101) ---------------------


def test_after_two_refused_repeats_the_model_must_answer(library: SampleLibrary) -> None:
    assert REPEAT_STOP == 2
    state = ToolGateState()
    run = run_attempt(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a")),
            tool_calls(lookup("revenue", 2025, "b")),
            tool_calls(lookup("revenue", 2025, "c")),
            answer_message(make_answer()),
        ],
        state=state,
        prompt=budget_prompt,
    )
    # one repeat changes nothing; after the second, no tools are bound and no call is offered
    assert [len(call.tools) for call in run.model.calls] == [4, 4, 4, 0]
    assert system_texts(run) == [
        "Calls left: 10.",
        "Calls left: 9.",
        "Calls left: 8.",
        "Calls left: 0.",
    ]
    assert state.repeats == 2 and state.repeat_stop and state.counted == 3
    assert run.model.calls[3].schema_name == "AgentAnswer" and run.answer() is not None
    # it is not the limit: no call was blocked
    assert blocked_updates(run) == []

    # the next attempt of the question starts with its tools again
    second = run_attempt(
        library,
        [tool_calls(lookup("revenue", 2024, "d")), answer_message(make_answer())],
        run_limit=state.remaining(),
        state=state,
        context=run.context,
        checkpointer=run.checkpointer,
        message=HumanMessage("please revise", id="retry-test"),
        prompt=budget_prompt,
    )
    assert [len(call.tools) for call in second.model.calls] == [4, 4]
    assert system_texts(second) == ["Calls left: 7.", "Calls left: 6."]


# UT-M16: each passage is written out once in a request (BR-U3-102) -------------------------

P12 = "[AAPL-FY2025-ITEM7-0012] FY2025, Item 7 (Management's Discussion)\nNet sales rose.\n\nMore."
P13 = "[AAPL-FY2025-ITEM7-0013] FY2025, Item 7\nGross margin fell."
P14 = "[AAPL-FY2025-ITEM8-0014] FY2025, Item 8, Note 2\nRevenue is recognized at delivery."


def test_a_passage_that_an_earlier_result_gives_is_written_out_once() -> None:
    messages = [
        *question(1, "read_section", f"{P12}\n\n{P13}"),
        *question(2, "search_report", f"{P13}\n\n{P14}\n\n{P12}"),
    ]
    before = [message.model_copy() for message in messages]

    sent = drop_repeated_passages(messages)

    assert sent[2].content == messages[2].content
    assert sent[6].content == (
        "[AAPL-FY2025-ITEM7-0013] FY2025, Item 7\n"
        f"{REPEATED_PASSAGE_TEXT}\n\n"
        f"{P14}\n\n"
        "[AAPL-FY2025-ITEM7-0012] FY2025, Item 7 (Management's Discussion)\n"
        f"{REPEATED_PASSAGE_TEXT}"
    )
    # every ID is still in the request, each text once, and the thread is not changed
    for evidence_id in ("ITEM7-0012", "ITEM7-0013", "ITEM8-0014"):
        assert f"[AAPL-FY2025-{evidence_id}]" in str(sent[6].content)
    assert sum(str(m.content).count("Gross margin fell.") for m in sent) == 1
    assert messages == before and sent[6].id == "tool-2" and sent[6].tool_call_id == "t2"
    assert sent_by(ContextWindowMiddleware(), messages)[6].content == sent[6].content


def test_results_without_a_repeated_passage_are_sent_as_they_are() -> None:
    figures = f"[{REV25}] Revenue, FY2025 (period 2024-09-29 to 2025-09-27), 414530000000 USD"
    messages = [
        *question(1, "search_report", f"{P12}\n\n{P13}"),
        *question(2, "find_financial_data", figures),
        *question(3, "find_financial_data", figures),
        *question(4, "search_report", f"NO_RESULTS: nothing found\n\n{P12}", "error"),
        *question(5, "search_report", P14),
    ]
    assert drop_repeated_passages(messages) is messages


def test_a_passage_of_a_shortened_older_result_is_written_out_again() -> None:
    messages = [
        *question(1, "search_report", P12),
        *question(2, "search_report", P13),
        *question(3, "search_report", P14),
        *question(4, "read_section", f"{P12}\n\n{P14}"),
    ]
    sent = sent_by(ContextWindowMiddleware(), messages)
    # the result of question 1 is shortened to its IDs, so its passage is given in full again;
    # the passage of question 3 is still in the request and is not repeated
    assert str(sent[2].content).startswith(
        "[Earlier result of search_report: AAPL-FY2025-ITEM7-0012"
    )
    assert sent[14].content == (
        f"{P12}\n\n[AAPL-FY2025-ITEM8-0014] FY2025, Item 8, Note 2\n{REPEATED_PASSAGE_TEXT}"
    )


# UT-M17 --------------------------------------------------------------------------------


def test_build_middleware_passes_the_state_and_the_renderer_to_the_answer_at_limit() -> None:
    state = ToolGateState(limit=5)
    built = build_middleware(5, threading.Lock(), state, budget_prompt)
    at_limit = built[1]
    assert isinstance(at_limit, AnswerAtLimitMiddleware)
    assert at_limit._state is state and at_limit._prompt is budget_prompt
