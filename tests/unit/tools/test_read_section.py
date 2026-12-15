from __future__ import annotations

from dataclasses import replace

import pytest

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Passage, Selection
from reporttrace.tools.errors import ToolError
from reporttrace.tools.read_section import read_section, read_section_passages
from tests.fakes.library import SampleLibrary
from tests.fakes.runtime import make_runtime


def test_label_is_matched_without_case_and_extra_spaces(library: SampleLibrary) -> None:
    result = read_section_passages(
        "  item 8,   note 2 ", 2025, Selection("AAPL", [2025]), library.passages
    )
    assert result.label == "Item 8, Note 2"
    assert result.title == "Revenue"
    assert all(p.section == "Item 8, Note 2" for p in result.passages)


def test_unknown_section_lists_the_valid_labels(library: SampleLibrary) -> None:
    with pytest.raises(ToolError) as error:
        read_section_passages("Item 99", 2025, Selection("AAPL", [2025]), library.passages)
    assert error.value.code == "UNKNOWN_SECTION"
    assert "Item 7: Management's Discussion" in error.value.message


def test_a_year_that_is_not_selected_is_a_tool_error(library: SampleLibrary) -> None:
    with pytest.raises(ToolError) as error:
        read_section_passages("Item 7", 2024, Selection("AAPL", [2025]), library.passages)
    assert error.value.code == "YEAR_NOT_SELECTED"


class _LongSectionStore:
    """A store whose Item 7 has 25 passages."""

    def __init__(self, base: Passage) -> None:
        self.base = base

    def list_section_titles(self, ticker: str, fiscal_year: int) -> list[tuple[str, str]]:
        return [("Item 7", "MD&A")]

    def list_section(self, ticker: str, fiscal_year: int, section: str) -> list[Passage]:
        return [
            replace(self.base, evidence_id=f"AAPL-FY2025-ITEM7-{i:04d}", position=i)
            for i in range(25)
        ]


def test_a_long_section_is_cut_after_twenty_passages(
    context: AgentContext, library: SampleLibrary
) -> None:
    base = library.passages.list_section("AAPL", 2025, "Item 7")[0]
    context.passages = _LongSectionStore(base)  # type: ignore[assignment]
    text = read_section.func(  # type: ignore[attr-defined]
        section="Item 7", fiscal_year=2025, runtime=make_runtime(context)
    )
    assert len(context.evidence.passages()) == 20
    assert "[Section cut after 20 of 25 passages." in text
    assert "AAPL-FY2025-ITEM7-0020" not in text


def test_wrapper_returns_the_section_with_its_title(context: AgentContext) -> None:
    text = read_section.func(  # type: ignore[attr-defined]
        section="Item 7", fiscal_year=2025, runtime=make_runtime(context)
    )
    assert text.startswith("[AAPL-FY2025-ITEM7-0000] FY2025, Item 7 (Management's")
    assert "cut after" not in text


class _EmptySectionStore(_LongSectionStore):
    def list_section(self, ticker: str, fiscal_year: int, section: str) -> list[Passage]:
        return []


def test_an_empty_section_says_so(context: AgentContext, library: SampleLibrary) -> None:
    base = library.passages.list_section("AAPL", 2025, "Item 7")[0]
    context.passages = _EmptySectionStore(base)  # type: ignore[assignment]
    text = read_section.func(  # type: ignore[attr-defined]
        section="Item 7", fiscal_year=2025, runtime=make_runtime(context)
    )
    assert text == "The section Item 7 of the FY2025 report has no text."
