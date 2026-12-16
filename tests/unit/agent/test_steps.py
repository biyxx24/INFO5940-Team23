"""Step descriptions and the reading of tool results (UT-S1 to UT-S8)."""

from __future__ import annotations

import re
import time
import unicodedata
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from langchain_core.messages import AIMessage, ToolMessage

from reporttrace.agent.context import EvidenceRecord
from reporttrace.agent.steps import (
    StepRecorder,
    blocked_calls,
    clean_text,
    describe_check,
    describe_limit,
    describe_second_attempt,
    describe_tool_call,
    describe_tool_error,
    returned_ids,
    token_usage,
)
from reporttrace.domain import (
    CALCULATION_ID_PATTERN,
    EVIDENCE_ID_PATTERN,
    FIGURE_ID_PATTERN,
    Calculation,
    Figure,
    StepKind,
    TokenUsage,
)

CODES = {"revenue": "REV", "gross_profit": "GP", "total_liabilities": "TL", "total_equity": "TE"}


def figure(line_item: str, year: int) -> Figure:
    return Figure(
        f"AAPL-FIG-{CODES[line_item]}-FY{year}-R{year}", "AAPL", line_item, "label", year,
        date(year, 1, 1), date(year, 12, 31), Decimal("100"), "USD", year, "u",
    )  # fmt: skip


@pytest.fixture
def evidence() -> EvidenceRecord:
    record = EvidenceRecord()
    record.add_figures([figure(item, year) for item in CODES for year in (2024, 2025)])
    record.add_calculation(
        Calculation(
            "CALC-001",
            "difference",
            [Decimal(1), Decimal(2)],
            ["AAPL-FIG-REV-FY2025-R2025", "AAPL-FIG-GP-FY2025-R2025"],
            Decimal(1),
            "f",
            fiscal_year=2025,
        )  # fmt: skip
    )
    return record


def describe(
    name: str, arguments: dict[str, object], evidence: EvidenceRecord
) -> tuple[StepKind, str, int | None]:
    step = describe_tool_call(name, arguments, evidence)
    assert step is not None
    return step.kind, step.description, step.fiscal_year


# UT-S1 to UT-S3 ------------------------------------------------------------------------


def test_search_step_names_the_year_and_the_query(evidence: EvidenceRecord) -> None:
    assert describe("search_report", {"query": "gross margin", "fiscal_year": 2025}, evidence) == (
        StepKind.SEARCH,
        'Searching the FY2025 annual report for information on "gross margin".',
        2025,
    )
    long_query = '  why did "net sales"\n rise ' + "so very much " * 12
    _, text, _ = describe("search_report", {"query": long_query, "fiscal_year": 2024}, evidence)
    assert text.startswith(
        'Searching the FY2024 annual report for information on "why did net sales rise so'
    )
    assert text.endswith('..." .'.replace(" ", "")) and len(text) < 150
    _, odd, year = describe("search_report", {"query": 7, "fiscal_year": "2025"}, evidence)
    assert odd == 'Searching the annual report for information on "".' and year is None


def test_section_step(evidence: EvidenceRecord) -> None:
    assert describe(
        "read_section", {"section": "Item 8, Note 12", "fiscal_year": 2025}, evidence
    ) == (
        StepKind.READ_SECTION,
        "Reading Item 8, Note 12 of the FY2025 annual report.",
        2025,
    )


def test_figure_step_uses_the_plain_name_of_the_line_item(evidence: EvidenceRecord) -> None:
    assert describe(
        "find_financial_data", {"line_item": "revenue", "fiscal_year": 2024}, evidence
    ) == (
        StepKind.FIGURE_LOOKUP,
        "Retrieving reported revenue for FY2024.",
        2024,
    )
    _, text, _ = describe(
        "find_financial_data", {"line_item": "eps_diluted", "fiscal_year": 2025}, evidence
    )
    assert text == "Retrieving reported diluted earnings per share for FY2025."
    _, unknown, _ = describe(
        "find_financial_data", {"line_item": 'ebit"da', "fiscal_year": 2025}, evidence
    )
    assert unknown == 'Retrieving reported "ebitda" for FY2025.'
    assert describe_tool_call("no_such_tool", {}, evidence) is None


