"""The schemas of the API (U4): UT-A-01 to UT-A-05."""

from __future__ import annotations

import dataclasses
import json
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import BaseModel, TypeAdapter, ValidationError

from reporttrace.api import schemas
from reporttrace.api.schemas import (
    AnswerSources,
    AskRequest,
    answer_event_schema,
    error_event_schema,
    step_event_schema,
)
from reporttrace.domain import (
    AnswerEvent,
    AnswerSentence,
    CheckedAnswer,
    ComparisonRow,
    ErrorEvent,
    FigureRow,
    GapItem,
    QuoteItem,
    Selection,
    Step,
    StepEvent,
    StepKind,
)


def _ask(**changes: Any) -> AskRequest:
    values: dict[str, Any] = {
        "question": "What was revenue?",
        "ticker": "ABC",
        "fiscal_years": [2030],
    }
    values.update(changes)
    return AskRequest.model_validate(values)


def _types(error: ValidationError) -> list[tuple[str, str]]:
    return [(str(item["loc"][0]), item["type"]) for item in error.errors()]


# --- UT-A-01 --------------------------------------------------------------------------------


@pytest.mark.parametrize("length", [1, 1000])
def test_ut_a_01_a_question_of_1_and_of_1000_characters_is_accepted(length: int) -> None:
    """UT-A-01: the limits count after stripping."""
    request = _ask(question="  " + "q" * length + " \n")
    assert request.question == "q" * length


@pytest.mark.parametrize("question", ["", "   ", "\n\t ", "q" * 1001])
def test_ut_a_01_an_empty_or_too_long_question_is_refused(question: str) -> None:
    """UT-A-01: empty, white space only, and 1,001 characters."""
    with pytest.raises(ValidationError) as caught:
        _ask(question=question)
    assert _types(caught.value) == [("question", schemas.REASON_TYPE)]
    assert caught.value.errors()[0]["msg"] == schemas.QUESTION_REASON


# --- UT-A-02 --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("years", "kept"),
    [
        ([2030], [2030]),
        ([2031, 2029], [2029, 2031]),
        ([2031, 2028, 2030], [2028, 2030, 2031]),
        ([1990, 2100], [1990, 2100]),
    ],
)
def test_ut_a_02_any_1_to_3_years_are_kept_in_ascending_order(
    years: list[int], kept: list[int]
) -> None:
    """UT-A-02: any order, also years that are not next to each other."""
    assert _ask(fiscal_years=years).fiscal_years == kept


@pytest.mark.parametrize(
    ("years", "reason"),
    [
        ([], schemas.YEARS_COUNT_REASON),
        ([2027, 2028, 2029, 2030], schemas.YEARS_COUNT_REASON),
        ([2030, 2030], schemas.YEARS_REPEATED_REASON),
    ],
)
def test_ut_a_02_no_year_four_years_and_a_repeated_year_are_refused(
    years: list[int], reason: str
) -> None:
    """UT-A-02: 0 and 4 years, and a year named twice."""
    with pytest.raises(ValidationError) as caught:
        _ask(fiscal_years=years)
    assert caught.value.errors()[0]["msg"] == reason


@pytest.mark.parametrize("year", [1989, 2101, 0, -2030])
def test_ut_a_02_a_year_outside_1990_to_2100_is_refused(year: int) -> None:
    """UT-A-02: the limits of ``domain.py``."""
    with pytest.raises(ValidationError) as caught:
        _ask(fiscal_years=[year])
    assert caught.value.errors()[0]["loc"][0] == "fiscal_years"


def test_ut_a_02_an_unknown_field_is_refused() -> None:
    """BR-U4-15: a request model refuses unknown fields."""
    with pytest.raises(ValidationError) as caught:
        _ask(extra_field="x")
    assert caught.value.errors()[0]["type"] == "extra_forbidden"


# --- UT-A-03 --------------------------------------------------------------------------------

_GOOD_AND_BAD = [
    (schemas.Ticker, ["A", "ABCDE"], ["", "abc", "ABCDEF", "AB1", "A B", "A/B"]),
    (
        schemas.EvidenceId,
        ["ABC-FY2030-ITEM7-0001", "A-FY1999-ITEM8N12-0123"],
        ["ABC-FY2030-ITEM7-1", "abc-FY2030-ITEM7-0001", "ABC-2030-ITEM7-0001", "../ABC", ""],
    ),
    (
        schemas.FigureId,
        ["ABC-FIG-REV-FY2030-R2030", "A-FIG-NETINC-FY2029-R2030"],
        ["ABC-FIG-REV-FY2030", "ABC-FY2030-ITEM7-0001", "ABC-FIG-rev-FY2030-R2030", ""],
    ),
    (
        schemas.ConversationId,
        ["a", "0123456789abcdef0123456789abcdef", "A_b-9"],
        ["", "a" * 65, "a b", "a/b", "a.b", "a\nb"],
    ),
]


