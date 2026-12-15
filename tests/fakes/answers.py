"""Short ways to build an agent answer in tests (U2).

Every field of the answer schema is required, as a provider that enforces the schema would
return it. These helpers fill the parts that a test does not care about with empty lists.
"""

from __future__ import annotations

from typing import Literal

from reporttrace.agent.answer_schema import (
    AgentAnswer,
    AgentComparisonRow,
    AgentFigure,
    AgentGap,
    AgentQuote,
    AgentSentence,
)

Scope = Literal["answered", "outside_reports", "other_company"]


def make_answer(
    scope: Scope = "answered",
    *,
    answer: list[AgentSentence] | None = None,
    figures: list[AgentFigure] | None = None,
    quotes: list[AgentQuote] | None = None,
    comparison: list[AgentComparisonRow] | None = None,
    not_found: list[AgentGap] | None = None,
    suggestions: list[str] | None = None,
) -> AgentAnswer:
    """Return a complete answer; parts that are not given are empty."""
    return AgentAnswer(
        scope=scope,
        answer=answer or [],
        figures=figures or [],
        quotes=quotes or [],
        comparison=comparison or [],
        not_found=not_found or [],
        suggestions=suggestions or [],
    )


def make_figure(label: str, source_id: str, quoted_text: str | None = None) -> AgentFigure:
    """Return a figure row of the agent; ``quoted_text`` is ``None`` unless it is a quote."""
    return AgentFigure(label=label, source_id=source_id, quoted_text=quoted_text)
