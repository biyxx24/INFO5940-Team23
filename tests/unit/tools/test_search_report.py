from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Passage, Selection
from reporttrace.storage.vectors import PassageIndex
from reporttrace.tools.errors import LibraryFault, ToolError
from reporttrace.tools.search_report import find_passages, search_report
from tests.fakes.custom_library import CustomLibrary, build_custom_library
from tests.fakes.fake_index import FakePassageIndex, sample_passages
from tests.fakes.library import SampleLibrary
from tests.fakes.runtime import make_runtime

BOTH = Selection("AAPL", [2024, 2025])


class StubIndex(PassageIndex):
    """An index that returns the hits it was given, whatever the query."""

    def __init__(self, hits: list[Passage]) -> None:
        self._hits = list(hits)

    def search(self, query: str, ticker: str, fiscal_year: int, top_k: int) -> list[Passage]:
        return self._hits[:top_k]

    def count(self) -> int:
        return len(self._hits)


def _of_year(year: int) -> list[Passage]:
    return [p for p in sample_passages() if p.fiscal_year == year]


@pytest.fixture
def empty_year(tmp_path: Path) -> Iterator[CustomLibrary]:
    """A library whose FY2025 report has no text at all."""
    built = build_custom_library(tmp_path, "AAPL", [2025])
    yield built
    built.close()


# --- the search itself ----------------------------------------------------------------------


def test_returns_at_most_five_passages_of_the_requested_year_only(library: SampleLibrary) -> None:
    index = FakePassageIndex.with_sample_passages()
    result = find_passages("net sales services", 2025, BOTH, index, library.passages)
    assert 1 <= len(result.passages) <= 5
    assert {(p.ticker, p.fiscal_year) for p in result.passages} == {("AAPL", 2025)}
    assert index.queries[-1] == ("net sales services", "AAPL", 2025, 5)
    assert result.anomalies == []


def test_a_year_that_is_not_selected_is_a_tool_error(library: SampleLibrary) -> None:
    with pytest.raises(ToolError) as error:
        find_passages(
            "sales", 2023, Selection("AAPL", [2025]), FakePassageIndex(), library.passages
        )
    assert error.value.code == "YEAR_NOT_SELECTED"
    assert "FY2025" in error.value.message


@pytest.mark.parametrize("query", ["", "   ", "x" * 301])
def test_an_empty_or_too_long_query_is_a_tool_error(query: str, library: SampleLibrary) -> None:
    with pytest.raises(ToolError) as error:
        find_passages(query, 2025, Selection("AAPL", [2025]), FakePassageIndex(), library.passages)
    assert error.value.code == "EMPTY_QUERY"


def test_passages_of_another_company_are_dropped_even_if_the_index_returns_them(
    library: SampleLibrary,
) -> None:
    index = FakePassageIndex.with_sample_passages()
    # The fake filters by ticker, so a selection of another company gets nothing back.
    msft = Selection("MSFT", [2025])
    assert find_passages("net sales", 2025, msft, index, library.passages).passages == []
    # A faulty index that returns AAPL passages for MSFT: each one is dropped and recorded.
    result = find_passages("net sales", 2025, msft, StubIndex(_of_year(2025)), library.passages)
    assert result.passages == []
    assert result.anomalies and all("AAPL FY2025" in line for line in result.anomalies)


# --- the library text is the text of record (BR-U2-54, BR-U2-55) ----------------------------


def test_the_text_comes_from_the_library_not_from_the_index(library: SampleLibrary) -> None:
    [first, second] = _of_year(2025)[:2]
    stale = replace(first, text="An older text that says net sales were $1 billion.")
    result = find_passages("net sales", 2025, BOTH, StubIndex([stale, second]), library.passages)
    assert [p.evidence_id for p in result.passages] == [first.evidence_id, second.evidence_id]
    assert result.passages[0].text == first.text
    assert "$1 billion" not in result.passages[0].text
    assert result.anomalies == [
        f"{first.evidence_id}: the index holds another text than the library; "
        "the library text is used"
    ]


def test_a_hit_that_the_library_does_not_hold_is_dropped(library: SampleLibrary) -> None:
    good = _of_year(2025)[0]
    gone = replace(good, evidence_id="AAPL-FY2025-ITEM7-9999", text="Removed from the library.")
    result = find_passages("net sales", 2025, BOTH, StubIndex([gone, good]), library.passages)
    assert [p.evidence_id for p in result.passages] == [good.evidence_id]
    assert result.anomalies == [
        "AAPL-FY2025-ITEM7-9999: in the index but not in the library; dropped"
    ]