@pytest.mark.parametrize(("kind", "good", "bad"), _GOOD_AND_BAD)
def test_ut_a_03_the_patterns_accept_good_values_and_refuse_bad_ones(
    kind: Any, good: list[str], bad: list[str]
) -> None:
    """UT-A-03: ticker, evidence ID, figure ID, and conversation ID."""
    adapter: TypeAdapter[str] = TypeAdapter(kind)
    for value in good:
        assert adapter.validate_python(value) == value
    for value in bad:
        with pytest.raises(ValidationError):
            adapter.validate_python(value)


def test_ut_a_03_the_schemas_use_the_patterns_and_limits_of_the_domain() -> None:
    """No pattern or limit is written a second time (domain-entities.md Section 1)."""
    from reporttrace import domain
    from reporttrace.agent.service import QUESTION_MAX_LENGTH

    assert schemas.QUESTION_MAX_LENGTH == QUESTION_MAX_LENGTH
    assert schemas.TICKER_PATTERN is domain.TICKER_PATTERN
    assert schemas.EVIDENCE_ID_PATTERN is domain.EVIDENCE_ID_PATTERN
    assert schemas.FIGURE_ID_PATTERN is domain.FIGURE_ID_PATTERN
    assert schemas.MAX_SELECTED_YEARS is domain.MAX_SELECTED_YEARS


# --- UT-A-04 --------------------------------------------------------------------------------

STEPS = [
    Step(1, StepKind.FIGURE_LOOKUP, "Looked up revenue.", 2030, 12),
    Step(2, StepKind.TOOL_ERROR, "A tool failed.", None, 40),
]
ANSWER = CheckedAnswer(
    sentences=[AnswerSentence("Revenue was $10 million.", ["ABC-FIG-REV-FY2030-R2030"], "revenue")],
    figures=[
        FigureRow(
            "Revenue",
            2030,
            "$10 million",
            "USD",
            "ABC-FIG-REV-FY2030-R2030",
            None,
            False,
            False,
            2030,
        ),
        FigureRow("Growth", 2030, "5.0%", "%", "CALC-001", "(a - b) / b", False, True),
    ],
    quotes=[QuoteItem("demand was strong", "ABC-FY2030-ITEM7-0001", 2030, "demand")],
    comparison=[
        ComparisonRow(
            "Revenue",
            "changed",
            {
                2029: [AnswerSentence("It was lower.", ["ABC-FIG-REV-FY2029-R2029"], "revenue")],
                2030: [],
            },
        )
    ],
    gaps=[GapItem("Nothing on margins.")],
    notes=["The search limit was reached."],
    scope="answered",
    suggestions=["What drove revenue?"],
)
SOURCES = AnswerSources(complete=True, items={}, quote_marks=[], figure_marks=[], calculations={})


def test_ut_a_04_a_step_event_becomes_its_line_with_every_field() -> None:
    """UT-A-04: ``kind`` is its text value."""
    line = json.loads(step_event_schema(StepEvent("c1", STEPS[0])).model_dump_json())
    assert line == {
        "type": "step",
        "conversation_id": "c1",
        "step": {
            "index": 1,
            "kind": "figure_lookup",
            "description": "Looked up revenue.",
            "fiscal_year": 2030,
            "elapsed_ms": 12,
        },
    }


def test_ut_a_04_an_answer_event_becomes_its_line_with_every_field() -> None:
    """UT-A-04: the keys of ``cells`` are the years; nothing of the answer is changed."""
    event = AnswerEvent("c1", Selection("ABC", (2029, 2030)), ANSWER, STEPS, True)
    line = json.loads(answer_event_schema(event, SOURCES).model_dump_json())

    assert set(line) == {
        "type",
        "conversation_id",
        "selection",
        "answer",
        "steps",
        "limit_reached",
        "sources",
    }
    assert line["type"] == "answer" and line["limit_reached"] is True
    assert line["selection"] == {"ticker": "ABC", "fiscal_years": [2029, 2030]}
    assert [step["kind"] for step in line["steps"]] == ["figure_lookup", "tool_error"]
    assert set(line["answer"]["comparison"][0]["cells"]) == {"2029", "2030"}
    assert line["answer"]["comparison"][0]["cells"]["2030"] == []
    # Field for field, the answer of the line is the answer of the event.
    expected = dataclasses.asdict(ANSWER)
    expected["comparison"][0]["cells"] = {
        str(year): cells for year, cells in expected["comparison"][0]["cells"].items()
    }
    assert line["answer"] == expected
    # Read back, the keys of ``cells`` are numbers again.
    read = schemas.AnswerEventSchema.model_validate(line)
    assert set(read.answer.comparison[0].cells) == {2029, 2030}


