"""The middleware of the agent (C7, U3).

Five middleware, in the order of BR-U3-12: the limit of LangChain, the answer at the limit,
the context window, the guard of the model call, and the tool gate. The first three hooks
that wrap a model call are listed from the outermost to the innermost, so the guard wraps
only the call of the model itself.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ToolCallLimitMiddleware
from langchain.agents.middleware.types import (
    AgentState,
    ExtendedModelResponse,
    ModelRequest,
    ModelResponse,
)
from langchain.agents.structured_output import StructuredOutputValidationError
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.errors import GraphBubbleUp
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command

from reporttrace.agent.context import AgentContext, EvidenceRecord
from reporttrace.agent.steps import (
    INVALID_ARGUMENTS,
    LIMIT_GUARD,
    REPEATED_CALL,
    UNKNOWN_TOOL,
    returned_ids,
    tool_finished,
    tool_refused,
    tool_started,
)
from reporttrace.tools.errors import LibraryFault, ToolError

QUESTION_LIMIT = 10
FULL_QUESTIONS = 2
QUESTION_ID_PREFIX = "q-"
RUN_COUNT_KEY = "run_tool_call_count"
ALL_TOOLS_KEY = "__all__"
LIMIT_MESSAGE = "Tool call limit exceeded. Do not make additional tool calls."
CALCULATE = "calculate"
# The arguments that hold IDs of the evidence record. They are compared exactly (BR-U3-98).
EXACT_ARGUMENTS = frozenset({"operand_sources"})
# After this many refused repeats in one attempt the tools are taken out (BR-U3-101).
REPEAT_STOP = 2
REPEATED_PASSAGE_TEXT = "(The text of this passage is in an earlier result above.)"

# Renders the system prompt of an attempt for a number of tool calls that are left.
PromptRenderer = Callable[[int], str]

_Middleware = AgentMiddleware[AgentState[Any], AgentContext, Any]
_ModelHandler = Callable[[ModelRequest[AgentContext]], ModelResponse[Any]]
_ModelResult = ModelResponse[Any] | AIMessage | ExtendedModelResponse[Any]
_ToolResult = ToolMessage | Command[Any]


# --- Exceptions ------------------------------------------------------------------------------


class ToolFailure(Exception):
    """A tool raised something that is not a ``ToolError`` (BR-U3-16, under RC-3)."""

    def __init__(self, tool_name: str, call_id: str, exception_type: str, message: str) -> None:
        super().__init__(f"{tool_name} failed with {exception_type}")
        self.tool_name = tool_name
        self.call_id = call_id
        self.exception_type = exception_type
        self.message = message


class ModelCallFailed(Exception):
    """The call of the model failed after the retries of the chat model (BR-U3-38)."""

    def __init__(self, exception_type: str, message: str) -> None:
        super().__init__(f"the model call failed with {exception_type}")
        self.exception_type = exception_type
        self.message = message


class QuestionStopped(Exception):
    """The gate ran nothing because the question was stopped (BR-U3-78, BR-U3-83)."""


# --- The state of the tool gate --------------------------------------------------------------


@dataclass(frozen=True)
class SeenCall:
    """What a call that reached the gate returned (BR-U3-69, BR-U3-87)."""

    returned_ids: tuple[str, ...] = ()
    error_code: str | None = None
    missing_sources: tuple[str, ...] = ()


def _never_closed() -> bool:
    return False


@dataclass
class ToolGateState:
    """The tool budget of one question, shared by the gates of both attempts (BR-U3-70)."""

    limit: int = QUESTION_LIMIT
    counted: int = 0
    seen: dict[str, SeenCall] = field(default_factory=dict)
    # The repeats that the gate refused, and whether the tools were taken out for them.
    repeats: int = 0
    repeat_stop: bool = False
    stop: bool = False
    started: float = field(default_factory=time.monotonic)
    closed: Callable[[], bool] = _never_closed

    def remaining(self) -> int:
        """The calls that may still be counted in this question."""
        return max(0, self.limit - self.counted)

    def stopped(self) -> bool:
        """True when no further tool may run for this question."""
        return self.stop or self.closed()

    def elapsed_ms(self) -> int:
        """Milliseconds since the question started."""
        return max(0, int((time.monotonic() - self.started) * 1000))


def call_key(name: str, arguments: Mapping[str, Any]) -> str:
    """The key under which a call is remembered: the tool and its arguments (BR-U3-69).

    Free text, such as the words of a search, is compared without regard to case and white
    space. An ID of the evidence record is compared exactly as it is written, because a
    corrected ID is another call than the wrong one (BR-U3-98).
    """
    key = {
        str(argument): value if str(argument) in EXACT_ARGUMENTS else _normalise(value)
        for argument, value in arguments.items()
    }
    return f"{name} {json.dumps(key, sort_keys=True, default=str)}"


def _normalise(value: Any) -> Any:
    if isinstance(value, str):
        return " ".join(value.split()).casefold()
    if isinstance(value, Mapping):
        return {str(key): _normalise(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalise(item) for item in value]
    return value


def repeated_call_message(earlier: SeenCall) -> str:
    """The error tool message of a refused repeat (BR-U3-69, BR-U3-101)."""
    if earlier.error_code is not None:
        return (
            f"{REPEATED_CALL}: This call was already made for this question and returned "
            f"{earlier.error_code}. Nothing it depends on has changed, and this repeat used "
            "one of your calls. Do not send it again: change the call, first retrieve the "
            "source it needs, or write the answer from the evidence you have."
        )
    ids = ", ".join(earlier.returned_ids) or "none"
    return (
        f"{REPEATED_CALL}: This call was already made for this question. Its result is above "
        f"(IDs: {ids}), and this repeat used one of your calls. Do not send it again: use "
        "that result, change the call, or write the answer."
    )


# --- Hooks that wrap a model call ------------------------------------------------------------


class AnswerAtLimitMiddleware(_Middleware):
    """Tells the model before every request how many calls are left, and takes the tools
    out of the request when it must answer (BR-U3-9, BR-U3-99, BR-U3-101).

    The strict answer schema stays bound, so without tools the next model message is the
    answer. The live check of 2026-12-15 confirmed that the provider accepts such a request
    (BR-U3-68).
    """

    def __init__(
        self,
        run_limit: int,
        state: ToolGateState | None = None,
        prompt: PromptRenderer | None = None,
    ) -> None:
        super().__init__()
        self.run_limit = run_limit
        self._state = state
        self._prompt = prompt
        self._repeats_before = state.repeats if state is not None else 0

    def wrap_model_call(
        self, request: ModelRequest[AgentContext], handler: _ModelHandler
    ) -> _ModelResult:
        counts = request.state.get(RUN_COUNT_KEY) or {}
        used = counts.get(ALL_TOOLS_KEY, 0) if isinstance(counts, Mapping) else 0
        state = self._state
        in_a_loop = state is not None and state.repeats - self._repeats_before >= REPEAT_STOP
        if state is not None and in_a_loop:
            state.repeat_stop = True
        no_tools = self.run_limit <= 0 or used > self.run_limit or in_a_loop
        if no_tools:
            request = request.override(tools=[])
        if self._prompt is not None:
            # The budget of the gate is the source: it also counts the refused repeats.
            left = state.remaining() if state is not None else max(0, self.run_limit - used)
            text = self._prompt(0 if no_tools else left)
            request = request.override(system_message=SystemMessage(content=text))
        return handler(request)


def earlier_result_text(tool: str, content: object) -> str:
    """The text that stands for an older tool result in a model request (BR-U3-50)."""
    ids = returned_ids(content)
    if not ids:
        return f"[Earlier result of {tool}: no evidence.]"
    return (
        f"[Earlier result of {tool}: {', '.join(ids)}. These IDs can still be cited. "
        "Call the tool again to read the text.]"
    )


def shorten_old_results(
    messages: list[AnyMessage], full_questions: int = FULL_QUESTIONS
) -> list[AnyMessage]:
    """Return the messages with the tool results of older questions shortened.

    The questions are the human messages whose ID starts with ``q-``. The results of the
    last ``full_questions`` questions stay as they are. The input list is not changed.
    """
    starts = [
        index
        for index, message in enumerate(messages)
        if isinstance(message, HumanMessage)
        and str(message.id or "").startswith(QUESTION_ID_PREFIX)
    ]
    if full_questions < 1 or len(starts) <= full_questions:
        return messages
    cutoff = starts[-full_questions]
    names = {
        call["id"]: call["name"]
        for message in messages[:cutoff]
        if isinstance(message, AIMessage)
        for call in message.tool_calls
    }
    shortened: list[AnyMessage] = []
    for index, message in enumerate(messages):
        if index < cutoff and isinstance(message, ToolMessage):
            tool = str(message.name or names.get(message.tool_call_id) or "a tool")
            text = earlier_result_text(tool, message.content)
            shortened.append(message.model_copy(update={"content": text}))
        else:
            shortened.append(message)
    return shortened


# The first line of a passage in a tool result (U2 ``format_passages``, BR-U2-20).
_PASSAGE_HEADING = re.compile(r"^\[([A-Za-z0-9]+(?:-[A-Za-z0-9]+)+)\] FY\d{4}, [^\n]*$", re.M)


def drop_repeated_passages(messages: list[AnyMessage]) -> list[AnyMessage]:
    """Return the messages with each passage written out once (BR-U3-102).

    When a later tool result holds a passage that an earlier result of the same request
    already gives in full, its text is replaced by one line; its heading with the evidence
    ID stays. The input list is not changed, and it is returned as it is when no passage
    is repeated.
    """
    seen: set[str] = set()
    result: list[AnyMessage] = []
    changed = False
    for message in messages:
        if (
            not isinstance(message, ToolMessage)
            or message.status == "error"
            or not isinstance(message.content, str)
        ):
            result.append(message)
            continue
        content = message.content
        headings = list(_PASSAGE_HEADING.finditer(content))
        parts = [content[: headings[0].start()]] if headings else [content]
        repeated = False
        for number, heading in enumerate(headings):
            end = headings[number + 1].start() if number + 1 < len(headings) else len(content)
            block = content[heading.start() : end]
            evidence_id = heading.group(1)
            if evidence_id in seen:
                gap = block[len(block.rstrip()) :]
                block = f"{heading.group(0)}\n{REPEATED_PASSAGE_TEXT}{gap}"
                repeated = True
            seen.add(evidence_id)
            parts.append(block)
        if repeated:
            changed = True
            result.append(message.model_copy(update={"content": "".join(parts)}))
        else:
            result.append(message)
    return result if changed else messages


class ContextWindowMiddleware(_Middleware):
    """Shortens older tool results and writes each passage out once, in the request only
    (BR-U3-50, BR-U3-102). It calls no model, and the thread and the evidence record stay
    complete."""

    def __init__(self, full_questions: int = FULL_QUESTIONS) -> None:
        super().__init__()
        self.full_questions = full_questions

    def wrap_model_call(
        self, request: ModelRequest[AgentContext], handler: _ModelHandler
    ) -> _ModelResult:
        messages = drop_repeated_passages(
            shorten_old_results(request.messages, self.full_questions)
        )
        if messages is not request.messages:
            request = request.override(messages=messages)
        return handler(request)


class ModelCallGuardMiddleware(_Middleware):
    """Turns a failure of the model call into ``ModelCallFailed``. An answer that cannot be
    read passes unchanged, because the service gives it a second attempt (BR-U3-34)."""

    def wrap_model_call(
        self, request: ModelRequest[AgentContext], handler: _ModelHandler
    ) -> _ModelResult:
        try:
            return handler(request)
        except (StructuredOutputValidationError, GraphBubbleUp):
            raise
        except Exception as error:
            raise ModelCallFailed(type(error).__name__, str(error)) from error


# --- The tool gate ---------------------------------------------------------------------------


def tool_failure(name: str, call_id: str, error: Exception) -> ToolFailure:
    """What an exception inside a tool becomes when it is not a ``ToolError``.

    This is the one place that holds the decision of RC-3 (BR-U3-16): such a failure ends
    the question with ``TOOL_FAILURE`` and never goes back to the model.
    """
    return ToolFailure(name, call_id, type(error).__name__, str(error))


def _ignore_event(_event: object) -> None:
    return None


class ToolGateMiddleware(_Middleware):
    """Wraps every tool call that passed the limit (BR-U3-13)."""

    def __init__(self, lock: threading.Lock, state: ToolGateState) -> None:
        super().__init__()
        self._lock = lock
        self._state = state

    def wrap_tool_call(
        self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], _ToolResult]
    ) -> _ToolResult:
        with self._lock:
            return self._gate(request, handler)

    def _gate(
        self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], _ToolResult]
    ) -> _ToolResult:
        state = self._state
        call = request.tool_call
        call_id = str(call.get("id") or "")
        name = str(call.get("name") or "")
        arguments = dict(call.get("args") or {})
        write = getattr(request.runtime, "stream_writer", None) or _ignore_event

        if state.stopped():
            raise QuestionStopped
        if state.counted >= state.limit:
            # The second guard of BR-U3-70: neither run nor counted.
            write(tool_refused(call_id, name, arguments, LIMIT_GUARD, state.elapsed_ms()))
            return _error_message(LIMIT_MESSAGE, call_id, name)
        state.counted += 1

        key = call_key(name, arguments)
        evidence = _evidence_of(request)
        earlier = state.seen.get(key)
        if earlier is not None and not _new_try_is_justified(name, earlier, evidence):
            state.repeats += 1
            write(tool_refused(call_id, name, arguments, REPEATED_CALL, state.elapsed_ms()))
            return _error_message(repeated_call_message(earlier), call_id, name)
        if request.tool is None:
            write(tool_refused(call_id, name, arguments, UNKNOWN_TOOL, state.elapsed_ms()))
            state.seen[key] = SeenCall(error_code=UNKNOWN_TOOL)
            return handler(request)

        missing = _missing_sources(name, arguments, evidence)
        started = state.elapsed_ms()
        write(tool_started(call_id, name, arguments, started))
        try:
            result = handler(request)
        except LibraryFault:
            raise
        except ToolError as error:
            text = f"{error.code}: {error.message}"
            state.seen[key] = SeenCall(error_code=error.code, missing_sources=missing)
            write(
                tool_finished(
                    call_id,
                    "error",
                    state.elapsed_ms() - started,
                    error_code=error.code,
                    error_message=text,
                )
            )
            return _error_message(text, call_id, name)
        except GraphBubbleUp:
            raise
        except Exception as error:
            raise tool_failure(name, call_id, error) from error

        duration = state.elapsed_ms() - started
        content = result.content if isinstance(result, ToolMessage) else ""
        if isinstance(result, ToolMessage) and result.status == "error":
            # LangChain's own message for arguments that do not fit the tool (BR-U3-14).
            state.seen[key] = SeenCall(error_code=INVALID_ARGUMENTS)
            write(
                tool_finished(
                    call_id,
                    "error",
                    duration,
                    error_code=INVALID_ARGUMENTS,
                    error_message=str(content),
                )
            )
            return result
        ids = returned_ids(content)
        state.seen[key] = SeenCall(returned_ids=tuple(ids))
        write(tool_finished(call_id, "ok", duration, returned=ids))
        return result


def _error_message(text: str, call_id: str, name: str) -> ToolMessage:
    return ToolMessage(content=text, tool_call_id=call_id, name=name, status="error")


def _evidence_of(request: ToolCallRequest) -> EvidenceRecord | None:
    context = getattr(request.runtime, "context", None)
    evidence = getattr(context, "evidence", None)
    return evidence if isinstance(evidence, EvidenceRecord) else None


def _missing_sources(
    name: str, arguments: Mapping[str, Any], evidence: EvidenceRecord | None
) -> tuple[str, ...]:
    """The sources of a calculation that are not in the evidence now (BR-U3-87)."""
    sources = arguments.get("operand_sources")
    if name != CALCULATE or evidence is None or not isinstance(sources, list):
        return ()
    return tuple(
        source for source in sources if isinstance(source, str) and not evidence.contains(source)
    )


def _new_try_is_justified(name: str, earlier: SeenCall, evidence: EvidenceRecord | None) -> bool:
    """True for a calculation that returned an error and has one of its missing sources in
    the evidence now. Every other identical call is an invalid repeat (BR-U3-69)."""
    if name != CALCULATE or earlier.error_code is None or evidence is None:
        return False
    return any(evidence.contains(source) for source in earlier.missing_sources)


def build_middleware(
    run_limit: int,
    tool_lock: threading.Lock,
    gate_state: ToolGateState,
    prompt: PromptRenderer | None = None,
) -> list[AgentMiddleware[Any, AgentContext, Any]]:
    """The five middleware of an attempt, in the order of BR-U3-12.

    ``prompt`` renders the system prompt for the calls that are left; with it the model is
    told the real number before every request (BR-U3-99).
    """
    return [
        ToolCallLimitMiddleware(run_limit=run_limit, exit_behavior="continue"),
        AnswerAtLimitMiddleware(run_limit, gate_state, prompt),
        ContextWindowMiddleware(),
        ModelCallGuardMiddleware(),
        ToolGateMiddleware(tool_lock, gate_state),
    ]