# UT-S4 ---------------------------------------------------------------------------------


def calc(operation: str, sources: list[str]) -> dict[str, object]:
    return {"operation": operation, "operands": ["1"] * len(sources), "operand_sources": sources}


def test_calculation_steps(evidence: EvidenceRecord) -> None:
    rev24, rev25 = "AAPL-FIG-REV-FY2024-R2024", "AAPL-FIG-REV-FY2025-R2025"
    gp25, tl25, te25 = (
        "AAPL-FIG-GP-FY2025-R2025",
        "AAPL-FIG-TL-FY2025-R2025",
        "AAPL-FIG-TE-FY2025-R2025",
    )
    cases = {
        ("percent_change", (rev24, rev25)): (
            "Calculating the percentage change in revenue from FY2024 to FY2025.",
            None,
        ),
        ("difference", (rev24, rev25)): (
            "Calculating the change in revenue from FY2024 to FY2025.",
            None,
        ),
        ("ratio", (tl25, te25)): (
            "Calculating the ratio of total liabilities to total equity for FY2025.",
            2025,
        ),
        ("percent_of", (gp25, rev25)): (
            "Calculating gross profit as a percentage of revenue for FY2025.",
            2025,
        ),
        ("sum", (rev25, gp25, tl25)): ("Calculating the total of 3 values for FY2025.", 2025),
        ("sum", (rev24, rev25)): ("Calculating the total of 2 values.", None),
        # quoted numbers, mixed sources, and an unknown operation use the general wording
        ("percent_change", ("AAPL-FY2025-ITEM7-0001", "AAPL-FY2025-ITEM7-0001")): (
            "Calculating the percentage change from 2 values.",
            None,
        ),
        ("ratio", (rev24, te25)): ("Calculating a ratio from 2 values.", None),
        ("percent_of", (rev25, "CALC-001")): ("Calculating a percentage from 2 values.", None),
        ("difference", (rev24, gp25)): ("Calculating the change from 2 values.", None),
        ("median", (rev24, rev25)): ("Calculating a value from 2 values.", None),
    }
    for (operation, sources), (text, year) in cases.items():
        assert describe("calculate", calc(operation, list(sources)), evidence) == (
            StepKind.CALCULATION,
            text,
            year,
        )
    assert describe("calculate", {"operation": 3, "operands": "x"}, evidence)[1] == (
        "Calculating a value from 0 values."
    )


# UT-S5 ---------------------------------------------------------------------------------


def test_every_error_code_has_its_wording() -> None:
    args = {"fiscal_year": 2023, "section": "Item 99", "line_item": "ebitda"}
    calculation = "The calculation could not be done with these inputs."
    expected = {
        "YEAR_NOT_SELECTED": "FY2023 is not one of the selected years.",
        "EMPTY_QUERY": "The search request had no usable text.",
        "UNKNOWN_SECTION": 'No section "Item 99" was found in the FY2023 annual report.',
        "UNKNOWN_LINE_ITEM": '"ebitda" is not one of the reported line items.',
        "YEAR_NOT_AVAILABLE": "The selected reports have no reported figures for FY2023.",
        "UNKNOWN_OPERATION": calculation,
        "BAD_OPERANDS": calculation,
        "UNSUPPORTED_OPERAND": calculation,
        "DIVISION_BY_ZERO": calculation,
        "INCOMPATIBLE_UNITS": "The values have different units and cannot be combined.",
        "NOT_COMPARABLE": "The values are stated on different bases in the selected reports and "
        "cannot be compared directly.",
        "REPEATED_CALL": "The same request was already made for this question; its earlier "
        "result is used.",
        "UNKNOWN_TOOL": "The request named a tool that does not exist.",
        "INVALID_ARGUMENTS": "The request for this step was incomplete.",
        "SOMETHING_NEW": "The request for this step was incomplete.",
    }
    for code, text in expected.items():
        assert describe_tool_error(code, args) == text
    assert describe_tool_error(None, {}) == "The request for this step was incomplete."
    assert describe_tool_error("YEAR_NOT_SELECTED", {}) == (
        "The requested year is not one of the selected years."
    )


