"""Regression tests of change request UC-6 (IT-35 to IT-43), without a network.

As in ``test_question_service.py``, the service, the agent loop, the four tools, the answer
check, and the run log are real; only the model is scripted. The tests show that the service
carries each path of UC-6 through: the order of the steps at the limit (P-3), a filed label
written as a quote and then corrected (P-1), a figure that does not match the question followed
by more retrieval, a change of search, an honest gap with suggestions (P-2, P-4), a follow-up
that finds the cause of a difference, and a real ``calculate`` call. What the real model does
with the prompt is measured by the live check, not here.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from reporttrace.agent import service as service_module
from reporttrace.agent.answer_schema import AgentGap, AgentQuote
from reporttrace.agent.factory import build_agent as factory_build_agent
from reporttrace.domain import Passage, Selection, StepEvent
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.custom_library import CustomLibrary, build_custom_library, filed
from tests.fakes.fake_index import FakePassageIndex
from tests.fakes.library import SampleLibrary, build_sample_library
from tests.fakes.question_service import (
    GOOD,
    ONE_YEAR,
    REV25,
    SUPPORTED,
    FailingStore,
    answered,
    calc,
    failed,
    kinds,
    lookup,
    make_service,
    read,
    search,
    sentence,
)
from tests.fakes.recording_model import answer_message, tool_calls

ITEM7_25 = "AAPL-FY2025-ITEM7-0000"
CONTRACT_REVENUE = "Revenue from Contract with Customer, Excluding Assessed Tax"


@pytest.fixture(scope="module")
def library(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SampleLibrary]:
    lib = build_sample_library(Path(tmp_path_factory.mktemp("library")))
    yield lib
    lib.close()


def _passage(ticker: str, year: int, section: str, code: str, text: str) -> Passage:
    return Passage(
        evidence_id=f"{ticker}-FY{year}-{code}-0000",
        ticker=ticker,
        fiscal_year=year,
        section=section,
        position=0,
        text=text,
        filing_url=f"https://www.sec.gov/{ticker}/{year}",
    )


def _descriptions(events: list[object]) -> list[str]:
    return [e.step.description for e in events if isinstance(e, StepEvent)]


# --- P-3: the steps of a partly blocked message --------------------------------------------


def test_it35_permitted_calls_of_a_partly_blocked_message_come_before_the_limit_step(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(
                lookup("revenue", 2025, "p1"),
                search("net sales", 2025, "p2"),
                search("services", 2025, "p3"),
                lookup("net_income", 2025, "p4"),
            ),
            answer_message(GOOD),
        ],
        tmp_path,
        tool_call_limit=2,
    )
    events = kit.ask()

    answer = answered(events)
    assert kinds(events) == ["figure_lookup", "search", "limit_reached", "answer_check"]
    assert _descriptions(events)[2] == (
        "The limit of 2 steps was reached; no further searches are made."
    )
    assert [e.step.index for e in events if isinstance(e, StepEvent)] == [1, 2, 3, 4]
    assert answer.limit_reached
    line = kit.last()
    assert [(c["call_id"], c["status"]) for c in line["tool_calls"]] == [
        ("p1", "ok"),
        ("p2", "ok"),
        ("p3", "blocked"),
        ("p4", "blocked"),
    ]
    assert (line["executed_tool_calls"], line["blocked_tool_calls"]) == (2, 2)


def test_it36_a_held_limit_step_is_still_sent_when_a_permitted_call_fails(
    library: SampleLibrary, tmp_path: Path
) -> None:
    broken = FailingStore(
        library.passages, "list_section_titles", sqlite3.OperationalError("disk I/O error")
    )
    kit = make_service(
        library,
        [
            tool_calls(
                lookup("revenue", 2025, "a"),
                read("Item 7", 2025, "b"),
                lookup("net_income", 2025, "c"),
            ),
            answer_message(GOOD),
        ],
        tmp_path,
        tool_call_limit=2,
        passages=broken,
    )
    events = kit.ask()

    failed(events, "TOOL_FAILURE")
    assert kinds(events) == ["figure_lookup", "read_section", "limit_reached"]
    assert [(c["call_id"], c["status"]) for c in kit.last()["tool_calls"]] == [
        ("a", "ok"),
        ("b", "failed"),
        ("c", "blocked"),
    ]


def test_it43_a_call_refused_by_the_second_guard_ends_the_steps_with_the_limit(
    library: SampleLibrary, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(
                lookup("revenue", 2025, "a"),
                search("net sales", 2025, "b"),
                lookup("net_income", 2025, "c"),
            ),
            answer_message(GOOD),
        ],
        tmp_path,
        tool_call_limit=2,
    )

    def lenient(*args: Any, **kwargs: Any) -> Any:
        # The limit middleware lets all three calls through; the gate refuses the third.
        return factory_build_agent(*args, **{**kwargs, "run_limit": kwargs["run_limit"] + 5})

    monkeypatch.setattr(service_module, "build_agent", lenient)
    events = kit.ask()

    answered(events)
    assert kinds(events) == ["figure_lookup", "search", "limit_reached", "answer_check"]
    line = kit.last()
    assert [(c["call_id"], c["status"]) for c in line["tool_calls"]] == [
        ("a", "ok"),
        ("b", "ok"),
        ("c", "blocked"),
    ]
    assert line["anomalies"] == ["limit guard used"] and line["budget_used"] == 2


# --- P-1: a filed label written as a quote ---------------------------------------------------


@pytest.fixture
def walmart(tmp_path: Path) -> Iterator[CustomLibrary]:
    statement = _passage(
        "WMT",
        2025,
        "Item 8",
        "ITEM8",
        "Consolidated Statements of Income\n(Amounts in millions, except per share data) 2025\n"
        "Revenues:\nNet sales $ 674,538\nMembership and other income 6,447\n"
        "Total revenues 680,985\nCosts and expenses:\nCost of sales 511,753",
    )
    built = build_custom_library(
        tmp_path,
        "WMT",
        [2025],
        figures=[filed("WMT", "revenue", 2025, 2025, "674538000000", filed_label=CONTRACT_REVENUE)],
        passages=[statement],
    )
    yield built
    built.close()


REVENUE = "WMT-FIG-REV-FY2025-R2025"
STATEMENT = "WMT-FY2025-ITEM8-0000"
WALMART = Selection("WMT", (2025,))


def test_it37_a_filed_label_in_quotation_marks_is_corrected_in_the_second_attempt(
    walmart: CustomLibrary, tmp_path: Path
) -> None:
    quoted = sentence(
        f'Walmart filed revenue of $674.5 billion for FY2025 under the label "{CONTRACT_REVENUE}".',
        REVENUE,
        topic="revenue",
    )
    plain = sentence(
        f"Walmart filed revenue of $674.5 billion for FY2025 under the label {CONTRACT_REVENUE}.",
        REVENUE,
        topic="revenue",
    )
    kit = make_service(
        walmart,
        [
            tool_calls(lookup("revenue", 2025)),
            answer_message(make_answer(answer=[quoted])),
            answer_message(make_answer(answer=[plain])),
        ],
        tmp_path,
    )
    shown = answered(kit.ask("What revenue did Walmart file?", WALMART)).answer

    line = kit.last()
    assert line["check_results"][0]["failures"][0]["reason"] == "quote_not_found"
    retry = str(kit.model.calls[2].messages[-1].content)
    assert "A filed label or a line-item name is not a quote" in retry
    # the correct statement is kept once its label is plain words; the quote check is unchanged
    assert [s.text for s in shown.sentences] == [plain.text]
    assert line["check_results"][1]["failures"] == [] and line["removed"] == []


# --- A figure that does not match the question, then more retrieval ---------------------------


def test_it38_after_wrong_metric_the_agent_reads_the_income_statement_and_quotes_the_total(
    walmart: CustomLibrary, tmp_path: Path
) -> None:
    renamed = sentence(
        "Walmart's total revenues were $674.5 billion in FY2025.", REVENUE, topic="revenues"
    )
    filed_as = sentence(
        f"Walmart filed net sales of $674.5 billion for FY2025 under the label {CONTRACT_REVENUE}.",
        REVENUE,
        topic="the filed revenue figure",
    )
    total = sentence(
        "The FY2025 Consolidated Statements of Income show total revenues of 680,985, in "
        "millions of dollars.",
        STATEMENT,
        topic="total revenues",
    )
    kit = make_service(
        walmart,
        [
            tool_calls(lookup("revenue", 2025)),
            answer_message(make_answer(answer=[renamed])),
            tool_calls(read("Item 8", 2025)),
            answer_message(
                make_answer(
                    answer=[filed_as, total],
                    figures=[
                        make_figure("Revenue", REVENUE),
                        make_figure("Total revenues", STATEMENT, quoted_text="680,985"),
                    ],
                )
            ),
        ],
        tmp_path,
    )
    events = kit.ask("What was Walmart's total revenue in FY2025?", WALMART)

    shown = answered(events).answer
    assert kinds(events) == [
        "figure_lookup",
        "answer_check",
        "second_attempt",
        "read_section",
        "answer_check",
    ]
    line = kit.last()
    assert line["check_results"][0]["failures"][0]["reason"] == "wrong_metric"
    retry = str(kit.model.calls[2].messages[-1].content)
    assert "look for it in the financial statements and quote it" in retry
    assert "first get the evidence it needs with a better step" in retry
    # the second attempt could still call tools, and both attempts shared one budget
    assert kit.model.calls[2].tools != [] and line["budget_used"] == 2
    assert [s.text for s in shown.sentences] == [filed_as.text, total.text]
    filed_row, quoted_row = shown.figures
    assert filed_row.label == f'Revenue (filed as "{CONTRACT_REVENUE}")'
    assert quoted_row.quoted and quoted_row.source_id == STATEMENT


# --- A change of search after a search that does not answer -----------------------------------


def test_it39_after_a_search_that_does_not_answer_the_agent_reads_the_section(
    library: SampleLibrary, tmp_path: Path
) -> None:
    stated = sentence("Total net sales increased 6% in FY2025.", ITEM7_25, topic="net sales")
    kit = make_service(
        library,
        [
            tool_calls(search("quarterly outlook", 2025, "s1")),
            tool_calls(read("Item 7", 2025, "r1")),
            answer_message(
                make_answer(
                    answer=[stated],
                    figures=[
                        make_figure(
                            "Net sales change",
                            ITEM7_25,
                            quoted_text="increased 6% or $23.5 billion",
                        )
                    ],
                )
            ),
        ],
        tmp_path,
    )
    events = kit.ask("How did net sales change?", ONE_YEAR)

    shown = answered(events).answer
    assert kinds(events) == ["search", "read_section", "answer_check"]
    calls = kit.last()["tool_calls"]
    assert [(c["call_id"], c["status"]) for c in calls] == [("s1", "ok"), ("r1", "ok")]
    assert ITEM7_25 in calls[1]["returned_ids"]
    assert [s.text for s in shown.sentences] == [stated.text]


# --- P-2 and P-4: an honest gap and suggestions that can be shown ----------------------------


def test_it40_a_gap_is_named_and_suggestions_are_shown_in_plain_words(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """UC-7 (BR-U3-106): a year and quotation marks are written in plain words before the
    check, so the gap and the suggestions are shown. A suggestion with another number is
    still removed by the check of U2."""
    kept = "What does the report say about revenue in the previous year?"
    answer = make_answer(
        answer=[SUPPORTED],
        figures=[make_figure("Revenue", REV25)],
        not_found=[
            AgentGap(topic="the dividend policy"),
            AgentGap(topic="total revenues in FY2025"),
        ],
        suggestions=[
            kept,
            "What risks does the FY2025 report name?",
            'How does the selected fiscal year describe "services"?',
            "Why did revenue reach $5 billion?",
        ],
    )
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025), search("dividend policy", 2025)),
            answer_message(answer),
        ],
        tmp_path,
    )
    events = kit.ask("What was revenue and what is the dividend policy?", ONE_YEAR)

    shown = answered(events).answer
    assert [gap.text for gap in shown.gaps] == [
        "No supported statement on the dividend policy.",
        "No supported statement on total revenues in the selected fiscal year.",
    ]
    assert shown.suggestions == [
        kept,
        "What risks does the selected fiscal year report name?",
        "How does the selected fiscal year describe services?",
    ]
    for text in [gap.text for gap in shown.gaps] + shown.suggestions:
        assert not re.search(r'\d|"', text), text
    line = kit.last()
    assert [(item["text"], item["reason"]) for item in line["removed"]] == [
        ("Why did revenue reach $5 billion?", "suggestion_with_claim")
    ]
    # a dropped suggestion is not a failure and starts no second attempt (BR-U3-34)
    assert line["second_attempt_reason"] is None and "second_attempt" not in kinds(events)


# --- A follow-up that finds the cause of a difference between reports -------------------------


@pytest.fixture
def nvidia(tmp_path: Path) -> Iterator[tuple[CustomLibrary, FakePassageIndex]]:
    passages = [
        _passage(
            "NVDA",
            2024,
            "Item 7",
            "ITEM7",
            "Diluted net income per share increased in fiscal year 2024 on higher net income.",
        ),
        _passage(
            "NVDA",
            2025,
            "Item 7",
            "ITEM7",
            "Diluted net income per share increased in fiscal year 2025 on higher net income.",
        ),
        _passage(
            "NVDA",
            2025,
            "Item 5",
            "ITEM5",
            "Stock Split. We executed a ten-for-one forward stock split of our common stock. All "
            "share and per share amounts presented have been retroactively adjusted to reflect "
            "the stock split.",
        ),
    ]
    built = build_custom_library(
        tmp_path,
        "NVDA",
        [2024, 2025],
        figures=[
            filed("NVDA", "eps_diluted", 2024, 2024, "11.93"),
            filed("NVDA", "eps_diluted", 2024, 2025, "1.19"),
            filed("NVDA", "eps_diluted", 2025, 2025, "2.94"),
        ],
        passages=passages,
    )
    yield built, FakePassageIndex(passages)
    built.close()


def test_it41_a_follow_up_finds_the_stock_split_and_combines_it_with_the_earlier_figures(
    nvidia: tuple[CustomLibrary, FakePassageIndex], tmp_path: Path
) -> None:
    library, index = nvidia
    old, new = "NVDA-FIG-EPSD-FY2024-R2024", "NVDA-FIG-EPSD-FY2025-R2025"
    split = "NVDA-FY2025-ITEM5-0000"
    first = make_answer(
        answer=[
            sentence("Diluted EPS was $11.93 in FY2024 and $2.94 in FY2025.", old, new),
            sentence("The FY2025 report restates FY2024 diluted EPS as $1.19.", old),
        ],
        figures=[make_figure("EPS", old), make_figure("EPS", new)],
        not_found=[AgentGap(topic="the reason for the restated value")],
    )
    cause = sentence(
        "The FY2025 report states that all share and per share amounts were retroactively "
        "adjusted to reflect a ten-for-one stock split.",
        split,
        topic="the stock split",
    )
    values = sentence(
        "The FY2025 report restates FY2024 diluted EPS as $1.19.",
        old,
        topic="the two values",
    )
    second = make_answer(
        answer=[cause, values],
        quotes=[
            AgentQuote(
                text="retroactively adjusted to reflect the stock split",
                evidence_id=split,
                topic="the stock split",
            )
        ],
    )
    kit = make_service(
        library,
        [
            tool_calls(
                lookup("eps_diluted", 2024),
                lookup("eps_diluted", 2025),
                search("diluted earnings per share", 2024),
                search("diluted earnings per share", 2025),
            ),
            answer_message(first),
            tool_calls(search("stock split per share amounts adjusted", 2025)),
            answer_message(second),
        ],
        tmp_path,
        index=index,
    )
    both = Selection("NVDA", (2024, 2025))
    one = kit.ask("How did NVIDIA's diluted EPS change from FY2024 to FY2025?", both)
    # one search for each selected year besides the two look-ups (FR-5.1, BR-U3-73)
    assert kinds(one) == ["figure_lookup"] * 2 + ["search"] * 2 + ["answer_check"]
    conversation = answered(one).conversation_id

    two = kit.ask("Why can those two EPS values not be compared directly?", both, conversation)

    shown = answered(two).answer
    assert kinds(two) == ["search", "answer_check"]
    assert kit.last()["tool_calls"][0]["returned_ids"][0] == split
    # the follow-up saw the first checked answer and cites its figure again with the new passage
    sent = "\n".join(str(m.content) for m in kit.model.calls[2].messages)
    assert "[Checked answer shown to the user]" in sent and old in sent
    assert [s.text for s in shown.sentences] == [cause.text, values.text]
    assert [q.text for q in shown.quotes] == ["retroactively adjusted to reflect the stock split"]
    assert kit.last()["removed"] == []


# --- A real calculation of a share --------------------------------------------------------------


def test_it42_a_share_of_two_figures_is_calculated_shown_and_described_without_constants(
    tmp_path: Path,
) -> None:
    company = build_custom_library(
        tmp_path,
        "ACME",
        [2025],
        figures=[
            filed("ACME", "operating_cash_flow", 2025, 2025, "48000000000"),
            filed("ACME", "capital_expenditure", 2025, 2025, "18000000000"),
        ],
    )
    ocf, capex = "ACME-FIG-OCF-FY2025-R2025", "ACME-FIG-CAPEX-FY2025-R2025"
    good = sentence(
        "In FY2025 capital expenditure of $18,000 million was 37.5% of net cash from operating "
        "activities of $48,000 million.",
        "CALC-001",
        capex,
        ocf,
        topic="capital expenditure as a share of operating cash flow",
    )
    constant = sentence(
        "The calculation is $18,000 million / $48,000 million x 100 = 37.5%.",
        "CALC-001",
        capex,
        ocf,
        topic="the calculation",
    )
    figures = [
        make_figure("Capital expenditure as a percentage of operating cash flow", "CALC-001"),
        make_figure("Capital expenditure", capex),
        make_figure("Operating cash flow", ocf),
    ]
    try:
        kit = make_service(
            company,
            [
                tool_calls(
                    lookup("operating_cash_flow", 2025), lookup("capital_expenditure", 2025)
                ),
                tool_calls(calc("percent_of", ["18000000000", "48000000000"], [capex, ocf])),
                answer_message(make_answer(answer=[good, constant], figures=figures)),
                answer_message(make_answer(answer=[good], figures=figures)),
            ],
            tmp_path,
        )
        events = kit.ask(
            "What share of operating cash flow was spent on capital expenditures? Show the "
            "calculation and cite both figures.",
            Selection("ACME", (2025,)),
        )
    finally:
        company.close()

    shown = answered(events).answer
    assert kinds(events)[:4] == ["figure_lookup", "figure_lookup", "calculation", "answer_check"]
    assert _descriptions(events)[2] == (
        "Calculating capital expenditure as a percentage of operating cash flow for FY2025."
    )
    line = kit.last()
    assert line["tool_calls"][2]["name"] == "calculate"
    assert line["tool_calls"][2]["returned_ids"] == ["CALC-001"]
    # a constant that no tool returned fails the check, and the hint says so
    assert line["check_results"][0]["failures"][0]["reason"] == "unsupported_number"
    assert "Write no constant that no tool returned" in str(kit.model.calls[3].messages[-1].content)
    assert [s.text for s in shown.sentences] == [good.text]
    calculation, capex_row, ocf_row = shown.figures
    assert calculation.formula is not None and calculation.display_value == "37.5%"
    assert "Capital expenditure" in calculation.formula
    assert (capex_row.source_id, ocf_row.source_id) == (capex, ocf)
