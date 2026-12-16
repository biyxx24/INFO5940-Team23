"""A scripted chat model that records what it is bound with and what it is sent (U3 tests).

It answers on the same path as production: the final message is plain text that holds the
JSON of an ``AgentAnswer``, and the agent binds the strict answer schema (BR-U3-2).
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import Field

from reporttrace.agent.answer_schema import AgentAnswer
from tests.fakes.fake_model import FakeToolCallingModel

_call_numbers = itertools.count(1)


@dataclass
class ModelCall:
    """What the model was bound with and sent in one call."""

    tools: list[str]
    strict: bool | None
    schema_name: str | None
    messages: list[BaseMessage]


def _tool_name(tool: Any) -> str:
    if isinstance(tool, BaseTool):
        return tool.name
    if isinstance(tool, dict):
        return str(tool.get("function", {}).get("name") or tool.get("name") or "")
    return str(getattr(tool, "__name__", tool))


class RecordingModel(FakeToolCallingModel):
    """Answers with its scripted items in order and records every call.

    An item is a model message, an exception (raised when its turn comes), or a function
    without arguments that returns a message (so that a test can hold a call open).
    """

    items: list[Any] = Field(default_factory=list)
    calls: list[ModelCall] = Field(default_factory=list)
    bound_tools: list[str] = Field(default_factory=list)
    bound_format: dict[str, Any] = Field(default_factory=dict)
    overrun: bool = False

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        self.bound_tools = [_tool_name(tool) for tool in tools]
        self.bound_format = dict(kwargs.get("response_format") or {})
        return self  # type: ignore[return-value]

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        number = len(self.calls) + 1
        schema = self.bound_format.get("json_schema", {})
        self.calls.append(
            ModelCall(
                tools=list(self.bound_tools),
                strict=schema.get("strict"),
                schema_name=schema.get("name"),
                messages=list(messages),
            )
        )
        if number > len(self.items):
            self.overrun = True
            raise AssertionError(
                f"The script has {len(self.items)} items; model call {number} has none."
            )
        item = self.items[number - 1]
        if isinstance(item, BaseException):
            raise item
        message = item() if callable(item) else item
        return ChatResult(generations=[ChatGeneration(message=message)])


def recording_model(items: Sequence[Any]) -> RecordingModel:
    """Return a recording model with the given script."""
    return RecordingModel(messages=iter([]), items=list(items))


def tool_calls(*calls: tuple[Any, ...]) -> AIMessage:
    """A model message that asks for tools: ``(name, arguments)`` or ``(name, arguments, id)``."""
    requested = []
    for call in calls:
        name, arguments = call[0], call[1]
        call_id = call[2] if len(call) > 2 else f"call-{next(_call_numbers)}"
        requested.append({"name": name, "args": arguments, "id": call_id, "type": "tool_call"})
    return AIMessage(content="", tool_calls=requested)


def answer_message(answer: AgentAnswer, *, tokens: tuple[int, int] | None = None) -> AIMessage:
    """The final message of an attempt: text that holds the JSON of the answer."""
    if tokens is None:
        return AIMessage(content=answer.model_dump_json())
    usage = {
        "input_tokens": tokens[0],
        "output_tokens": tokens[1],
        "total_tokens": tokens[0] + tokens[1],
    }
    return AIMessage(content=answer.model_dump_json(), usage_metadata=usage)  # type: ignore[arg-type]


def text_message(text: str) -> AIMessage:
    """A final message that is not a valid answer."""
    return AIMessage(content=text)