# UT-S6 ---------------------------------------------------------------------------------


def test_limit_second_attempt_and_check_wordings() -> None:
    assert describe_limit() == "The limit of 10 steps was reached; no further searches are made."
    # found in the live check, with a limit of 1: "The limit of 1 steps"
    assert describe_limit(1) == "The limit of 1 step was reached; no further searches are made."
    assert describe_limit(3).startswith("The limit of 3 steps was reached")
    assert describe_second_attempt("check_failed", 3) == (
        "Some statements could not be verified against the evidence; revising the answer."
    )
    assert describe_second_attempt("check_failed", 0) == (
        "Some statements could not be verified against the evidence; revising the answer from "
        "the evidence already found."
    )
    assert describe_second_attempt("invalid_answer", 0) == (
        "The answer could not be read; writing it again."
    )
    assert describe_check(1) == "Verifying citations and financial figures against the evidence."
    assert describe_check(2) == (
        "Verifying the revised answer's citations and financial figures against the evidence."
    )


# UT-S7 ---------------------------------------------------------------------------------


def test_returned_ids_token_usage_and_blocked_calls() -> None:
    text = (
        "[AAPL-FIG-REV-FY2025-R2025] Revenue ... Different value: see AAPL-FIG-REV-FY2025-R2026\n"
        "[AAPL-FY2025-ITEM7-0012] text [CALC-003] again AAPL-FY2025-ITEM7-0012 xCALC-0044"
    )
    assert returned_ids(text) == [
        "AAPL-FIG-REV-FY2025-R2025",
        "AAPL-FIG-REV-FY2025-R2026",
        "AAPL-FY2025-ITEM7-0012",
        "CALC-003",
    ]
    assert returned_ids(None) == [] and returned_ids("no evidence") == []

    usage = {"input_tokens": 120, "output_tokens": 30, "total_tokens": 150}
    assert token_usage(AIMessage(content="x", usage_metadata=usage)) == TokenUsage(120, 30, 150)
    assert token_usage(AIMessage(content="x")) == TokenUsage()
    assert token_usage("not a message") == TokenUsage()

    model = AIMessage(
        content="",
        tool_calls=[
            {"name": "search_report", "args": {"query": "a", "fiscal_year": 2025}, "id": "c1"},
            {"name": "calculate", "args": {"operation": "sum"}, "id": "c2"},
        ],
    )
    limit = "Tool call limit exceeded. Do not make additional tool calls."
    update = {
        "messages": [ToolMessage(limit, tool_call_id="c2", name="calculate", status="error")],
        "run_tool_call_count": {"__all__": 11},
    }
    (blocked,) = blocked_calls(update, model)
    assert (blocked.call_id, blocked.name, blocked.arguments) == (
        "c2",
        "calculate",
        {"operation": "sum"},
    )
    ordinary = {"messages": [ToolMessage("EMPTY_QUERY: ...", tool_call_id="c1", status="error")]}
    assert blocked_calls(ordinary, model) == [] and blocked_calls(None, model) == []
    assert blocked_calls(update, None)[0].name == "calculate"


def test_recorder_numbers_steps_and_measures_time() -> None:
    recorder = StepRecorder(started=time.monotonic() - 1.5)
    first = recorder.add(StepKind.SEARCH, "a", 2025)
    second = recorder.add(StepKind.TOOL_ERROR, "b")
    assert (first.index, second.index, second.fiscal_year) == (1, 2, None)
    assert 1500 <= first.elapsed_ms <= second.elapsed_ms < 5000
    assert recorder.steps == [first, second]


