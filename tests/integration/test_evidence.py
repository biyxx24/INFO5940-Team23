"""U1 to U2 boundary: the tools read the sample library; the checker trusts only that."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from reporttrace.agent.answer_schema import AgentAnswer, AgentQuote, AgentSentence
from reporttrace.agent.checking import AnswerChecker
from reporttrace.agent.context import AgentContext
from reporttrace.tools import calculate, find_financial_data, read_section, search_report
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.library import SampleLibrary, build_sample_library
from tests.fakes.runtime import make_context, make_runtime

PASSAGE = "AAPL-FY2025-ITEM7-0000"
REV24 = "AAPL-FIG-REV-FY2024-R2024"
REV25 = "AAPL-FIG-REV-FY2025-R2025"


@pytest.fixture
def library(tmp_path: Path) -> Iterator[SampleLibrary]:
    built = build_sample_library(tmp_path)
    yield built
    built.close()


@pytest.fixture
def context(library: SampleLibrary) -> AgentContext:
    ctx = make_context(library)
    runtime = make_runtime(ctx)
    search_report.func(query="net sales growth", fiscal_year=2025, runtime=runtime)  # type: ignore[attr-defined]
    read_section.func(section="Item 7", fiscal_year=2025, runtime=runtime)  # type: ignore[attr-defined]
    for year in (2024, 2025):
        find_financial_data.func(line_item="revenue", fiscal_year=year, runtime=runtime)  # type: ignore[attr-defined]
    figures = {
        f.fiscal_year: f for f in (ctx.evidence.figure(REV24), ctx.evidence.figure(REV25)) if f
    }
    text = calculate.func(  # type: ignore[attr-defined]
        operation="percent_change",
        operands=[str(figures[2024].value), str(figures[2025].value)],
        operand_sources=[figures[2024].figure_id, figures[2025].figure_id],
        runtime=runtime,
    )
    assert text.startswith("[CALC-001]")
    return ctx


def _answer(growth: str, quote: str) -> AgentAnswer:
    return make_answer(
        answer=[
            AgentSentence(
                text=f"Revenue grew {growth} from FY2024 to FY2025.",
                citations=["CALC-001"],
                topic="revenue growth",
            ),
            AgentSentence(
                text="Revenue reached $414.5 billion in FY2025.", citations=[REV25], topic="revenue"
            ),
        ],
        quotes=[AgentQuote(text=quote, evidence_id=PASSAGE, topic="the reason for the growth")],
        figures=[make_figure(label="Revenue growth", source_id="CALC-001")],
    )


def test_the_tools_record_what_the_agent_saw(context: AgentContext) -> None:
    evidence = context.evidence
    assert evidence.contains(PASSAGE)
    assert evidence.contains(REV24) and evidence.contains(REV25)
    assert evidence.contains("CALC-001")


def test_an_answer_built_from_the_evidence_passes(context: AgentContext) -> None:
    answer = _answer("6.0%", "driven by higher net sales of Services and iPhone")
    checker = AnswerChecker(context.selection)
    result = checker.check(answer, context.evidence)
    assert result.passed, result.failures
    shown, removed = checker.build_checked_answer(answer, result, context.evidence, False)
    assert removed == []
    assert len(shown.sentences) == 2 and len(shown.quotes) == 1
    assert shown.figures[0].display_value == "6.0%"


def test_a_changed_number_and_quote_are_removed(context: AgentContext) -> None:
    answer = _answer("6.5%", "driven by much higher net sales of Services and iPhone")
    checker = AnswerChecker(context.selection)
    result = checker.check(answer, context.evidence)
    assert {(f.part, f.reason) for f in result.failures} == {
        ("answer", "unsupported_number"),
        ("quotes", "quote_not_found"),
    }
    shown, removed = checker.build_checked_answer(answer, result, context.evidence, False)
    assert [s.text for s in shown.sentences] == ["Revenue reached $414.5 billion in FY2025."]
    assert shown.quotes == []
    assert [g.text for g in shown.gaps] == [
        "No supported statement on revenue growth.",
        "No supported statement on the reason for the growth.",
    ]
    assert "6.5%" not in repr(shown) and "much higher" not in repr(shown)
    assert len(removed) == 2
