"""The question service end to end, without a network (IT-1 to IT-34).

Each test runs the real service with the real agent loop, the four real tools, the real
answer check, and the real run log, on the sample library or on a custom library of UC-3.
Only the model is scripted: the recording fake answers on the production path, bound with
the strict ``AgentAnswer`` schema.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from reporttrace.agent.answer_schema import AgentComparisonCell, AgentComparisonRow, AgentGap
from reporttrace.agent.checking import NOTE_LIMIT, NOTE_NO_ANSWER, NOTE_OUTSIDE
from reporttrace.agent.prompts import render_checked_answer
from reporttrace.agent.service import ERROR_MESSAGES
from reporttrace.domain import AnswerEvent, ErrorEvent, QuestionEvent, Selection, StepEvent
from reporttrace.tools.find_financial_data import USE_MOST_RECENT_REPORT
from tests.conftest import TEST_KEY
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.custom_library import CustomLibrary, build_custom_library, filed
from tests.fakes.fake_index import FakePassageIndex
from tests.fakes.library import SampleLibrary, build_sample_library
from tests.fakes.question_service import (
    BAD,
    BASE_URL,
    BOTH_YEARS,
    GOOD,
    NETINC24,
    NETINC25,
    ONE_YEAR,
    OUTSIDE,
    REV24,
    REV25,
    SEC_STRING,
    SUPPORTED,
    FailingStore,
    PausingStore,
    ServiceKit,
    answered,
    calc,
    failed,
    kinds,
    lookup,
    make_service,
    one_good_question,
    read,
    search,
    sentence,
)
from tests.fakes.recording_model import answer_message, text_message, tool_calls

ITEM7_25 = "AAPL-FY2025-ITEM7-0000"
CONTRACT_REVENUE = "Revenue from Contract with Customer, Excluding Assessed Tax"

# Ten different calls that all run on the sample library.
TEN_CALLS = [
    lookup(item, year)
    for item in ("revenue", "net_income", "eps_diluted", "total_assets", "research_and_development")
    for year in (2024, 2025)
]


def searches(count: int, year: int = 2025, start: int = 0) -> list[tuple[Any, ...]]:
    """Different searches, so that none of them is a repeated call."""
    words = ["net sales", "gross margin", "services", "liquidity", "risk", "iPhone", "notes"]
    return [search(f"{words[i % len(words)]} {i}", year) for i in range(start, start + count)]


@pytest.fixture(scope="module")
def library(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SampleLibrary]:
    lib = build_sample_library(Path(tmp_path_factory.mktemp("library")))
    yield lib
    lib.close()


def steps_of(events: list[QuestionEvent]) -> list[StepEvent]:
    return [event for event in events if isinstance(event, StepEvent)]


def sent_text(kit: ServiceKit, call: int) -> str:
    """Everything the model was sent in one call, as one text."""
    return "\n".join(str(message.content) for message in kit.model.calls[call].messages)


# --- One year and several steps ------------------------------------------------------------


def test_it1_a_single_year_question_with_search_lookup_and_calculation(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(search("net sales", 2025)),
            tool_calls(lookup("revenue", 2025), lookup("net_income", 2025)),
            tool_calls(calc("percent_of", ["101050000000", "414530000000"], [NETINC25, REV25])),
            answer_message(
                make_answer(
                    answer=[
                        SUPPORTED,
                        sentence("Net income was 24.4% of revenue in FY2025.", "CALC-001"),
                    ],
                    figures=[make_figure("Revenue", REV25)],
                )
            ),
        ],
        tmp_path,
    )
    events = kit.ask("What was revenue in FY2025, and how much of it was net income?", ONE_YEAR)

    answer = answered(events)
    assert kinds(events) == [
        "search",
        "figure_lookup",
        "figure_lookup",
        "calculation",
        "answer_check",
    ]
    assert [step.description for step in answer.steps] == [
        'Searching the FY2025 annual report for information on "net sales".',
        "Retrieving reported revenue for FY2025.",
        "Retrieving reported net income for FY2025.",
        "Calculating net income as a percentage of revenue for FY2025.",
        "Verifying citations and financial figures against the evidence.",
    ]
    assert [s.text for s in answer.answer.sentences] == [
        SUPPORTED.text,
        "Net income was 24.4% of revenue in FY2025.",
    ]
    assert answer.answer.scope == "answered" and answer.answer.gaps == []
    (line,) = kit.lines()
    assert line["status"] == "answered" and line["failures_per_attempt"] == [0]
    assert line["executed_tool_calls"] == 4 and line["model_calls"] == 4
    assert [call["name"] for call in line["tool_calls"]] == [
        "search_report",
        "find_financial_data",
        "find_financial_data",
        "calculate",
    ]


def test_it2_after_a_search_that_finds_nothing_useful_it_searches_again(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(search("zzzz qqqq", 2025, "first")),
            tool_calls(search("total net sales", 2025, "second")),
            answer_message(
                make_answer(answer=[sentence("Total net sales increased 6%.", ITEM7_25)])
            ),
        ],
        tmp_path,
        index=FakePassageIndex.with_sample_passages(),
    )
    events = kit.ask(selection=ONE_YEAR)

    answered(events)
    assert kinds(events) == ["search", "search", "answer_check"]
    calls = kit.last()["tool_calls"]
    assert [(c["call_id"], c["status"]) for c in calls] == [("first", "ok"), ("second", "ok")]
    # nothing matched the first words; the passage that answers is the top hit of the second
    assert calls[0]["returned_ids"][0] != ITEM7_25 and calls[1]["returned_ids"][0] == ITEM7_25
    assert kit.last()["repeated_tool_calls"] == 0


def test_it3_the_eleventh_call_is_blocked_and_an_answer_follows(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(*TEN_CALLS),
            tool_calls(search("gross margin", 2025, "eleventh")),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    events = kit.ask()

    answer = answered(events)
    assert kinds(events).count("figure_lookup") == 10
    assert kinds(events)[-2:] == ["limit_reached", "answer_check"]
    assert answer.limit_reached and NOTE_LIMIT in answer.answer.notes
    # the model call after the block has no tools bound
    assert kit.model.calls[1].tools != [] and kit.model.calls[2].tools == []
    line = kit.last()
    assert line["tool_calls"][-1]["call_id"] == "eleventh"
    assert line["tool_calls"][-1]["status"] == "blocked"
    assert (line["executed_tool_calls"], line["blocked_tool_calls"], line["budget_used"]) == (
        10,
        1,
        10,
    )


def test_it4_a_year_that_is_not_selected_is_a_step_and_the_agent_goes_on(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [tool_calls(search("net sales", 2023)), *one_good_question()],
        tmp_path,
    )
    events = kit.ask(selection=ONE_YEAR)

    answered(events)
    assert kinds(events) == ["search", "tool_error", "figure_lookup", "answer_check"]
    assert steps_of(events)[1].step.description == "FY2023 is not one of the selected years."
    # the error went back to the model as a tool message
    error = [m for m in kit.model.calls[1].messages if isinstance(m, ToolMessage)]
    assert len(error) == 1 and str(error[0].content).startswith("YEAR_NOT_SELECTED")
    assert kit.last()["tool_calls"][0]["error_code"] == "YEAR_NOT_SELECTED"


def test_it5_a_model_failure_gives_an_error_with_the_steps_and_a_roll_back(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [*one_good_question(), tool_calls(lookup("net_income", 2025)), RuntimeError("down")],
        tmp_path,
    )
    cid = answered(kit.ask()).conversation_id
    thread = kit.message_ids(cid)

    events = kit.ask("And net income?", conversation_id=cid)

    error = failed(events, "MODEL_ERROR")
    assert not any(isinstance(event, AnswerEvent) for event in events)
    assert [step.kind.value for step in error.steps] == kinds(events) == ["figure_lookup"]
    assert kit.message_ids(cid) == thread and kit.evidence_ids(cid) == [REV25]
    assert [line["status"] for line in kit.lines()] == ["answered", "error"]


# --- Conversations ----------------------------------------------------------------------------


def test_it6_a_follow_up_sees_the_first_question_and_its_checked_answer(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(library, [*one_good_question(), answer_message(GOOD)], tmp_path)
    first = answered(kit.ask("What was revenue in FY2025?"))
    answered(kit.ask("Say that again.", conversation_id=first.conversation_id))

    messages = kit.model.calls[-1].messages
    humans = [str(m.content) for m in messages if isinstance(m, HumanMessage)]
    assert humans == ["What was revenue in FY2025?", "Say that again."]
    shown = [m for m in messages if isinstance(m, AIMessage) and not m.tool_calls]
    assert [str(m.content) for m in shown] == [render_checked_answer(first.answer)]


def test_it7_a_follow_up_cites_a_figure_of_the_first_question_without_a_tool(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(library, [*one_good_question(), answer_message(GOOD)], tmp_path)
    cid = answered(kit.ask()).conversation_id

    events = kit.ask("Repeat the revenue figure.", conversation_id=cid)

    answer = answered(events)
    assert kinds(events) == ["answer_check"]
    assert [s.citations for s in answer.answer.sentences] == [[REV25]]
    line = kit.last()
    assert line["tool_calls"] == [] and line["failures_per_attempt"] == [0]


def test_it8_a_new_service_does_not_know_an_old_id(library: SampleLibrary, tmp_path: Path) -> None:
    before = make_service(library, one_good_question(), tmp_path / "before")
    cid = answered(before.ask()).conversation_id
    after = make_service(library, [answer_message(OUTSIDE)], tmp_path / "after")

    answer = answered(after.ask("And now?", conversation_id=cid))

    assert answer.conversation_id != cid and after.registry.get(cid) is None
    assert [m.type for m in after.model.calls[0].messages] == ["system", "human"]


def test_it9_a_change_of_selection_starts_an_empty_conversation(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library, [*one_good_question(), answer_message(GOOD), answer_message(GOOD)], tmp_path
    )
    cid = answered(kit.ask()).conversation_id

    # the old figure ID is cited in the new conversation without looking it up again
    answer = answered(kit.ask("And for one year?", selection=ONE_YEAR, conversation_id=cid))

    assert answer.conversation_id != cid and answer.selection == ONE_YEAR
    assert kit.evidence_ids(answer.conversation_id) == []
    assert [m.type for m in kit.model.calls[2].messages] == ["system", "human"]
    assert answer.answer.sentences == [] and NOTE_NO_ANSWER in answer.answer.notes
    line = kit.last()
    # the sentence and the figure row both cite the old ID, in both attempts
    assert line["failures_per_attempt"] == [2, 2]
    assert {item["reason"] for item in line["removed"]} == {
        "no_valid_citation",
        "unsupported_figure",
    }


def test_it10_changing_back_starts_a_new_conversation_again(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(library, [answer_message(OUTSIDE)] * 3, tmp_path)
    first = answered(kit.ask()).conversation_id
    second = answered(kit.ask(selection=ONE_YEAR, conversation_id=first)).conversation_id
    third = answered(kit.ask(selection=BOTH_YEARS, conversation_id=second)).conversation_id

    assert len({first, second, third}) == 3
    assert kit.registry.get(first) is None and kit.registry.get(second) is None
    assert [m.type for m in kit.model.calls[2].messages] == ["system", "human"]


# --- Comparison ---------------------------------------------------------------------------


def revenue_row() -> AgentComparisonRow:
    return AgentComparisonRow(
        aspect="Revenue",
        status="changed",
        cells=[
            AgentComparisonCell(
                fiscal_year=2024,
                sentences=[sentence("Revenue was $391.0 billion in FY2024.", REV24)],
            ),
            AgentComparisonCell(
                fiscal_year=2025,
                sentences=[sentence("Revenue was $414.5 billion in FY2025.", REV25)],
            ),
        ],
    )


def test_it11_a_comparison_searches_each_year_and_builds_rows(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(search("net sales", 2024), search("net sales", 2025)),
            tool_calls(lookup("revenue", 2024), lookup("revenue", 2025)),
            answer_message(make_answer(answer=[SUPPORTED], comparison=[revenue_row()])),
        ],
        tmp_path,
    )
    events = kit.ask("How did revenue change?")

    answer = answered(events)
    search_years = [e.step.fiscal_year for e in steps_of(events) if e.step.kind.value == "search"]
    assert search_years == [2024, 2025]
    (row,) = answer.answer.comparison
    assert row.aspect == "Revenue" and row.status == "changed"
    assert {year: [s.text for s in cell] for year, cell in row.cells.items()} == {
        2024: ["Revenue was $391.0 billion in FY2024."],
        2025: ["Revenue was $414.5 billion in FY2025."],
    }


# --- The check and the second attempt -----------------------------------------------------


def test_it12_an_unsupported_number_gives_one_second_attempt(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025)),
            answer_message(BAD),
            tool_calls(lookup("revenue", 2024)),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    events = kit.ask()

    answer = answered(events)
    assert kinds(events) == [
        "figure_lookup",
        "answer_check",
        "second_attempt",
        "figure_lookup",
        "answer_check",
    ]
    assert [step.index for step in answer.steps] == [1, 2, 3, 4, 5]
    assert answer.steps[2].description == (
        "Some statements could not be verified against the evidence; revising the answer."
    )
    # attempt 2 runs with 10 minus the calls run
    assert "Tool calls you may make now: 9." in str(kit.model.calls[2].messages[0].content)
    retry = str(kit.model.calls[2].messages[-1].content)
    assert "unsupported" not in retry and "does not match any cited figure" in retry
    assert retry.endswith("the facts of the system message give the number of calls that are left.")
    assert [s.text for s in answer.answer.sentences] == [SUPPORTED.text]
    line = kit.last()
    assert [c["attempt"] for c in line["tool_calls"]] == [1, 2]
    assert line["failures_per_attempt"] == [1, 0] and line["second_attempt_reason"] == (
        "check_failed"
    )


def test_it13_after_ten_calls_attempt_two_has_no_tools_and_runs_none(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(*TEN_CALLS),
            answer_message(BAD),
            # a model that asks for a tool all the same: the call is blocked, nothing runs
            tool_calls(search("gross margin", 2025, "late")),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    events = kit.ask()

    answered(events)
    assert kit.model.calls[2].tools == [] and kit.model.calls[3].tools == []
    assert "Tool calls you may make now: none" in str(kit.model.calls[2].messages[0].content)
    after = kinds(events)[kinds(events).index("second_attempt") :]
    assert after == ["second_attempt", "limit_reached", "answer_check"]
    line = kit.last()
    assert line["executed_tool_calls"] == 10 and line["budget_used"] == 10
    assert [(c["call_id"], c["status"], c["attempt"]) for c in line["tool_calls"][10:]] == [
        ("late", "blocked", 2)
    ]


def test_it14_what_fails_twice_is_removed_and_becomes_a_gap(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [tool_calls(lookup("revenue", 2025)), answer_message(BAD), answer_message(BAD)],
        tmp_path,
    )
    events = kit.ask()

    answer = answered(events)
    assert len(kit.model.calls) == 3  # no third model run
    assert [s.text for s in answer.answer.sentences] == [SUPPORTED.text]
    assert [gap.text for gap in answer.answer.gaps] == [
        "No supported statement on the growth of revenue."
    ]
    assert "12.5%" not in repr(answer) and "12.5%" not in repr(events)
    (removed,) = kit.last()["removed"]
    assert removed["text"] == "Revenue grew 12.5% from FY2024." and removed["attempt"] == 2


def test_it15_not_found_topics_become_gap_lines(library: SampleLibrary, tmp_path: Path) -> None:
    gaps = [AgentGap(topic="the drivers of gross margin"), AgentGap(topic="segment results")]
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025)),
            answer_message(make_answer(answer=[SUPPORTED], not_found=gaps)),
        ],
        tmp_path,
    )
    answer = answered(kit.ask())
    assert [gap.text for gap in answer.answer.gaps] == [
        "No supported statement on the drivers of gross margin.",
        "No supported statement on segment results.",
    ]


# --- Scope ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "Should I buy this stock now?",
        "What will the stock price be next year?",
        "What is the latest news about the company?",
    ],
)
def test_it16_advice_prices_and_news_are_outside_the_reports(
    question: str, library: SampleLibrary, tmp_path: Path
) -> None:
    outside = make_answer(
        "outside_reports",
        answer=[sentence("The stock will rise.", REV25)],
        figures=[make_figure("Price", REV25)],
        suggestions=[
            "What drove revenue in this fiscal year?",
            "Which risks does the report name?",
            "What does the report say about liquidity?",
            "Why did revenue reach $5 billion?",
        ],
    )
    kit = make_service(library, [answer_message(outside)], tmp_path)
    events = kit.ask(question, ONE_YEAR)

    shown = answered(events).answer
    assert kinds(events) == ["answer_check"] and kit.last()["tool_calls"] == []
    assert shown.scope == "outside_reports" and shown.notes == [NOTE_OUTSIDE]
    assert shown.sentences == [] and shown.figures == [] and shown.quotes == []
    assert shown.suggestions == [
        "What drove revenue in this fiscal year?",
        "Which risks does the report name?",
        "What does the report say about liquidity?",
    ]
    assert {item["reason"] for item in kit.last()["removed"]} == {
        "outside_scope",
        "suggestion_with_claim",
    }


def test_it17_another_company_is_named_with_the_selected_ticker(
    library: SampleLibrary, tmp_path: Path
) -> None:
    change = "To ask about another company, change the selection."
    other = make_answer(
        "other_company", suggestions=[change, "What drove revenue in this fiscal year?"]
    )
    kit = make_service(library, [answer_message(other)], tmp_path)
    shown = answered(kit.ask("What was Microsoft's revenue?", ONE_YEAR)).answer

    assert shown.scope == "other_company"
    assert shown.notes == ["The selection covers AAPL only."]
    assert shown.suggestions[0] == change
    assert change in str(kit.model.calls[0].messages[0].content)


# --- Figures that cannot be compared ----------------------------------------------------------


@pytest.fixture
def nvidia(tmp_path: Path) -> Iterator[CustomLibrary]:
    built = build_custom_library(
        tmp_path,
        "NVDA",
        [2024, 2025],
        figures=[
            filed("NVDA", "eps_diluted", 2023, 2024, "1.74"),
            filed("NVDA", "eps_diluted", 2024, 2024, "11.93"),
            filed("NVDA", "eps_diluted", 2023, 2025, "0.17"),
            filed("NVDA", "eps_diluted", 2024, 2025, "1.19"),
            filed("NVDA", "eps_diluted", 2025, 2025, "2.94"),
        ],
    )
    yield built
    built.close()


def test_it18_a_split_is_not_compared_and_both_values_are_shown(
    nvidia: CustomLibrary, tmp_path: Path
) -> None:
    old, new = "NVDA-FIG-EPSD-FY2024-R2024", "NVDA-FIG-EPSD-FY2025-R2025"
    eps = make_answer(
        answer=[
            sentence("Diluted EPS was $11.93 in FY2024 and $2.94 in FY2025.", old, new),
            sentence("The FY2025 report restates FY2024 diluted EPS as $1.19.", old),
        ],
        figures=[make_figure("EPS", old), make_figure("EPS", new)],
    )
    kit = make_service(
        nvidia,
        [
            tool_calls(lookup("eps_diluted", 2024), lookup("eps_diluted", 2025)),
            tool_calls(calc("percent_change", ["11.93", "2.94"], [old, new])),
            answer_message(eps),
        ],
        tmp_path,
    )
    events = kit.ask("How did diluted EPS change?", Selection("NVDA", (2024, 2025)))

    shown = answered(events).answer
    assert USE_MOST_RECENT_REPORT is False
    assert kinds(events) == [
        "figure_lookup",
        "figure_lookup",
        "calculation",
        "tool_error",
        "answer_check",
    ]
    assert steps_of(events)[3].step.description.startswith("The values are stated on different")
    # NOT_COMPARABLE went back to the model as a tool message, and stays in the thread
    results = [m for m in kit.model.calls[2].messages if isinstance(m, ToolMessage)]
    assert str(results[-1].content).startswith("NOT_COMPARABLE")
    thread = kit.thread(answered(events).conversation_id)
    assert any(str(m.content).startswith("NOT_COMPARABLE") for m in thread)
    assert [s.text for s in shown.sentences] == [s.text for s in eps.answer]
    assert "%" not in repr(shown.sentences)
    assert shown.notes == [
        "The selected reports file different values of Earnings per share, diluted for FY2024: "
        "$11.93 in the FY2024 report, which this answer uses, and $1.19 in the FY2025 report. "
        "The values may not be on the same basis, for example after a restatement or a stock "
        "split."
    ]


def test_it19_a_library_fault_is_rolled_back_and_the_next_question_works(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [tool_calls(search("net sales", 2025)), *one_good_question()],
        tmp_path,
        index=FakePassageIndex(),
    )
    error = failed(kit.ask(), "LIBRARY_FAULT")
    cid = str(error.conversation_id)
    assert "FY2025 annual report" in error.message and "reporttrace-ingest" in error.message
    assert kit.thread(cid) == [] and kit.evidence_ids(cid) == []

    answer = answered(kit.ask(conversation_id=cid))
    assert answer.conversation_id == cid and kit.last()["status"] == "answered"
    assert kit.lines()[0]["faults"] and kit.last()["faults"] == []


def test_it20_a_database_error_inside_a_tool_is_a_tool_failure(
    library: SampleLibrary, tmp_path: Path
) -> None:
    broken = FailingStore(
        library.passages, "list_section_titles", sqlite3.OperationalError("disk I/O error")
    )
    kit = make_service(
        library,
        [tool_calls(read("Item 7", 2025)), answer_message(GOOD)],
        tmp_path,
        passages=broken,
    )
    events = kit.ask()

    error = failed(events, "TOOL_FAILURE")
    assert error.message == ERROR_MESSAGES["TOOL_FAILURE"] and kinds(events) == ["read_section"]
    line = kit.last()
    assert line["error"].startswith("read_section: OperationalError: disk I/O error")
    assert [(c["status"], c["error_code"]) for c in line["tool_calls"]] == [
        ("failed", "TOOL_FAILURE")
    ]
    assert len(kit.model.calls) == 1  # the failure did not go back to the model


def test_it21_an_unreadable_answer_gets_one_more_try(
    library: SampleLibrary, tmp_path: Path
) -> None:
    unreadable = text_message('{"scope": "answered"}')
    once = make_service(library, [unreadable, answer_message(GOOD)], tmp_path / "once")
    events = once.ask()
    answer = answered(events)
    assert kinds(events) == ["second_attempt", "answer_check"]
    assert answer.steps[0].description == "The answer could not be read; writing it again."
    assert once.last()["second_attempt_reason"] == "invalid_answer"
    assert once.last()["output_errors"][0].startswith("answer: Field required")
    retry = str(once.model.calls[1].messages[-1].content)
    assert retry.startswith("[Answer check] Your last answer could not be read")
    assert "answer: Field required" in retry

    twice = make_service(library, [unreadable, unreadable], tmp_path / "twice")
    error = failed(twice.ask(), "ANSWER_FORMAT_ERROR")
    assert error.message == ERROR_MESSAGES["ANSWER_FORMAT_ERROR"]
    assert len(twice.last()["output_errors"]) == 2


def test_it22_a_model_failure_in_attempt_two_keeps_the_first_draft_in_the_log(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [tool_calls(lookup("revenue", 2025)), answer_message(BAD), RuntimeError("down")],
        tmp_path,
    )
    events = kit.ask()

    failed(events, "MODEL_ERROR")
    assert kinds(events) == ["figure_lookup", "answer_check", "second_attempt"]
    line = kit.last()
    assert line["drafts"] == [BAD.model_dump_json()]
    assert line["failures_per_attempt"] == [1] and len(line["check_results"]) == 1
    assert line["final_answer"] is None and line["second_attempt_reason"] == "check_failed"


# --- Calls of one model message ---------------------------------------------------------------


def test_it23_calls_of_one_message_run_in_order_and_a_batch_stops_at_the_limit(
    library: SampleLibrary, tmp_path: Path
) -> None:
    batch = [search(f"topic {i}", 2025, f"s{i}") for i in range(9)]
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025, "b1"), lookup("revenue", 2024, "b2")),
            tool_calls(*batch),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    events = kit.ask()

    answered(events)
    line = kit.last()
    # the log follows what happened: the calls that ran, in order, then the blocked call
    assert [(c["call_id"], c["status"]) for c in line["tool_calls"]] == [
        ("b1", "ok"),
        ("b2", "ok"),
        *((f"s{i}", "ok") for i in range(8)),
        ("s8", "blocked"),
    ]
    ran = [c for c in line["tool_calls"] if c["status"] == "ok"]
    assert [c["started_ms"] for c in ran] == sorted(c["started_ms"] for c in ran)
    # the search steps follow the order in which the calls were written
    searched = [e.step.description for e in steps_of(events) if e.step.kind.value == "search"]
    assert searched == [
        f'Searching the FY2025 annual report for information on "topic {i}".' for i in range(8)
    ]
    # LIMIT_REACHED comes after the permitted calls of the same message (UC-6, P-3)
    assert kinds(events) == ["figure_lookup"] * 2 + ["search"] * 8 + [
        "limit_reached",
        "answer_check",
    ]
    assert line["executed_tool_calls"] == 10 and line["blocked_tool_calls"] == 1


def test_it24_a_second_question_while_one_is_answering_is_busy(
    library: SampleLibrary, tmp_path: Path
) -> None:
    held = PausingStore(library.figures, "find")
    kit = make_service(library, one_good_question(), tmp_path, figures=held)
    first = kit.start()
    step = next(first)
    assert isinstance(step, StepEvent)
    results: list[QuestionEvent] = []

    def ask_again() -> None:
        results.extend(kit.ask("Too early", conversation_id=step.conversation_id))

    other = threading.Thread(target=ask_again)
    other.start()
    other.join(timeout=10)
    assert not other.is_alive()
    held.release.set()

    assert answered(list(first)).conversation_id == step.conversation_id
    (busy,) = results
    assert isinstance(busy, ErrorEvent) and busy.code == "CONVERSATION_BUSY"
    assert [line["status"] for line in kit.lines()] == ["error", "answered"]


# --- The log and the schema -----------------------------------------------------------------


def test_it25_no_log_line_holds_a_secret(library: SampleLibrary, tmp_path: Path) -> None:
    leak = (
        f"401 from {BASE_URL}/chat: key {TEST_KEY}; Authorization: Bearer {TEST_KEY}; "
        f"User-Agent {SEC_STRING}"
    )
    kit = make_service(
        library,
        [*one_good_question(), RuntimeError(leak), answer_message(GOOD)],
        tmp_path,
    )
    cid = answered(kit.ask(f"My key is {TEST_KEY}. What was revenue?")).conversation_id
    failed(kit.ask(conversation_id=cid), "MODEL_ERROR")
    answered(kit.ask(f"Agent {SEC_STRING}?", conversation_id=cid))

    text = "".join(path.read_text(encoding="utf-8") for path in kit.log_dir.glob("*.jsonl"))
    assert len(kit.lines()) == 3
    for secret in (TEST_KEY, BASE_URL, SEC_STRING, "Bearer sk-"):
        assert secret not in text
    assert "***" in kit.lines()[1]["error"]


def test_it26_every_model_call_has_the_strict_answer_schema(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025), lookup("revenue", 2024)),
            answer_message(BAD),
            answer_message(GOOD),
        ],
        tmp_path,
        tool_call_limit=1,
    )
    answered(kit.ask())
    assert len(kit.model.calls) == 3
    assert [(c.strict, c.schema_name) for c in kit.model.calls] == [(True, "AgentAnswer")] * 3
    assert kit.model.calls[0].tools and kit.model.calls[1].tools == []


# --- The Walmart, Pfizer, and quoted-change cases ---------------------------------------------


def test_it27_contract_revenue_is_not_called_total_revenues(tmp_path: Path) -> None:
    walmart = build_custom_library(
        tmp_path,
        "WMT",
        [2025],
        figures=[filed("WMT", "revenue", 2025, 2025, "674538000000", filed_label=CONTRACT_REVENUE)],
    )
    revenue = "WMT-FIG-REV-FY2025-R2025"
    total = sentence(
        "Walmart's total revenues were $674.5 billion in FY2025.", revenue, topic="total revenues"
    )
    named = sentence("Walmart's revenue was $674.5 billion in FY2025.", revenue, topic="revenue")
    try:
        kit = make_service(
            walmart,
            [
                tool_calls(lookup("revenue", 2025)),
                answer_message(
                    make_answer(answer=[total], figures=[make_figure("Total revenues", revenue)])
                ),
                answer_message(
                    make_answer(
                        answer=[named],
                        figures=[make_figure("Revenue", revenue)],
                        not_found=[AgentGap(topic="total revenues")],
                    )
                ),
            ],
            tmp_path,
        )
        shown = answered(kit.ask("What was Walmart's total revenue?", Selection("WMT", (2025,))))
    finally:
        walmart.close()

    line = kit.last()
    assert line["check_results"][0]["failures"][0]["reason"] == "wrong_metric"
    retry = str(kit.model.calls[2].messages[-1].content)
    assert "Do not call a figure total revenue unless it was filed as total revenues." in retry
    assert [s.text for s in shown.answer.sentences] == [named.text]
    assert [gap.text for gap in shown.answer.gaps] == ["No supported statement on total revenues."]
    assert shown.answer.figures[0].label == f'Revenue (filed as "{CONTRACT_REVENUE}")'


@pytest.fixture
def pfizer(tmp_path: Path) -> Iterator[CustomLibrary]:
    built = build_custom_library(
        tmp_path,
        "PFE",
        [2023, 2024],
        figures=[
            filed("PFE", "revenue", 2023, 2023, "58496000000"),
            filed("PFE", "revenue", 2023, 2024, "59553000000"),
            filed("PFE", "revenue", 2024, 2024, "63627000000"),
        ],
    )
    yield built
    built.close()


def test_it28_a_restated_revenue_is_compared_only_within_one_report(
    pfizer: CustomLibrary, tmp_path: Path
) -> None:
    old, new = "PFE-FIG-REV-FY2023-R2023", "PFE-FIG-REV-FY2024-R2024"
    values = sentence("Revenue was $58.5 billion in FY2023 and $63.6 billion in FY2024.", old, new)
    growth = sentence("Revenue grew 8.8% from FY2023 to FY2024.", old, new, topic="growth")
    both = make_service(
        pfizer,
        [
            tool_calls(lookup("revenue", 2023), lookup("revenue", 2024)),
            tool_calls(calc("percent_change", ["58496000000", "63627000000"], [old, new])),
            answer_message(make_answer(answer=[values, growth])),
            answer_message(make_answer(answer=[values, growth])),
        ],
        tmp_path / "both",
    )
    events = both.ask("How did revenue change?", Selection("PFE", (2023, 2024)))
    shown = answered(events).answer
    tool_results = [m for m in both.model.calls[2].messages if isinstance(m, ToolMessage)]
    assert str(tool_results[-1].content).startswith("NOT_COMPARABLE")
    assert [s.text for s in shown.sentences] == [values.text]
    assert "%" not in repr(shown.sentences) and "8.8" not in repr(shown)
    assert shown.notes[0].startswith(
        "The selected reports file different values of Revenue for FY2023"
    )

    later = "PFE-FIG-REV-FY2023-R2024"
    rate = sentence("Revenue grew 6.8% from FY2023 to FY2024.", "CALC-001", topic="growth")
    alone = make_service(
        pfizer,
        [
            tool_calls(lookup("revenue", 2023), lookup("revenue", 2024)),
            tool_calls(calc("percent_change", ["59553000000", "63627000000"], [later, new])),
            answer_message(make_answer(answer=[rate])),
        ],
        tmp_path / "alone",
    )
    events = alone.ask("How did revenue change?", Selection("PFE", (2024,)))
    assert [s.text for s in answered(events).answer.sentences] == [rate.text]
    assert "calculation" in kinds(events) and "tool_error" not in kinds(events)


def test_it29_a_change_stated_by_the_report_is_a_quoted_figure(
    library: SampleLibrary, tmp_path: Path
) -> None:
    quoted = sentence("Total net sales increased 6% in FY2025.", ITEM7_25, topic="net sales")
    worked = sentence("Net sales rose 6% in FY2025.", REV25, topic="the growth of net sales")
    figure = make_figure("Net sales change", ITEM7_25, quoted_text="increased 6% or $23.5 billion")
    answer = make_answer(answer=[quoted, worked], figures=[figure])
    kit = make_service(
        library,
        [
            tool_calls(read("Item 7", 2025), lookup("revenue", 2025)),
            answer_message(answer),
            answer_message(answer),
        ],
        tmp_path,
    )
    shown = answered(kit.ask("How did net sales change?", ONE_YEAR)).answer

    assert [s.text for s in shown.sentences] == [quoted.text]
    (row,) = shown.figures
    assert row.quoted and row.source_id == ITEM7_25 and row.fiscal_year == 2025
    assert [gap.text for gap in shown.gaps] == [
        "No supported statement on the growth of net sales."
    ]
    assert [item["reason"] for item in kit.last()["removed"]] == ["unsupported_number"]


# --- The budget ------------------------------------------------------------------------------


def test_it30_exactly_ten_calls(library: SampleLibrary, tmp_path: Path) -> None:
    passes = make_service(library, [tool_calls(*TEN_CALLS), answer_message(GOOD)], tmp_path / "a")
    answer = answered(passes.ask())
    assert not answer.limit_reached and NOTE_LIMIT not in answer.answer.notes
    assert passes.last()["budget_used"] == 10 and passes.last()["blocked_tool_calls"] == 0

    fails = make_service(
        library,
        [tool_calls(*TEN_CALLS), answer_message(BAD), answer_message(BAD)],
        tmp_path / "b",
    )
    events = fails.ask()
    answer = answered(events)
    assert fails.model.calls[2].tools == []
    assert kinds(events)[10:] == ["answer_check", "second_attempt", "answer_check"]
    assert [s.text for s in answer.answer.sentences] == [SUPPORTED.text]
    assert fails.last()["removed_statement_count"] == 1


def test_it31_attempt_two_runs_only_the_calls_that_are_left(
    library: SampleLibrary, tmp_path: Path
) -> None:
    second = [search(f"follow-up {i}", 2025, f"r{i}") for i in range(5)]
    kit = make_service(
        library,
        [
            tool_calls(*TEN_CALLS[:7]),
            answer_message(BAD),
            tool_calls(*second),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    events = kit.ask()

    answered(events)
    assert "Tool calls you may make now: 3." in str(kit.model.calls[2].messages[0].content)
    # the facts of the system message give the three calls that are left (BR-U3-99)
    assert "Tool calls you may make now: 3." in str(kit.model.calls[2].messages[0].content)
    assert str(kit.model.calls[2].messages[-1].content).endswith(
        "the facts of the system message give the number of calls that are left."
    )
    calls = [(c["call_id"], c["status"], c["attempt"]) for c in kit.last()["tool_calls"][7:]]
    assert calls == [
        ("r0", "ok", 2),
        ("r1", "ok", 2),
        ("r2", "ok", 2),
        ("r3", "blocked", 2),
        ("r4", "blocked", 2),
    ]
    # the three searches of attempt 2 are shown before LIMIT_REACHED (UC-6, P-3)
    assert kinds(events)[7:] == [
        "answer_check",
        "second_attempt",
        "search",
        "search",
        "search",
        "limit_reached",
        "answer_check",
    ]
    assert kit.last()["budget_used"] == 10


def test_it32_nothing_of_a_failed_or_closed_question_is_used_again(
    library: SampleLibrary, tmp_path: Path
) -> None:
    net_income = sentence("Net income was $101.1 billion in FY2025.", NETINC25, topic="net income")
    cites_old = make_answer(answer=[net_income])
    kit = make_service(
        library,
        [
            *one_good_question(),
            tool_calls(lookup("net_income", 2025)),
            RuntimeError("down"),
            answer_message(cites_old),
            answer_message(cites_old),
        ],
        tmp_path,
    )
    cid = answered(kit.ask()).conversation_id
    failed(kit.ask("And net income?", conversation_id=cid), "MODEL_ERROR")
    answer = answered(kit.ask("Net income, please.", conversation_id=cid))

    assert "And net income?" not in sent_text(kit, -2) and NETINC25 not in sent_text(kit, -2)
    assert NETINC25 not in kit.evidence_ids(cid)
    assert answer.answer.sentences == [] and kit.last()["failures_per_attempt"] == [1, 1]

    # the same after clear
    cleared = make_service(
        library, [*one_good_question(), answer_message(GOOD)] * 1, tmp_path / "c"
    )
    old = answered(cleared.ask()).conversation_id
    cleared.service.clear(old)
    cleared.model.items.append(answer_message(GOOD))
    fresh = answered(cleared.ask("Again?", conversation_id=old))
    assert fresh.conversation_id != old and fresh.answer.sentences == []
    assert [m.type for m in cleared.model.calls[2].messages] == ["system", "human"]

    # after a library fault, the fault text reaches no later model input
    faulty = make_service(
        library,
        [tool_calls(search("net sales", 2025)), answer_message(OUTSIDE)],
        tmp_path / "f",
        index=FakePassageIndex(),
    )
    cid = str(failed(faulty.ask(), "LIBRARY_FAULT").conversation_id)
    answered(faulty.ask("Hello?", conversation_id=cid))
    later = sent_text(faulty, -1)
    assert "search index" not in later and "LIBRARY_FAULT" not in later


def test_it33_a_repeated_call_runs_once_and_counts_twice(
    library: SampleLibrary, tmp_path: Path
) -> None:
    counted = FailingStore(library.figures, "find", RuntimeError("never"), fail_from=99)
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025, "first")),
            tool_calls(lookup(" Revenue ", 2025, "again")),
            answer_message(GOOD),
        ],
        tmp_path,
        figures=counted,
    )
    events = kit.ask()

    answered(events)
    assert counted.calls == 1
    assert kinds(events) == ["figure_lookup", "tool_error", "answer_check"]
    assert steps_of(events)[1].step.description == (
        "The same request was already made for this question; its earlier result is used."
    )
    line = kit.last()
    assert (line["executed_tool_calls"], line["repeated_tool_calls"], line["budget_used"]) == (
        1,
        1,
        2,
    )
    assert line["failures_per_attempt"] == [0]


def test_it34_a_comparison_beyond_the_budget_answers_its_core(
    library: SampleLibrary, tmp_path: Path
) -> None:
    worked = sentence("Net income grew 7.8% from FY2024 to FY2025.", NETINC24, NETINC25)
    answer = make_answer(
        answer=[SUPPORTED, worked],
        comparison=[revenue_row()],
        not_found=[AgentGap(topic="research and development expense by segment")],
    )
    kit = make_service(
        library,
        [
            tool_calls(*TEN_CALLS),
            tool_calls(
                calc("percent_change", ["93736000000", "101050000000"], [NETINC24, NETINC25]),
                search("segments", 2025),
            ),
            answer_message(answer),
            answer_message(answer),
        ],
        tmp_path,
    )
    events = kit.ask("Compare revenue, net income, and R&D by segment.")

    shown = answered(events).answer
    assert [s.text for s in shown.sentences] == [SUPPORTED.text]
    assert len(shown.comparison) == 1 and NOTE_LIMIT in shown.notes
    assert [gap.text for gap in shown.gaps] == [
        "No supported statement on research and development expense by segment.",
        "No supported statement on the figure.",
    ]
    assert "7.8" not in repr(shown)
    line = kit.last()
    assert (line["budget_used"], line["blocked_tool_calls"], line["limit_reached"]) == (
        10,
        2,
        True,
    )
    assert line["removed"][0]["reason"] == "unsupported_number"