def test_clean_text_removes_ids_and_control_characters() -> None:
    assert clean_text("see AAPL-FY2025-ITEM7-0012\x00 and\tCALC-001 now\u200b") == "see and now"
    assert clean_text(None) == "" and clean_text("  plain  text ") == "plain text"


# UT-S8 ---------------------------------------------------------------------------------

_IDS = ["AAPL-FY2025-ITEM7-0012", "AAPL-FIG-REV-FY2025-R2025", "CALC-001", "WMT-FY2024-I8N12-0003"]
_TEXT = st.one_of(
    st.text(max_size=300),
    st.text(alphabet=st.characters(categories=["Cc", "Cf", "Zs", "Zl", "Lu", "Nd"]), max_size=60),
    st.lists(
        st.one_of(st.sampled_from(_IDS), st.sampled_from(['"', "'", " ", "-", "0", "x", "\n"])),
        max_size=12,
    ).map("".join),
    st.sampled_from(_IDS).flatmap(
        lambda item: st.tuples(st.text(max_size=90), st.text(max_size=5)).map(
            lambda parts: parts[0] + item + parts[1]
        )
    ),
)
_VALUE = st.one_of(
    _TEXT,
    st.integers(-5, 3000),
    st.none(),
    st.booleans(),
    st.lists(st.one_of(_TEXT, st.integers()), max_size=11),
    st.dictionaries(st.text(max_size=5), st.integers(), max_size=2),
)
_KEYS = ["query", "section", "line_item", "fiscal_year", "operation", "operands", "operand_sources"]
_ARGUMENTS = st.dictionaries(st.one_of(st.sampled_from(_KEYS), st.text(max_size=8)), _VALUE)
_NAMES = st.one_of(
    st.sampled_from(["search_report", "read_section", "find_financial_data", "calculate"]),
    st.text(max_size=20),
)
_CODES = st.one_of(
    st.sampled_from(
        ["YEAR_NOT_SELECTED", "UNKNOWN_SECTION", "UNKNOWN_LINE_ITEM", "YEAR_NOT_AVAILABLE"]
    ),
    st.text(max_size=20),
    st.none(),
)
_ANY_ID = re.compile(
    "|".join(
        pattern.strip("^$")
        for pattern in (FIGURE_ID_PATTERN, EVIDENCE_ID_PATTERN, CALCULATION_ID_PATTERN)
    )
)


def assert_safe(description: str) -> None:
    assert len(description) <= 200
    assert not _ANY_ID.search(description)
    assert not any(unicodedata.category(char).startswith("C") for char in description)
    assert "\n" not in description and description == description.strip()


@given(_NAMES, _ARGUMENTS, _CODES)
def test_a_description_is_always_safe_to_show(
    name: str, arguments: dict[str, object], code: str | None
) -> None:
    record = EvidenceRecord()
    record.add_figures([figure("revenue", 2024), figure("revenue", 2025)])
    step = describe_tool_call(name, arguments, record)
    if step is not None:
        assert_safe(step.description)
    assert_safe(describe_tool_error(code, arguments))


def test_nothing_that_looks_like_an_id_is_shown() -> None:
    """Fixed cases for the property. The first was found by hypothesis: a fifth digit
    keeps the token from being a whole ID, but an ID stands inside it."""
    assert not returned_ids("A-FY0000-0000-00000")
    assert clean_text("A-FY0000-0000-00000") == "0"
    assert clean_text("x" * 57 + "(AAPL-FY2025-ITEM7-00001 tail") == "x" * 57 + "( 1 tail"
    # an ID cannot hide behind a quotation mark or a control character
    assert clean_text('AAPL-FY2025-"ITEM7-0012" CALC-0"01 CALC\x00-002') == ""
    # the removal of one ID does not join the parts of another
    assert clean_text("CALC-0CALC-00101") == "CALC-0 01"
