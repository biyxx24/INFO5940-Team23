"""The question service after change request UC-7 (IT-44 to IT-53).

The budget of tool calls that the model is told before every request, a corrected evidence
ID, the table guard on the four cells of an invented income statement, a table number that
is corrected instead of left out, the stop after refused repeats, and a passage that is
sent once. Every test runs offline, with the recording fake model, the real tools, and the
real answer check.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import ToolMessage

from reporttrace.agent.checking import NOTE_LIMIT
from reporttrace.agent.middleware import REPEATED_PASSAGE_TEXT
from reporttrace.domain import Selection
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.custom_library import CustomLibrary, build_custom_library, filed
from tests.fakes.fake_index import FakePassageIndex
from tests.fakes.library import SampleLibrary, build_sample_library
from tests.fakes.question_service import (
    GOOD,
    ONE_YEAR,
    REV24,
    REV25,
    SUPPORTED,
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
from tests.fakes.statements import (
    COST_OF_SALES_2025,
    INCOME_ID,
    NET_SALES_2025,
    TICKER,
    TOTAL_REVENUES_2024,
    TOTAL_REVENUES_2025,
    statement_passages,
)

ACME = Selection(TICKER, (2025,))
TOTAL_ROW = (
    f"Table row in the evidence: [{INCOME_ID}] Total revenues 4,882 4,565 4,156 "
    "(columns: 2025, 2024, 2023; Amounts in millions, except per share data)"
)


@pytest.fixture(scope="module")
def library(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SampleLibrary]:
    lib = build_sample_library(Path(tmp_path_factory.mktemp("library")))
    yield lib
    lib.close()


@pytest.fixture(scope="module")
def acme(tmp_path_factory: pytest.TempPathFactory) -> Iterator[CustomLibrary]:
    lib = build_custom_library(
        Path(tmp_path_factory.mktemp("acme")),
        TICKER,
        [2024, 2025],
        figures=[filed(TICKER, "revenue", 2025, 2025, "4820000000", filed_label="Net sales")],
        passages=statement_passages(),
    )
    yield lib
    lib.close()


def acme_service(acme: CustomLibrary, items: list[Any], tmp_path: Path) -> ServiceKit:
    return make_service(acme, items, tmp_path, index=FakePassageIndex(statement_passages()))


def budget_lines(kit: ServiceKit) -> list[str]:
    """The budget line of the facts block in each model request of the last question."""
    lines = []
    for call in kit.model.calls:
        system = str(call.messages[0].content)
        lines.append(system[system.rindex("- Tool calls you may make now:") :].strip())
    return lines


def total_answer(number: str, quoted: str | None = None) -> Any:
    """An answer that gives ``number`` as the total revenues of FY2025."""
    text = f"Acme's total revenues for FY2025 were {number}, in millions of dollars."
    return make_answer(
        answer=[sentence(text, INCOME_ID, topic="total revenues")],
        figures=[make_figure("Total revenues", INCOME_ID, quoted or number)],
    )


# --- The budget that the model is told (BR-U3-99, BR-U3-100) -------------------------------


def test_it44_the_budget_in_the_facts_goes_from_two_to_one_to_none(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025)),
            tool_calls(lookup("net_income", 2025)),
            answer_message(GOOD),
        ],
        tmp_path,
        tool_call_limit=2,
    )
    events = kit.ask("What were revenue and net income?", ONE_YEAR)

    answer = answered(events)
    none_left = (
        "- Tool calls you may make now: none. Write the answer from the evidence already found."
    )
    assert budget_lines(kit) == [
        "- Tool calls you may make now: 2.",
        "- Tool calls you may make now: 1.",
        none_left,
    ]
    # the budget was used up exactly and no call was blocked: the model answered from the
    # evidence, the tools stayed bound, and the limit was not reached (BR-U3-9, BR-U3-10)
    assert [len(call.tools) for call in kit.model.calls] == [4, 4, 4]
    assert kinds(events) == ["figure_lookup", "figure_lookup", "answer_check"]
    assert not answer.limit_reached and NOTE_LIMIT not in answer.answer.notes
    assert [s.text for s in answer.answer.sentences] == [SUPPORTED.text]
    line = kit.last()
    assert (line["budget_used"], line["blocked_tool_calls"], line["limit_reached"]) == (2, 0, False)


def test_it45_a_call_after_the_budget_is_used_up_is_blocked_and_noted(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025)),
            tool_calls(lookup("net_income", 2025)),
            tool_calls(lookup("revenue", 2024, "late")),
            answer_message(GOOD),
        ],
        tmp_path,
        tool_call_limit=2,
    )
    events = kit.ask("What were revenue and net income?", ONE_YEAR)

    answer = answered(events)
    assert [line.split(": ")[1][:4] for line in budget_lines(kit)] == ["2.", "1.", "none", "none"]
    # told that no call is left, the model asked for one more: only now is a call blocked, the
    # tools are taken out, and the answer carries the note of the limit
    assert [len(call.tools) for call in kit.model.calls] == [4, 4, 4, 0]
    assert kinds(events) == ["figure_lookup", "figure_lookup", "limit_reached", "answer_check"]
    assert answer.limit_reached and NOTE_LIMIT in answer.answer.notes
    line = kit.last()
    assert (line["budget_used"], line["blocked_tool_calls"], line["limit_reached"]) == (2, 1, True)
    assert [c["status"] for c in line["tool_calls"]] == ["ok", "ok", "blocked"]


def test_it46_two_attempts_share_the_budget_and_each_request_shows_what_is_left(
    library: SampleLibrary, tmp_path: Path
) -> None:
    unsupported = make_answer(
        answer=[SUPPORTED, sentence("Revenue grew 12.5% from FY2024.", REV25, topic="growth")]
    )
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025)),
            answer_message(unsupported),
            tool_calls(lookup("revenue", 2024)),
            tool_calls(lookup("net_income", 2025)),
            answer_message(GOOD),
        ],
        tmp_path,
        tool_call_limit=3,
    )
    events = kit.ask()

    answered(events)
    assert [line.split(": ")[1][:4] for line in budget_lines(kit)] == [
        "3.",
        "2.",  # attempt 1 after its call
        "2.",  # attempt 2 starts with what is left
        "1.",
        "none",
    ]
    retry = str(kit.model.calls[2].messages[-1].content)
    assert retry.startswith("[Answer check]") and not re.search(r"\d more tool calls", retry)
    assert kit.last()["budget_used"] == 3 and not kit.last()["limit_reached"]


# --- A corrected evidence ID (BR-U3-98) ----------------------------------------------------


def test_it47_a_calculation_with_a_corrected_evidence_id_runs_and_is_shown(
    library: SampleLibrary, tmp_path: Path
) -> None:
    operands = ["391035000000", "414530000000"]
    growth = sentence(
        "Revenue grew 6.0% from FY2024 to FY2025.", "CALC-001", topic="the growth of revenue"
    )
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2024), lookup("revenue", 2025)),
            tool_calls(calc("percent_change", operands, [REV24.lower(), REV25], "wrong")),
            tool_calls(calc("percent_change", operands, [REV24, REV25], "right")),
            answer_message(
                make_answer(answer=[growth], figures=[make_figure("Revenue growth", "CALC-001")])
            ),
        ],
        tmp_path,
    )
    events = kit.ask("How much did revenue grow?")

    shown = answered(events).answer
    assert kinds(events) == [
        "figure_lookup",
        "figure_lookup",
        "calculation",
        "tool_error",
        "calculation",
        "answer_check",
    ]
    line = kit.last()
    calls = {c["call_id"]: (c["status"], c["error_code"]) for c in line["tool_calls"]}
    assert calls["wrong"] == ("error", "UNSUPPORTED_OPERAND")
    assert calls["right"] == ("ok", None)
    # the corrected call is not a repeat, and it gave the calculation that is shown
    assert line["repeated_tool_calls"] == 0 and line["budget_used"] == 4
    assert [s.text for s in shown.sentences] == [growth.text]
    (row,) = shown.figures
    assert (row.source_id, row.display_value) == ("CALC-001", "6.0%")


# --- The four cells of a statement (BR-U3-103, BR-U3-104) ----------------------------------


def test_it48_the_total_revenues_of_the_report_year_are_quoted_and_shown(
    acme: CustomLibrary, tmp_path: Path
) -> None:
    kit = acme_service(
        acme,
        [tool_calls(read("Item 8", 2025)), answer_message(total_answer(TOTAL_REVENUES_2025))],
        tmp_path,
    )
    events = kit.ask("What were Acme's total revenues in FY2025?", ACME)

    shown = answered(events).answer
    assert kinds(events) == ["read_section", "answer_check"]
    assert [s.text for s in shown.sentences] == [
        "Acme's total revenues for FY2025 were 4,882, in millions of dollars."
    ]
    (row,) = shown.figures
    assert (row.label, row.fiscal_year, row.display_value) == ("Total revenues", 2025, "4,882")
    assert row.quoted and row.source_id == INCOME_ID and row.source_report == 2025
    assert kit.last()["check_results"] == [{"failures": []}] and shown.gaps == []


WRONG_CELLS = [
    # (the number given as the FY2025 total revenues, as quoted, the reason of the guard)
    pytest.param(TOTAL_REVENUES_2024, None, "table_wrong_year", id="the-total-of-another-year"),
    pytest.param(NET_SALES_2025, f"$ {NET_SALES_2025}", "table_wrong_row", id="net-sales"),
    pytest.param(COST_OF_SALES_2025, None, "table_wrong_row", id="cost-of-sales"),
]


@pytest.mark.parametrize(("number", "quoted", "reason"), WRONG_CELLS)
def test_it49_another_cell_is_refused_and_corrected_from_its_row(
    number: str, quoted: str | None, reason: str, acme: CustomLibrary, tmp_path: Path
) -> None:
    kit = acme_service(
        acme,
        [
            tool_calls(read("Item 8", 2025)),
            answer_message(total_answer(number, quoted)),
            answer_message(total_answer(TOTAL_REVENUES_2025)),
        ],
        tmp_path,
    )
    events = kit.ask("What were Acme's total revenues in FY2025?", ACME)

    shown = answered(events).answer
    assert kinds(events) == ["read_section", "answer_check", "second_attempt", "answer_check"]
    line = kit.last()
    first, second = line["check_results"]
    assert [(f["part"], f["reason"]) for f in first["failures"]] == [
        ("answer", reason),
        ("figures", reason),
    ]
    assert second == {"failures": []}
    # the retry message gives the row of the wrong number and the row that was named
    retry = str(kit.model.calls[2].messages[-1].content)
    assert TOTAL_ROW in retry and retry.count("Table row in the evidence") <= 4
    # the corrected number is shown; the wrong one is nowhere in the shown answer
    assert [row.display_value for row in shown.figures] == ["4,882"]
    assert number not in " ".join(s.text for s in shown.sentences)
    assert line["second_attempt_reason"] == "check_failed" and line["budget_used"] == 1


@pytest.mark.parametrize(("number", "quoted", "reason"), WRONG_CELLS)
def test_it50_a_wrong_cell_that_is_not_corrected_is_never_shown(
    number: str, quoted: str | None, reason: str, acme: CustomLibrary, tmp_path: Path
) -> None:
    wrong = total_answer(number, quoted)
    kit = acme_service(
        acme,
        [tool_calls(read("Item 8", 2025)), answer_message(wrong), answer_message(wrong)],
        tmp_path,
    )
    events = kit.ask("What were Acme's total revenues in FY2025?", ACME)

    shown = answered(events).answer
    assert shown.sentences == [] and shown.figures == []
    assert [gap.text for gap in shown.gaps] == [
        "No supported statement on total revenues.",
        "No supported statement on Total revenues.",
    ]
    assert "No supported answer was found in the selected reports." in shown.notes
    line = kit.last()
    assert [(item["part"], item["reason"]) for item in line["removed"]] == [
        ("answer", reason),
        ("figures", reason),
    ]
    assert line["removed_statement_count"] == 2 and line["failures_per_attempt"] == [2, 2]
    assert number not in str(line["final_answer"])


def test_it51_each_cell_is_shown_under_its_own_row_and_year(
    acme: CustomLibrary, tmp_path: Path
) -> None:
    answer = make_answer(
        answer=[
            sentence(
                f"Net sales were {NET_SALES_2025} and cost of sales was {COST_OF_SALES_2025}, "
                "in millions of dollars, in FY2025.",
                INCOME_ID,
                topic="net sales and cost of sales",
            ),
            sentence(
                f"Total revenues were {TOTAL_REVENUES_2025} in FY2025, up from "
                f"{TOTAL_REVENUES_2024} in FY2024, in millions of dollars.",
                INCOME_ID,
                topic="total revenues",
            ),
        ],
        figures=[
            make_figure("Net sales", INCOME_ID, f"$ {NET_SALES_2025}"),
            make_figure("Cost of sales", INCOME_ID, COST_OF_SALES_2025),
            make_figure("Total revenues", INCOME_ID, TOTAL_REVENUES_2025),
        ],
    )
    kit = acme_service(acme, [tool_calls(read("Item 8", 2025)), answer_message(answer)], tmp_path)
    shown = answered(kit.ask("What does the income statement show?", ACME)).answer

    assert len(shown.sentences) == 2 and kit.last()["check_results"] == [{"failures": []}]
    assert [(row.label, row.display_value) for row in shown.figures] == [
        ("Net sales", "$ 4,820"),
        ("Cost of sales", "3,610"),
        ("Total revenues", "4,882"),
    ]


# --- A table number is corrected, not left out (BR-U3-105) ----------------------------------


def test_it52_a_number_in_another_scale_is_corrected_from_the_row_of_the_table(
    acme: CustomLibrary, tmp_path: Path
) -> None:
    converted = make_answer(
        answer=[
            sentence(
                "Acme's total revenues for FY2025 were $4.882 billion.",
                INCOME_ID,
                topic="total revenues",
            )
        ],
        figures=[make_figure("Total revenues", INCOME_ID, "$4.882 billion")],
    )
    kit = acme_service(
        acme,
        [
            tool_calls(read("Item 8", 2025)),
            answer_message(converted),
            answer_message(total_answer(TOTAL_REVENUES_2025)),
        ],
        tmp_path,
    )
    events = kit.ask("What were Acme's total revenues in FY2025?", ACME)

    shown = answered(events).answer
    first = kit.last()["check_results"][0]["failures"]
    assert [(f["part"], f["reason"]) for f in first] == [
        ("answer", "unsupported_number"),
        ("figures", "unsupported_figure"),
    ]
    retry = str(kit.model.calls[2].messages[-1].content)
    assert TOTAL_ROW in retry and retry.count(TOTAL_ROW) == 1
    assert "keep the item: write the number exactly as its row writes it" in retry
    assert "a figure the user asked for that the evidence holds is corrected, not left out" in retry
    # the second attempt needed no tool call, and the figure the user asked for is shown
    assert kinds(events) == ["read_section", "answer_check", "second_attempt", "answer_check"]
    assert [row.display_value for row in shown.figures] == ["4,882"] and shown.gaps == []


def test_it55_a_wrong_scale_word_is_refused_and_corrected_from_the_heading(
    acme: CustomLibrary, tmp_path: Path
) -> None:
    def stated(words: str) -> Any:
        text = f"Acme's total revenues for FY2025 were {TOTAL_REVENUES_2025}, {words}."
        return make_answer(answer=[sentence(text, INCOME_ID, topic="total revenues")])

    kit = acme_service(
        acme,
        [
            tool_calls(read("Item 8", 2025)),
            answer_message(stated("in thousands of dollars")),
            answer_message(stated("in millions of dollars")),
        ],
        tmp_path,
    )
    events = kit.ask("What were Acme's total revenues in FY2025?", ACME)

    shown = answered(events).answer
    first, second = kit.last()["check_results"]
    # the number stands in the cited passage, so only the table guard of U3 refuses it
    assert [(f["part"], f["reason"]) for f in first["failures"]] == [
        ("answer", "table_wrong_scale")
    ]
    assert second == {"failures": []}
    retry = str(kit.model.calls[2].messages[-1].content)
    assert "another scale than the heading of the cited table" in retry and TOTAL_ROW in retry
    assert [s.text for s in shown.sentences] == [
        "Acme's total revenues for FY2025 were 4,882, in millions of dollars."
    ]

    # not corrected, the statement is not shown at all
    wrong = stated("in billions of dollars")
    kit = acme_service(
        acme,
        [tool_calls(read("Item 8", 2025)), answer_message(wrong), answer_message(wrong)],
        tmp_path,
    )
    shown = answered(kit.ask("What were Acme's total revenues in FY2025?", ACME)).answer
    assert shown.sentences == [] and [gap.text for gap in shown.gaps] == [
        "No supported statement on total revenues."
    ]
    assert {item["reason"] for item in kit.last()["removed"]} == {"table_wrong_scale"}


# --- Fewer model calls and fewer repeated texts (BR-U3-101, BR-U3-102) ----------------------


def test_it53_after_two_refused_repeats_the_tools_are_taken_out_and_the_answer_is_shown(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a")),
            tool_calls(lookup("revenue", 2025, "b")),
            tool_calls(lookup("revenue", 2025, "c")),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    events = kit.ask("What was revenue?", ONE_YEAR)

    answer = answered(events)
    assert [len(call.tools) for call in kit.model.calls] == [4, 4, 4, 0]
    assert budget_lines(kit)[-1].startswith("- Tool calls you may make now: none.")
    # the refused repeat tells the model what to do instead
    refusals = [
        str(m.content)
        for m in kit.model.calls[2].messages
        if isinstance(m, ToolMessage) and m.status == "error"
    ]
    assert refusals and all("Do not send it again" in text for text in refusals)
    line = kit.last()
    assert line["anomalies"] == ["repeat stop used"] and line["repeated_tool_calls"] == 2
    # it is not the limit of tool calls: nothing was blocked, and no note is shown
    assert not answer.limit_reached and line["blocked_tool_calls"] == 0
    assert [s.text for s in answer.answer.sentences] == [SUPPORTED.text]


def test_it54_a_passage_returned_twice_is_sent_to_the_model_once(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(search("net sales", 2025, "s1")),
            tool_calls(read("Item 7", 2025, "r1")),
            tool_calls(lookup("revenue", 2025, "f1")),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    event = answered(kit.ask("How did net sales change?", ONE_YEAR))

    line = kit.last()
    found, section, _ = (set(call["returned_ids"]) for call in line["tool_calls"])
    again = found & section
    assert again  # the search and the section share passages
    request = kit.model.calls[2].messages
    first, second = (str(m.content) for m in request if isinstance(m, ToolMessage))
    # every ID is in the request, and each text only once
    assert all(f"[{evidence_id}]" in second for evidence_id in section)
    assert second.count(REPEATED_PASSAGE_TEXT) == len(again)
    assert REPEATED_PASSAGE_TEXT not in first
    # the thread and the evidence record keep the full results
    stored = [
        str(m.content)
        for m in kit.thread(event.conversation_id)
        if isinstance(m, ToolMessage) and m.tool_call_id == "r1"
    ]
    assert stored and REPEATED_PASSAGE_TEXT not in stored[0]
    assert len(second) < len(stored[0])
    assert set(kit.evidence_ids(event.conversation_id)) >= found | section
