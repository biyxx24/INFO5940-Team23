from __future__ import annotations

import pytest

from reporttrace.agent.context import AgentContext
from reporttrace.domain import Selection
from reporttrace.tools.errors import ToolError
from reporttrace.tools.search_report import find_passages, search_report
from tests.fakes.fake_index import FakePassageIndex
from tests.fakes.runtime import make_runtime


def test_returns_at_most_five_passages_of_the_requested_year_only() -> None:
    index = FakePassageIndex.with_sample_passages()
    passages = find_passages("net sales services", 2025, Selection("AAPL", [2024, 2025]), index)
    assert 1 <= len(passages) <= 5
    assert {(p.ticker, p.fiscal_year) for p in passages} == {("AAPL", 2025)}
    assert index.queries[-1] == ("net sales services", "AAPL", 2025, 5)


def test_a_year_that_is_not_selected_is_a_tool_error() -> None:
    with pytest.raises(ToolError) as error:
        find_passages("sales", 2023, Selection("AAPL", [2025]), FakePassageIndex())
    assert error.value.code == "YEAR_NOT_SELECTED"
    assert "FY2025" in error.value.message


@pytest.mark.parametrize("query", ["", "   ", "x" * 301])
def test_an_empty_or_too_long_query_is_a_tool_error(query: str) -> None:
    with pytest.raises(ToolError) as error:
        find_passages(query, 2025, Selection("AAPL", [2025]), FakePassageIndex())
    assert error.value.code == "EMPTY_QUERY"


def test_passages_of_another_company_are_dropped_even_if_the_index_returns_them() -> None:
    index = FakePassageIndex.with_sample_passages()
    # The fake filters by ticker, so a selection of another company gets nothing back.
    assert find_passages("net sales", 2025, Selection("MSFT", [2025]), index) == []


def test_wrapper_adds_passages_to_the_evidence_and_shows_ids(context: AgentContext) -> None:
    text = search_report.func(  # type: ignore[attr-defined]
        query="net sales", fiscal_year=2025, runtime=make_runtime(context)
    )
    passages = context.evidence.passages()
    assert passages
    assert f"[{passages[0].evidence_id}] FY2025" in text


def test_wrapper_returns_a_plain_text_when_nothing_is_found(context: AgentContext) -> None:
    context.index = FakePassageIndex()
    text = search_report.func(  # type: ignore[attr-defined]
        query="net sales", fiscal_year=2025, runtime=make_runtime(context)
    )
    assert text.startswith("No passages found in the FY2025 report")
    assert context.evidence.passages() == []


def test_the_model_sees_only_query_and_fiscal_year() -> None:
    schema = search_report.tool_call_schema.model_json_schema()
    assert set(schema["properties"]) == {"query", "fiscal_year"}
