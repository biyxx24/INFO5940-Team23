"""``search_report``: find passages by meaning in one selected year (BR-U2-6 to BR-U2-8).

The index ranks; SQLite holds the text. Every hit is read again from the library by its
evidence ID, so the text that the model sees, the text that the answer check uses, and the text
of the evidence card are the same (BR-U2-54, BR-U2-55).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from langchain.tools import ToolRuntime, tool

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Passage, Selection
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.vectors import PassageIndex
from reporttrace.tools._common import require_selected_year
from reporttrace.tools.errors import LibraryFault, ToolError
from reporttrace.tools.formatting import format_passages

TOP_K = 5
MAX_QUERY_LENGTH = 300

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SearchResult:
    """The passages of a search, as stored in the library, and what was dropped or corrected."""

    passages: list[Passage]
    anomalies: list[str]


def _has_text(store: PassageStore, ticker: str, fiscal_year: int) -> bool:
    return any(
        store.list_section(ticker, fiscal_year, section)
        for section in store.list_sections(ticker, fiscal_year)
    )


def find_passages(
    query: str,
    fiscal_year: int,
    selection: Selection,
    index: PassageIndex,
    store: PassageStore,
    top_k: int = TOP_K,
) -> SearchResult:
    """Return the top passages of one selected year, with the text stored in the library.

    The index gives the evidence IDs and their order. A hit is dropped when its ID is not in
    the library, or when its company or year differs from the request; a hit whose index text
    differs from the library gets the library text. When nothing usable is left although the
    library holds text for that year, the index is faulty: ``LIBRARY_FAULT``.
    """
    require_selected_year(fiscal_year, selection)
    query = query.strip()
    if not 1 <= len(query) <= MAX_QUERY_LENGTH:
        raise ToolError("EMPTY_QUERY", f"The query must have 1 to {MAX_QUERY_LENGTH} characters.")
    ticker = selection.ticker
    wanted = f"{ticker} FY{fiscal_year}"
    passages: dict[str, Passage] = {}
    anomalies: list[str] = []
    for hit in index.search(query=query, ticker=ticker, fiscal_year=fiscal_year, top_k=top_k):
        evidence_id = hit.evidence_id
        if hit.ticker != ticker or hit.fiscal_year != fiscal_year:
            anomalies.append(
                f"{evidence_id}: the index returned a passage of {hit.ticker} "
                f"FY{hit.fiscal_year} for a search in {wanted}; dropped"
            )
            continue
        stored = store.get(evidence_id)
        if stored is None:
            anomalies.append(f"{evidence_id}: in the index but not in the library; dropped")
            continue
        if (
            stored.ticker != ticker
            or stored.fiscal_year != fiscal_year
            or not evidence_id.startswith(f"{ticker}-FY{fiscal_year}-")
        ):
            anomalies.append(
                f"{evidence_id}: the library holds it for {stored.ticker} "
                f"FY{stored.fiscal_year}, not for {wanted}; dropped"
            )
            continue
        if stored.text != hit.text:
            anomalies.append(
                f"{evidence_id}: the index holds another text than the library; "
                "the library text is used"
            )
        passages.setdefault(evidence_id, stored)
    if not passages and _has_text(store, ticker, fiscal_year):
        raise LibraryFault(
            f"The search index gives no usable passage for the FY{fiscal_year} report, although "
            "the library holds its text. This is a fault of the library, not a gap in the "
            "report: do not say that the report has nothing on this. The library must be "
            "rebuilt with `uv run reporttrace-ingest`.",
            anomalies,
        )
    return SearchResult(list(passages.values()), anomalies)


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
    evidence = context.evidence
    try:
        result = find_passages(
            query, fiscal_year, context.selection, context.index, context.passages
        )
    except LibraryFault as fault:
        for anomaly in fault.anomalies:
            evidence.add_anomaly(anomaly)
        evidence.add_fault(fault.message)
        logger.error("search_report: %s", fault.message)
        raise
    for anomaly in result.anomalies:
        evidence.add_anomaly(anomaly)
        logger.warning("search_report: %s", anomaly)
    if not result.passages:
        return f"No passages found in the FY{fiscal_year} report for '{query.strip()}'."
    evidence.add_passages(result.passages)
    titles = dict(context.passages.list_section_titles(context.selection.ticker, fiscal_year))
    return format_passages(result.passages, titles)
