"""A scripted chat model that supports tool calling (BR-U0-25)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import Any

from langchain_core.language_models import LanguageModelInput
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool


class FakeToolCallingModel(GenericFakeChatModel):
    """Returns its scripted messages in order; ``bind_tools`` returns the model itself."""

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        return self  # type: ignore[return-value]


def scripted_model(messages: list[BaseMessage]) -> FakeToolCallingModel:
    """Return a fake model that answers with the given messages, one per call."""
    stream: Iterator[BaseMessage] = iter(messages)
    return FakeToolCallingModel(messages=stream)