def test_a_hit_of_another_year_is_dropped(library: SampleLibrary) -> None:
    good = _of_year(2025)[0]
    other_year = _of_year(2024)[0]
    # The index says FY2025, but the library holds this ID for FY2024.
    mislabelled = replace(_of_year(2024)[1], fiscal_year=2025)
    index = StubIndex([other_year, mislabelled, good])
    result = find_passages("net sales", 2025, BOTH, index, library.passages)
    assert [p.evidence_id for p in result.passages] == [good.evidence_id]
    assert len(result.anomalies) == 2
    assert other_year.evidence_id in result.anomalies[0]
    assert mislabelled.evidence_id in result.anomalies[1]


def test_an_empty_index_over_a_library_with_text_is_a_library_fault(
    library: SampleLibrary,
) -> None:
    with pytest.raises(LibraryFault) as error:
        find_passages("net sales", 2025, BOTH, FakePassageIndex(), library.passages)
    assert error.value.code == "LIBRARY_FAULT"
    assert "not a gap in the report" in error.value.message
    assert isinstance(error.value, ToolError)


def test_an_index_with_only_stale_hits_is_a_library_fault(library: SampleLibrary) -> None:
    gone = replace(_of_year(2025)[0], evidence_id="AAPL-FY2025-ITEM7-9999")
    with pytest.raises(LibraryFault) as error:
        find_passages("net sales", 2025, BOTH, StubIndex([gone]), library.passages)
    assert error.value.anomalies == [
        "AAPL-FY2025-ITEM7-9999: in the index but not in the library; dropped"
    ]


def test_a_year_with_no_text_in_the_library_is_not_a_fault(empty_year: CustomLibrary) -> None:
    selection = Selection("AAPL", [2025])
    result = find_passages("net sales", 2025, selection, FakePassageIndex(), empty_year.passages)
    assert result.passages == [] and result.anomalies == []


# --- the tool -------------------------------------------------------------------------------


def test_wrapper_adds_passages_to_the_evidence_and_shows_ids(context: AgentContext) -> None:
    text = search_report.func(  # type: ignore[attr-defined]
        query="net sales", fiscal_year=2025, runtime=make_runtime(context)
    )
    passages = context.evidence.passages()
    assert passages
    assert f"[{passages[0].evidence_id}] FY2025" in text
    assert context.evidence.anomalies() == [] and context.evidence.faults() == []


def test_wrapper_shows_and_keeps_the_library_text(context: AgentContext) -> None:
    first = _of_year(2025)[0]
    context.index = StubIndex([replace(first, text="An older text with $1 billion.")])
    text = search_report.func(  # type: ignore[attr-defined]
        query="net sales", fiscal_year=2025, runtime=make_runtime(context)
    )
    assert first.text in text and "$1 billion" not in text
    kept = context.evidence.passage(first.evidence_id)
    assert kept is not None and kept.text == first.text
    assert len(context.evidence.anomalies()) == 1


def test_wrapper_reports_a_library_fault_instead_of_nothing_found(context: AgentContext) -> None:
    # Changed by UC-3: an empty index over a library with text is a fault, not "nothing found".
    context.index = FakePassageIndex()
    with pytest.raises(ToolError) as error:
        search_report.func(  # type: ignore[attr-defined]
            query="net sales", fiscal_year=2025, runtime=make_runtime(context)
        )
    assert error.value.code == "LIBRARY_FAULT"
    assert context.evidence.passages() == []
    assert len(context.evidence.faults()) == 1


def test_wrapper_returns_a_plain_text_when_nothing_is_found(empty_year: CustomLibrary) -> None:
    context = empty_year.context("AAPL", [2025])
    text = search_report.func(  # type: ignore[attr-defined]
        query="net sales", fiscal_year=2025, runtime=make_runtime(context)
    )
    assert text.startswith("No passages found in the FY2025 report")
    assert context.evidence.passages() == [] and context.evidence.faults() == []


def test_the_model_sees_only_query_and_fiscal_year() -> None:
    schema = search_report.tool_call_schema.model_json_schema()
    assert set(schema["properties"]) == {"query", "fiscal_year"}


def test_wrapper_keeps_what_a_faulty_index_returned_for_the_run_log(context: AgentContext) -> None:
    gone = replace(_of_year(2025)[0], evidence_id="AAPL-FY2025-ITEM7-9999")
    context.index = StubIndex([gone])
    with pytest.raises(LibraryFault):
        search_report.func(  # type: ignore[attr-defined]
            query="net sales", fiscal_year=2025, runtime=make_runtime(context)
        )
    assert context.evidence.anomalies() == [
        "AAPL-FY2025-ITEM7-9999: in the index but not in the library; dropped"
    ]
    assert len(context.evidence.faults()) == 1
    assert context.evidence.passages() == []