def test_ut_a_04_an_error_event_becomes_its_line_with_every_field() -> None:
    """UT-A-04: the code, the message, and the steps so far, as U3 gives them."""
    event = ErrorEvent(None, "MODEL_ERROR", "The AI service did not respond.", STEPS[:1])
    line = json.loads(error_event_schema(event).model_dump_json())
    assert line == {
        "type": "error",
        "conversation_id": None,
        "code": "MODEL_ERROR",
        "message": "The AI service did not respond.",
        "steps": [
            {
                "index": 1,
                "kind": "figure_lookup",
                "description": "Looked up revenue.",
                "fiscal_year": 2030,
                "elapsed_ms": 12,
            }
        ],
    }


def test_ut_a_04_the_three_lines_are_told_apart_by_their_type() -> None:
    """BR-U4-20: the field ``type`` is ``step``, ``answer``, or ``error``."""
    adapter: TypeAdapter[Any] = TypeAdapter(schemas.QuestionEventSchema)
    step = adapter.validate_json(step_event_schema(StepEvent("c1", STEPS[0])).model_dump_json())
    error = adapter.validate_json(
        error_event_schema(ErrorEvent("c1", "X", "m", [])).model_dump_json()
    )
    assert isinstance(step, schemas.StepEventSchema)
    assert isinstance(error, schemas.ErrorEventSchema)
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "progress", "percent": 50})


# --- UT-A-05 --------------------------------------------------------------------------------

_PAIRS: list[tuple[type, type[BaseModel], set[str]]] = [
    (CheckedAnswer, schemas.CheckedAnswerSchema, set()),
    (AnswerSentence, schemas.AnswerSentenceSchema, set()),
    (FigureRow, schemas.FigureRowSchema, set()),
    (QuoteItem, schemas.QuoteItemSchema, set()),
    (ComparisonRow, schemas.ComparisonRowSchema, set()),
    (GapItem, schemas.GapItemSchema, set()),
    (Step, schemas.StepSchema, set()),
    (Selection, schemas.SelectionSchema, set()),
    (StepEvent, schemas.StepEventSchema, {"type"}),
    (AnswerEvent, schemas.AnswerEventSchema, {"type", "sources"}),
    (ErrorEvent, schemas.ErrorEventSchema, {"type"}),
]


@pytest.mark.parametrize(("entity", "schema", "added"), _PAIRS)
def test_ut_a_05_each_schema_has_the_fields_of_its_entity_and_nothing_more(
    entity: type, schema: type[BaseModel], added: set[str]
) -> None:
    """UT-A-05: a field that U0 adds or renames fails here instead of being dropped."""
    entity_fields = {item.name for item in dataclasses.fields(entity)}
    assert set(schema.model_fields) == entity_fields | added


# --- Text helpers of the schemas ------------------------------------------------------------


def test_decimals_are_sent_as_text_without_exponent_or_rounding() -> None:
    """Routine detail 5: plain notation, and the same digits grouped with commas."""
    assert schemas.plain_number(Decimal("6.74538E+11")) == "674538000000"
    assert schemas.grouped_number(Decimal("6.74538E+11")) == "674,538,000,000"
    assert schemas.plain_number(Decimal("-1234567.50")) == "-1234567.50"
    assert schemas.grouped_number(Decimal("-1234567.50")) == "-1,234,567.50"
    assert schemas.grouped_number(Decimal("11.93")) == "11.93"


def test_dates_are_written_in_english_from_a_fixed_list() -> None:
    """BR-U4-64: the names of the months do not come from the language of the laptop."""
    assert schemas.english_date(date(2025, 1, 31)) == "Jan 31, 2025"
    assert schemas.english_date(date(2030, 12, 5)) == "Dec 5, 2030"
    assert schemas.year_label("FY2025", date(2025, 1, 31)) == "FY2025 (ended Jan 31, 2025)"
    stored = "FY2025 (ended Jan 31, 2025)"
    assert schemas.year_label(stored, date(2025, 1, 31)) == stored
