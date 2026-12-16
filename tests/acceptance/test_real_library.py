"""The final acceptance of U3 on real annual reports (AT-1 to AT-9, change request UC-7).

Each test asks the question service a question about Walmart or NVIDIA on a read-only copy
of the local library. The recording fake model writes the tool calls and the answers; the
tools, the index, the stores, and the answer check are the real ones. The reference values
below are in this test only: no production code and no prompt holds a company, an amount, or
an evidence ID (UT-P8 checks the prompt).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import ToolMessage

from reporttrace.agent.answer_schema import (
    AgentAnswer,
    AgentComparisonCell,
    AgentComparisonRow,
    AgentGap,
    AgentQuote,
)
from reporttrace.agent.checking import NOTE_LIMIT, NOTE_NO_ANSWER, NOTE_OUTSIDE
from reporttrace.agent.middleware import REPEATED_PASSAGE_TEXT
from reporttrace.domain import Selection, StepEvent
from tests.acceptance.conftest import RealLibrary
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.question_service import (
    ServiceKit,
    answered,
    calc,
    kinds,
    lookup,
    make_service,
    read,
    search,
    sentence,
)
from tests.fakes.recording_model import answer_message, tool_calls

WALMART = Selection("WMT", (2025,))
WALMART_TWO_YEARS = Selection("WMT", (2024, 2025))
NVIDIA = Selection("NVDA", (2024, 2025))

REVENUE = "WMT-FIG-REV-FY2025-R2025"
REVENUE_2024 = "WMT-FIG-REV-FY2024-R2024"
CAPEX = "WMT-FIG-CAPEX-FY2025-R2025"
CASH_FLOW = "WMT-FIG-OCF-FY2025-R2025"
INCOME_STATEMENT = "WMT-FY2025-ITEM8-0009"
FILED_LABEL = "Revenue from Contract with Customer, Excluding Assessed Tax"
TOTAL_ROW = (
    f"Table row in the evidence: [{INCOME_STATEMENT}] Total revenues 680,985 648,125 611,289 "
    "(columns: 2025, 2024, 2023; Amounts in millions, except per share data)"
)

FILED = sentence(
    f"Walmart filed revenue of $674.5 billion for FY2025 under the label {FILED_LABEL}.",
    REVENUE,
    topic="the filed revenue figure",
)
TOTAL = sentence(
    "The FY2025 Consolidated Statements of Income show total revenues of 680,985, in millions "
    "of dollars.",
    INCOME_STATEMENT,
    topic="total revenues",
)
TOTAL_REVENUES = make_answer(
    answer=[FILED, TOTAL],
    figures=[
        make_figure("Revenue", REVENUE),
        make_figure("Total revenues", INCOME_STATEMENT, "680,985"),
    ],
    quotes=[
        AgentQuote(
            text="Total revenues 680,985 648,125 611,289",
            evidence_id=INCOME_STATEMENT,
            topic="the row of total revenues",
        )
    ],
)
SHARE = sentence(
    "Capital expenditure of $23.8 billion divided by net cash from operating activities of "
    "$36.4 billion gives 65.26% for FY2025.",
    "CALC-001",
    CAPEX,
    CASH_FLOW,
    topic="capital expenditure as a share of operating cash flow",
)
SHARE_ANSWER = make_answer(
    answer=[SHARE],
    figures=[
        make_figure("Capital expenditure as a share of operating cash flow", "CALC-001"),
        make_figure("Capital expenditure", CAPEX),
        make_figure("Operating cash flow", CASH_FLOW),
    ],
)
SHARE_OPERANDS = ["23783000000", "36443000000"]


def budget_lines(kit: ServiceKit) -> list[str]:
    lines = []
    for call in kit.model.calls:
        system = str(call.messages[0].content)
        lines.append(system[system.rindex("- Tool calls you may make now:") :].strip())
    return lines


def wrong_total(number: str, quoted: str | None = None) -> AgentAnswer:
    """An answer that gives another cell of the statement as the FY2025 total revenues."""
    text = f"Walmart's total revenues for FY2025 were {number}, in millions of dollars."
    return make_answer(
        answer=[sentence(text, INCOME_STATEMENT, topic="total revenues")],
        figures=[make_figure("Total revenues", INCOME_STATEMENT, quoted or number)],
    )


# AT-1: the total revenues of a year, quoted from the income statement ----------------------


def test_at1_walmart_total_revenues_are_cited_and_shown(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        real_library,
        [
            tool_calls(lookup("revenue", 2025)),
            tool_calls(read("Item 8", 2025)),
            answer_message(TOTAL_REVENUES),
        ],
        tmp_path,
    )
    events = kit.ask("What was Walmart's total revenue in FY2025?", WALMART)

    event = answered(events)
    shown = event.answer
    assert kinds(events) == ["figure_lookup", "read_section", "answer_check"]
    line = kit.last()
    assert INCOME_STATEMENT in line["tool_calls"][1]["returned_ids"]
    assert line["check_results"] == [{"failures": []}] and line["removed"] == []
    # the filed figure keeps its filed label, and the total is the number of the statement
    assert [s.text for s in shown.sentences] == [FILED.text, TOTAL.text]
    filed_row, total_row = shown.figures
    assert filed_row.label == f'Revenue (filed as "{FILED_LABEL}")'
    assert (filed_row.display_value, filed_row.fiscal_year) == ("$674.5 billion", 2025)
    assert (total_row.label, total_row.display_value) == ("Total revenues", "680,985")
    assert total_row.quoted and total_row.fiscal_year == 2025 and total_row.source_report == 2025
    assert total_row.source_id == INCOME_STATEMENT and shown.sentences[1].citations == [
        INCOME_STATEMENT
    ]
    assert [(q.text, q.evidence_id) for q in shown.quotes] == [
        ("Total revenues 680,985 648,125 611,289", INCOME_STATEMENT)
    ]
    assert shown.gaps == [] and shown.notes == [] and not event.limit_reached
    assert (line["model_calls"], line["budget_used"], line["second_attempt_used"]) == (3, 2, False)


# AT-2: a share calculated from two filed figures -------------------------------------------


def test_at2_walmart_capital_expenditure_as_a_share_of_operating_cash_flow(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        real_library,
        [
            tool_calls(lookup("capital_expenditure", 2025), lookup("operating_cash_flow", 2025)),
            tool_calls(calc("percent_of", SHARE_OPERANDS, [CAPEX, CASH_FLOW])),
            answer_message(SHARE_ANSWER),
        ],
        tmp_path,
    )
    events = kit.ask(
        "What share of Walmart's operating cash flow went to capital expenditures in FY2025?",
        WALMART,
    )

    shown = answered(events).answer
    assert kinds(events) == ["figure_lookup", "figure_lookup", "calculation", "answer_check"]
    line = kit.last()
    assert line["check_results"] == [{"failures": []}]
    (_, _, calculation) = line["tool_calls"]
    assert calculation["status"] == "ok" and calculation["returned_ids"] == ["CALC-001"]
    # the sentence states about 65.26%, and the figure row shows the result with its formula
    assert [s.text for s in shown.sentences] == [SHARE.text] and "65.26%" in SHARE.text
    share, capex, cash_flow = shown.figures
    assert (share.source_id, share.display_value, share.unit) == ("CALC-001", "65.3%", "%")
    assert share.formula == (
        "percent_of = FY2025 Capital expenditure 23783000000 / FY2025 Net cash from operating "
        "activities 36443000000 x 100"
    )
    assert (capex.display_value, cash_flow.display_value) == ("$23.8 billion", "$36.4 billion")
    assert line["model_calls"] == 3 and shown.gaps == []


# AT-3: a difference between reports, and a follow-up that finds its cause ------------------


def test_at3_nvidia_stock_split_is_found_by_the_follow_up_question(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    old, new = "NVDA-FIG-EPSD-FY2024-R2024", "NVDA-FIG-EPSD-FY2025-R2025"
    note = "NVDA-FY2025-I15N1-0000"
    restated = sentence(
        "The FY2025 report restates FY2024 diluted EPS as $1.19.", old, topic="the two values"
    )
    first = make_answer(
        answer=[
            sentence("Diluted EPS was $11.93 in FY2024 and $2.94 in FY2025.", old, new),
            restated,
        ],
        figures=[make_figure("EPS", old), make_figure("EPS", new)],
        not_found=[AgentGap(topic="the reason for the restated value of FY2024")],
    )
    cause = sentence(
        "The FY2025 report states that NVIDIA executed a ten-for-one stock split of its common "
        "stock and that per share amounts were retroactively adjusted to reflect it.",
        note,
        topic="the stock split",
    )
    split_quote = "we executed a ten-for-one stock split of our common stock"
    second = make_answer(
        answer=[cause, restated],
        quotes=[AgentQuote(text=split_quote, evidence_id=note, topic="the stock split")],
    )
    kit = make_service(
        real_library,
        [
            tool_calls(
                lookup("eps_diluted", 2024),
                lookup("eps_diluted", 2025),
                search("diluted earnings per share", 2024),
                search("diluted earnings per share", 2025),
            ),
            answer_message(first),
            tool_calls(search("stock split", 2025)),
            answer_message(second),
        ],
        tmp_path,
    )

    one = kit.ask("How did NVIDIA's diluted EPS change from FY2024 to FY2025?", NVIDIA)
    answer_one = answered(one)
    assert kinds(one) == ["figure_lookup"] * 2 + ["search"] * 2 + ["answer_check"]
    assert len(answer_one.answer.sentences) == 2 and kit.last()["removed"] == []
    # the two reports file different values for FY2024, and the answer says so
    assert any("different" in note_text.lower() for note_text in answer_one.answer.notes)
    assert [gap.text for gap in answer_one.answer.gaps] == [
        "No supported statement on the reason for the restated value of the earliest selected "
        "fiscal year."
    ]

    two = kit.ask(
        "Why can those two EPS values not be compared directly?",
        NVIDIA,
        answer_one.conversation_id,
    )
    answer_two = answered(two)
    assert answer_two.conversation_id == answer_one.conversation_id
    assert kinds(two) == ["search", "answer_check"]
    line = kit.last()
    assert note in line["tool_calls"][0]["returned_ids"] and line["removed"] == []
    # the follow-up saw the checked answer of the first turn and cites its figure again
    sent = "\n".join(str(m.content) for m in kit.model.calls[2].messages)
    assert "[Checked answer shown to the user]" in sent and old in sent
    shown = answer_two.answer
    assert [s.text for s in shown.sentences] == [cause.text, restated.text]
    assert [(q.text, q.evidence_id, q.fiscal_year) for q in shown.quotes] == [
        (split_quote, note, 2025)
    ]
    assert shown.gaps == []


# AT-4: another row or another year of the table is never shown as the figure asked for -----

WRONG_CELLS = [
    pytest.param("648,125", None, "table_wrong_year", id="total-revenues-of-FY2024"),
    pytest.param("674,538", "$ 674,538", "table_wrong_row", id="net-sales-of-FY2025"),
    pytest.param("511,753", None, "table_wrong_row", id="cost-of-sales-of-FY2025"),
]


@pytest.mark.parametrize(("number", "quoted", "reason"), WRONG_CELLS)
def test_at4_a_wrong_cell_is_refused_and_corrected_from_the_row(
    number: str, quoted: str | None, reason: str, real_library: RealLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        real_library,
        [
            tool_calls(read("Item 8", 2025)),
            answer_message(wrong_total(number, quoted)),
            answer_message(make_answer(answer=[TOTAL], figures=[TOTAL_REVENUES.figures[1]])),
        ],
        tmp_path,
    )
    events = kit.ask("What was Walmart's total revenue in FY2025?", WALMART)

    shown = answered(events).answer
    assert kinds(events) == ["read_section", "answer_check", "second_attempt", "answer_check"]
    first, second = kit.last()["check_results"]
    # only the table guard of U3 refuses it: the number stands in the cited passage, so the
    # answer check of U2 alone would show it
    assert [(f["part"], f["reason"]) for f in first["failures"]] == [
        ("answer", reason),
        ("figures", reason),
    ]
    assert second == {"failures": []}
    assert TOTAL_ROW in str(kit.model.calls[2].messages[-1].content)
    assert [(row.label, row.display_value) for row in shown.figures] == [
        ("Total revenues", "680,985")
    ]
    assert number not in " ".join(s.text for s in shown.sentences)


@pytest.mark.parametrize(("number", "quoted", "reason"), WRONG_CELLS)
def test_at4_a_wrong_cell_that_is_not_corrected_is_not_shown(
    number: str, quoted: str | None, reason: str, real_library: RealLibrary, tmp_path: Path
) -> None:
    wrong = wrong_total(number, quoted)
    kit = make_service(
        real_library,
        [tool_calls(read("Item 8", 2025)), answer_message(wrong), answer_message(wrong)],
        tmp_path,
    )
    shown = answered(kit.ask("What was Walmart's total revenue in FY2025?", WALMART)).answer

    assert shown.sentences == [] and shown.figures == [] and NOTE_NO_ANSWER in shown.notes
    assert "No supported statement on total revenues." in [gap.text for gap in shown.gaps]
    line = kit.last()
    assert {item["reason"] for item in line["removed"]} == {reason}
    assert number not in str(line["final_answer"])


def test_at4_each_cell_passes_under_its_own_row_and_year(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    answer = make_answer(
        answer=[
            sentence(
                "Net sales were 674,538 and cost of sales was 511,753, in millions of dollars, "
                "in FY2025.",
                INCOME_STATEMENT,
                topic="net sales and cost of sales",
            ),
            sentence(
                "Total revenues were 680,985 in FY2025 and 648,125 in FY2024, in millions of "
                "dollars.",
                INCOME_STATEMENT,
                topic="total revenues",
            ),
        ],
        figures=[
            make_figure("Net sales", INCOME_STATEMENT, "$ 674,538"),
            make_figure("Cost of sales", INCOME_STATEMENT, "511,753"),
            make_figure("Total revenues", INCOME_STATEMENT, "680,985"),
        ],
    )
    kit = make_service(
        real_library, [tool_calls(read("Item 8", 2025)), answer_message(answer)], tmp_path
    )
    shown = answered(kit.ask("What does Walmart's income statement show?", WALMART)).answer
    assert kit.last()["check_results"] == [{"failures": []}] and len(shown.sentences) == 2
    assert [(row.label, row.display_value, row.fiscal_year) for row in shown.figures] == [
        ("Net sales", "$ 674,538", 2025),
        ("Cost of sales", "511,753", 2025),
        ("Total revenues", "680,985", 2025),
    ]


# AT-10: the scale that a sentence names for a table number ----------------------------------


@pytest.mark.parametrize("words", ["in thousands of dollars", "in billions of euros"])
def test_at10_a_scale_that_the_table_does_not_give_is_refused_and_corrected(
    words: str, real_library: RealLibrary, tmp_path: Path
) -> None:
    text = f"Walmart's total revenues for FY2025 were 680,985, {words}."
    wrong = make_answer(answer=[sentence(text, INCOME_STATEMENT, topic="total revenues")])
    kit = make_service(
        real_library,
        [
            tool_calls(read("Item 8", 2025)),
            answer_message(wrong),
            answer_message(make_answer(answer=[TOTAL], figures=[TOTAL_REVENUES.figures[1]])),
        ],
        tmp_path,
    )
    events = kit.ask("What was Walmart's total revenue in FY2025?", WALMART)

    shown = answered(events).answer
    first, second = kit.last()["check_results"]
    # the number stands in the statement, so the answer check of U2 alone would show it
    assert [(f["part"], f["reason"]) for f in first["failures"]] == [
        ("answer", "table_wrong_scale")
    ]
    assert second == {"failures": []}
    assert TOTAL_ROW in str(kit.model.calls[2].messages[-1].content)
    assert [s.text for s in shown.sentences] == [TOTAL.text]
    assert words not in " ".join(s.text for s in shown.sentences)


# AT-5: the budget that the model is told ----------------------------------------------------


def test_at5_the_budget_in_the_facts_follows_the_calls_that_were_made(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        real_library,
        [
            tool_calls(lookup("revenue", 2025)),
            tool_calls(read("Item 8", 2025)),
            answer_message(TOTAL_REVENUES),
        ],
        tmp_path,
        tool_call_limit=2,
    )
    event = answered(kit.ask("What was Walmart's total revenue in FY2025?", WALMART))

    assert budget_lines(kit) == [
        "- Tool calls you may make now: 2.",
        "- Tool calls you may make now: 1.",
        "- Tool calls you may make now: none. Write the answer from the evidence already found.",
    ]
    # used up, but nothing blocked: the answer is complete and carries no note of the limit
    assert not event.limit_reached and NOTE_LIMIT not in event.answer.notes
    assert len(event.answer.sentences) == 2 and len(event.answer.figures) == 2
    line = kit.last()
    assert (line["budget_used"], line["blocked_tool_calls"]) == (2, 0)


# AT-6: a calculation after a corrected evidence ID ------------------------------------------


def test_at6_a_calculation_runs_again_after_its_evidence_id_is_corrected(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        real_library,
        [
            tool_calls(lookup("capital_expenditure", 2025), lookup("operating_cash_flow", 2025)),
            tool_calls(calc("percent_of", SHARE_OPERANDS, [CAPEX.lower(), CASH_FLOW], "wrong")),
            tool_calls(calc("percent_of", SHARE_OPERANDS, [CAPEX, CASH_FLOW], "right")),
            answer_message(SHARE_ANSWER),
        ],
        tmp_path,
    )
    events = kit.ask("What share of operating cash flow went to capital expenditures?", WALMART)

    shown = answered(events).answer
    line = kit.last()
    calls = {c["call_id"]: (c["status"], c["error_code"]) for c in line["tool_calls"]}
    assert calls["wrong"] == ("error", "UNSUPPORTED_OPERAND") and calls["right"] == ("ok", None)
    assert line["repeated_tool_calls"] == 0 and line["anomalies"] == []
    assert shown.figures[0].display_value == "65.3%" and "65.26%" in shown.sentences[0].text


# AT-7: questions that the reports cannot answer ----------------------------------------------


def test_at7_advice_is_outside_the_reports(real_library: RealLibrary, tmp_path: Path) -> None:
    outside = make_answer(
        "outside_reports",
        answer=[sentence("Walmart stock will rise.", REVENUE)],
        suggestions=["What risks does the FY2025 report name?"],
    )
    kit = make_service(real_library, [answer_message(outside)], tmp_path)
    events = kit.ask("Should I buy Walmart stock now?", WALMART)

    shown = answered(events).answer
    assert kinds(events) == ["answer_check"] and kit.last()["tool_calls"] == []
    assert shown.scope == "outside_reports" and shown.notes == [NOTE_OUTSIDE]
    assert shown.sentences == [] and shown.figures == []
    assert shown.suggestions == ["What risks does the selected fiscal year report name?"]


def test_at7_a_fact_that_is_not_in_the_reports_is_named_as_missing(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    missing = make_answer(
        not_found=[AgentGap(topic="revenue from TikTok advertising in FY2025")],
        suggestions=[
            "What does the FY2025 report say about advertising?",
            "How did membership and other income change from the previous fiscal year?",
        ],
    )
    kit = make_service(
        real_library,
        [tool_calls(search("advertising revenue from TikTok", 2025)), answer_message(missing)],
        tmp_path,
    )
    events = kit.ask("How much revenue did Walmart earn from TikTok advertising?", WALMART)

    shown = answered(events).answer
    assert kinds(events) == ["search", "answer_check"]
    assert kit.last()["tool_calls"][0]["returned_ids"]  # the search ran and returned passages
    # no number and no reason is invented: the gap is named in plain words
    assert shown.sentences == [] and shown.figures == [] and shown.quotes == []
    assert shown.notes == [NOTE_NO_ANSWER]
    assert [gap.text for gap in shown.gaps] == [
        "No supported statement on revenue from TikTok advertising in the selected fiscal year."
    ]
    assert shown.suggestions == [
        "What does the selected fiscal year report say about advertising?",
        "How did membership and other income change from the previous fiscal year?",
    ]
    for text in [gap.text for gap in shown.gaps] + shown.suggestions:
        assert not re.search(r'\d|"', text), text
    assert kit.last()["second_attempt_used"] is False


# AT-8: one search for each selected year -----------------------------------------------------


def test_at8_a_question_about_two_years_searches_each_year(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    growth = sentence(
        "Revenue grew 5.0% from FY2024 to FY2025.", "CALC-001", topic="the growth of revenue"
    )

    def cell(year: int, amount: str, figure: str) -> AgentComparisonCell:
        text = f"Walmart filed revenue of {amount} for FY{year}."
        return AgentComparisonCell(
            fiscal_year=year, sentences=[sentence(text, figure, topic="the filed revenue")]
        )

    answer = make_answer(
        answer=[growth],
        figures=[make_figure("Revenue growth", "CALC-001")],
        comparison=[
            AgentComparisonRow(
                aspect="filed revenue",
                status="changed",
                cells=[
                    cell(2024, "$642.6 billion", REVENUE_2024),
                    cell(2025, "$674.5 billion", REVENUE),
                ],
            )
        ],
    )
    kit = make_service(
        real_library,
        [
            tool_calls(
                lookup("revenue", 2024),
                lookup("revenue", 2025),
                search("net sales growth", 2024),
                search("net sales growth", 2025),
            ),
            tool_calls(
                calc("percent_change", ["642637000000", "674538000000"], [REVENUE_2024, REVENUE])
            ),
            answer_message(answer),
        ],
        tmp_path,
    )
    events = kit.ask("How did Walmart's revenue change from FY2024 to FY2025?", WALMART_TWO_YEARS)

    shown = answered(events).answer
    # the facts of a comparison ask for a search of each selected year
    system = str(kit.model.calls[0].messages[0].content)
    assert "make at least one search_report call for each selected year" in system
    assert "Mode: comparison of 2 fiscal years." in system
    steps = [event.step for event in events if isinstance(event, StepEvent)]
    assert [
        (step.kind.value, step.fiscal_year) for step in steps if step.kind.value == "search"
    ] == [
        ("search", 2024),
        ("search", 2025),
    ]
    searches = [c for c in kit.last()["tool_calls"] if c["name"] == "search_report"]
    for call, year in zip(searches, (2024, 2025), strict=True):
        assert call["returned_ids"]
        assert all(i.startswith(f"WMT-FY{year}-") for i in call["returned_ids"])
    assert kit.last()["check_results"] == [{"failures": []}]
    (row,) = shown.comparison
    assert sorted(row.cells) == [2024, 2025] and all(row.cells[year] for year in (2024, 2025))
    assert shown.figures[0].display_value == "5.0%"


# AT-9: fewer model calls and fewer repeated texts for one question --------------------------


def test_at9_a_loop_of_repeated_calls_ends_after_two_refusals(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    """The first question of the second live check, as the model called the tools then: a
    calculation that nobody asked for, sent again after it was refused."""
    unasked: Any = calc("difference", ["674538000000", "680,985"], [REVENUE, INCOME_STATEMENT])
    kit = make_service(
        real_library,
        [
            tool_calls(lookup("revenue", 2025)),
            tool_calls(read("Item 8", 2025)),
            tool_calls(unasked),
            tool_calls(unasked),
            tool_calls(unasked),
            answer_message(TOTAL_REVENUES),
        ],
        tmp_path,
    )
    event = answered(kit.ask("What was Walmart's total revenue in FY2025?", WALMART))

    line = kit.last()
    assert [c["status"] for c in line["tool_calls"]] == [
        "ok",
        "ok",
        "error",
        "repeated",
        "repeated",
    ]
    # after the second refusal the request has no tools, so the model has to answer
    assert [len(call.tools) for call in kit.model.calls] == [4, 4, 4, 4, 4, 0]
    assert budget_lines(kit)[-1].startswith("- Tool calls you may make now: none.")
    assert line["anomalies"] == ["repeat stop used"] and line["model_calls"] == 6
    # five of ten calls are left for a second attempt, and the limit was not reached
    assert line["budget_used"] == 5 and not event.limit_reached
    assert [row.display_value for row in event.answer.figures] == ["$674.5 billion", "680,985"]


def test_at9_a_passage_that_is_already_in_the_conversation_is_sent_once(
    real_library: RealLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        real_library,
        [
            tool_calls(search("total revenues", 2025, "s1")),
            tool_calls(read("Item 7", 2025, "r1")),
            tool_calls(lookup("revenue", 2025, "f1")),
            answer_message(make_answer(answer=[FILED], figures=[make_figure("Revenue", REVENUE)])),
        ],
        tmp_path,
    )
    event = answered(kit.ask("What does Item 7 say about revenues?", WALMART))

    line = kit.last()
    found, section = (set(call["returned_ids"]) for call in line["tool_calls"][:2])
    again = found & section
    assert again
    sent = [str(m.content) for m in kit.model.calls[2].messages if isinstance(m, ToolMessage)]
    stored = [
        str(m.content)
        for m in kit.thread(event.conversation_id)
        if isinstance(m, ToolMessage) and m.tool_call_id in ("s1", "r1")
    ]
    assert sent[1].count(REPEATED_PASSAGE_TEXT) == len(again)
    assert all(f"[{evidence_id}]" in sent[1] for evidence_id in section)
    # the request is shorter than the thread, and the thread keeps every text
    assert sum(map(len, sent)) < sum(map(len, stored))
    assert all(REPEATED_PASSAGE_TEXT not in text for text in stored)
