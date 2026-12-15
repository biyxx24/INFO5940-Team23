"""``search_report``: find passages by meaning in one selected year (BR-U2-6 to BR-U2-8)."""

from __future__ import annotations

from langchain.tools import ToolRuntime, tool

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Passage, Selection
from reporttrace.storage.vectors import PassageIndex
from reporttrace.tools._common import require_selected_year
from reporttrace.tools.errors import ToolError
from reporttrace.tools.formatting import format_passages

TOP_K = 5
MAX_QUERY_LENGTH = 300


def find_passages(
    query: str, fiscal_year: int, selection: Selection, index: PassageIndex, top_k: int = TOP_K
) -> list[Passage]:
    """Return the top passages of one selected year of the selected company."""
    require_selected_year(fiscal_year, selection)
    query = query.strip()
    if not 1 <= len(query) <= MAX_QUERY_LENGTH:
        raise ToolError("EMPTY_QUERY", f"The query must have 1 to {MAX_QUERY_LENGTH} characters.")
    found = index.search(query=query, ticker=selection.ticker, fiscal_year=fiscal_year, top_k=top_k)
    return [p for p in found if p.ticker == selection.ticker and p.fiscal_year == fiscal_year]


@tool
def search_report(query: str, fiscal_year: int, runtime: ToolRuntime[AgentContext]) -> str:
    """Search one fiscal year of the selected company's annual report by meaning.

    Returns up to 5 passages, each with its evidence ID. Call it once for each fiscal year you
    need; search again with other words if the passages do not answer the question.

    Args:
        query: What to look for, in plain English.
        fiscal_year: One of the fiscal years that the user selected.
    """
    context = runtime.context
    passages = find_passages(query, fiscal_year, context.selection, context.index)
    if not passages:
        return f"No passages found in the FY{fiscal_year} report for '{query.strip()}'."
    context.evidence.add_passages(passages)
    titles = dict(context.passages.list_section_titles(context.selection.ticker, fiscal_year))
    return format_passages(passages, titles)
