"""``read_section``: return one section of one selected year (BR-U2-9 to BR-U2-11, NFR-2.2)."""

from __future__ import annotations

from dataclasses import dataclass

from langchain.tools import ToolRuntime, tool

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Passage, Selection
from reporttrace.storage.passages import PassageStore
from reporttrace.tools._common import require_selected_year
from reporttrace.tools.errors import ToolError
from reporttrace.tools.formatting import format_passages

MAX_SECTION_PASSAGES = 20


@dataclass(frozen=True)
class SectionResult:
    """The passages returned for a section and how many it has in total."""

    label: str
    title: str
    passages: list[Passage]
    total: int


def _key(label: str) -> str:
    return " ".join(label.split()).casefold()


def read_section_passages(
    section: str, fiscal_year: int, selection: Selection, store: PassageStore
) -> SectionResult:
    """Return up to 20 passages of one section, in page order."""
    require_selected_year(fiscal_year, selection)
    sections = store.list_section_titles(selection.ticker, fiscal_year)
    match = next(((lab, tit) for lab, tit in sections if _key(lab) == _key(section)), None)
    if match is None:
        listing = "; ".join(f"{lab}: {tit}" if tit else lab for lab, tit in sections)
        raise ToolError(
            "UNKNOWN_SECTION",
            f"'{section}' is not a section of the FY{fiscal_year} report. Sections: {listing}.",
        )
    label, title = match
    passages = store.list_section(selection.ticker, fiscal_year, label)
    return SectionResult(label, title, passages[:MAX_SECTION_PASSAGES], len(passages))


@tool
def read_section(section: str, fiscal_year: int, runtime: ToolRuntime[AgentContext]) -> str:
    """Read one whole section of one selected fiscal year, in page order.

    A note of the financial statements is a section of its own, for example "Item 8, Note 12".
    Long sections are cut after 20 passages.

    Args:
        section: A section label such as "Item 1A", "Item 7", or "Item 8, Note 12".
        fiscal_year: One of the fiscal years that the user selected.
    """
    context = runtime.context
    result = read_section_passages(section, fiscal_year, context.selection, context.passages)
    if not result.passages:
        return f"The section {result.label} of the FY{fiscal_year} report has no text."
    context.evidence.add_passages(result.passages)
    text = format_passages(result.passages, {result.label: result.title})
    if result.total > len(result.passages):
        text += (
            f"\n\n[Section cut after {len(result.passages)} of {result.total} passages. "
            "Use search_report to find a specific part.]"
        )
    return text
