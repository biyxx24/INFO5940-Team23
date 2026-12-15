"""Runtime helpers for calling the ``@tool`` wrappers in tests (U2)."""

from __future__ import annotations

from langchain.tools import ToolRuntime

from reporttrace.agent.context import AgentContext, EvidenceRecord
from reporttrace.domain import Selection
from tests.fakes.library import SampleLibrary


def make_context(library: SampleLibrary, years: list[int] | None = None) -> AgentContext:
    """An agent context on the sample library, with a fresh evidence record."""
    return AgentContext(
        selection=Selection("AAPL", years or [2024, 2025]),
        index=library.index,
        passages=library.passages,
        figures=library.figures,
        evidence=EvidenceRecord(),
    )


def make_runtime(context: AgentContext) -> ToolRuntime[AgentContext]:
    """The hidden ``runtime`` argument that LangChain gives a tool."""
    return ToolRuntime(
        state={},
        context=context,
        config={},
        stream_writer=lambda _chunk: None,
        tool_call_id="call-1",
        store=None,
    )
