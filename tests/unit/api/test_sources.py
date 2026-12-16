"""The sources of an answer (U4): UT-A-49 to UT-A-55."""

from __future__ import annotations

import copy
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.factory import new_checkpointer
from reporttrace.api import sources as sources_module
from reporttrace.api.sources import build_sources, cited_ids, empty_sources
from reporttrace.domain import (
    AnswerSentence,
    Calculation,
    CheckedAnswer,
    ComparisonRow,
    FigureRow,
    GapItem,
    QuoteItem,
    Selection,
)
from tests.fakes.custom_library import filed
from tests.fakes.u4 import ReportSpec, WrittenLibrary, write_library

TABLE = "(in millions)\n2030 2029\nNet sales 1,250 1,100\nCost of sales 700 650\n"
PROSE = "Demand was strong in every region.\nThe company opened 12 stores."
REPORTS = [
    ReportSpec(
        "ABC",
        "Alpha Inc.",
        2030,
        (("Item 7", "Discussion", (PROSE, TABLE)), ("Item 8", "Statements", ("Notes follow.",))),
    ),
    ReportSpec("ABC", "Alpha Inc.", 2029, (("Item 7", "Discussion", ("Demand was weak.",)),)),
]
REV30 = filed("ABC", "revenue", 2030, 2030, "1250000000", filed_label="Net sales")
REV29 = filed("ABC", "revenue", 2029, 2030, "1100000000", filed_label="Net sales")
P_PROSE = "ABC-FY2030-ITEM7-0000"
P_TABLE = "ABC-FY2030-ITEM7-0001"
P_OLD = "ABC-FY2029-ITEM7-0000"
MISSING_PASSAGE = "ABC-FY2030-ITEM9-0042"
MISSING_FIGURE = "ABC-FIG-NETINC-FY2030-R2030"

DIFFERENCE = Calculation(
    "CALC-001",
    "difference",
    [Decimal("1250000000"), Decimal("1100000000")],
    [REV30.figure_id, REV29.figure_id],
    Decimal("150000000"),
    "1,250,000,000 - 1,100,000,000",
    fiscal_year=None,
    unit="USD",
)
GROWTH = Calculation(
    "CALC-002",
    "ratio",
    [Decimal("150000000"), Decimal("1100000000")],
    ["CALC-001", REV29.figure_id],
    Decimal("0.1363636363636363636363636364"),
    "150,000,000 / 1,100,000,000",
    based_on_quoted=False,
    fiscal_year=2030,
    unit="ratio",
)
QUOTED_INPUT = Calculation(
    "CALC-003",
    "sum",
    [Decimal("12"), Decimal("1250")],
    [P_PROSE, P_TABLE],
    Decimal("1262"),
    "12 + 1,250",
    based_on_quoted=True,
)

ANSWER = CheckedAnswer(
    sentences=[
        AnswerSentence("Net sales were $1,250 million.", [REV30.figure_id, P_TABLE], "sales"),
        AnswerSentence("Growth was about 13.6%.", ["CALC-002"], "growth"),
    ],
    figures=[
        FigureRow(
            "Net sales", 2030, "$1,250 million", "USD", REV30.figure_id, None, False, False, 2030
        ),
        FigureRow("Net sales", 2030, "1,250", "", P_TABLE, None, True, False, 2030),
        FigureRow("Stores", 2030, "12", "", P_PROSE, None, True, False, 2030),
        FigureRow(
            "Growth", 2030, "13.6%", "%", "CALC-002", "150,000,000 / 1,100,000,000", False, False
        ),
        FigureRow("Net sales", 2030, "9,999", "", P_TABLE, None, True, False, 2030),
    ],
    quotes=[
        QuoteItem("Demand was strong in every region", P_PROSE, 2030, "demand"),
        QuoteItem("words that the passage does not hold", P_PROSE, 2030, "demand"),
    ],
    comparison=[
        ComparisonRow(
            "Demand",
            "changed",
            {
                2030: [AnswerSentence("Strong.", [P_PROSE], "demand")],
                2029: [AnswerSentence("Weak.", [P_OLD], "demand")],
            },
        )
    ],
    gaps=[GapItem("Nothing on margins.")],
    notes=["A note."],
    scope="answered",
    suggestions=["What drove sales?"],
)


@pytest.fixture
def library(tmp_path: Path) -> Any:
    written = write_library(tmp_path, REPORTS, [REV30, REV29])
    yield written
    written.close()


def _registry(*calculations: Calculation) -> tuple[ConversationRegistry, str]:
    """A registry with one conversation whose evidence record holds the calculations."""
    registry = ConversationRegistry(new_checkpointer())
    conversation = registry.resolve(None, Selection("ABC", (2029, 2030)))
    for calculation in calculations:
        conversation.evidence.add_calculation(calculation)
    return registry, conversation.conversation_id


def _build(
    library: WrittenLibrary, answer: CheckedAnswer = ANSWER, *calculations: Calculation
) -> Any:
    registry, conversation_id = _registry(*(calculations or (DIFFERENCE, GROWTH)))
    return build_sources(
        answer,
        conversation_id,
        passages=library.passages,
        figures=library.figures,
        registry=registry,
    )


def test_ut_a_49_each_cited_id_gets_its_kind_and_where_it_comes_from(
    library: WrittenLibrary,
) -> None:
    """UT-A-49: the kind from the pattern; ticker, year, report to open, section or label."""
    sources = _build(library)

    assert cited_ids(ANSWER) == [REV30.figure_id, P_TABLE, "CALC-002", P_PROSE, P_OLD]
    assert sources.complete
    assert list(sources.items) == [
        REV30.figure_id,
        P_TABLE,
        "CALC-002",
        "CALC-001",
        REV29.figure_id,
        P_PROSE,
        P_OLD,
    ]
    figure = sources.items[REV30.figure_id]
    assert (figure.kind, figure.found, figure.ticker) == ("figure", True, "ABC")
    assert (figure.fiscal_year, figure.report_year) == (2030, 2030)
    assert (figure.label, figure.unit, figure.section) == ("Net sales", "USD", None)
    # A figure of an earlier year that a later report filed opens the later report.
    earlier = sources.items[REV29.figure_id]
    assert (earlier.fiscal_year, earlier.report_year) == (2029, 2030)
    passage = sources.items[P_TABLE]
    assert (passage.kind, passage.found, passage.ticker) == ("passage", True, "ABC")
    assert (passage.fiscal_year, passage.report_year) == (2030, 2030)
    assert (passage.section, passage.section_title) == ("Item 7", "Discussion")
    assert (passage.label, passage.unit) == (None, None)
    old = sources.items[P_OLD]
    assert (old.fiscal_year, old.report_year) == (2029, 2029)
    calculation = sources.items["CALC-002"]
    assert (calculation.kind, calculation.found) == ("calculation", True)
    assert (calculation.label, calculation.unit, calculation.fiscal_year) == (
        "ratio",
        "ratio",
        2030,
    )
    assert calculation.report_year is None and calculation.ticker is None
    # A quoted figure is a passage: the kind never comes from the look of the value.
    assert sources.items[P_PROSE].kind == "passage"


def test_ut_a_50_each_quote_gets_its_positions_or_none(library: WrittenLibrary) -> None:
    """UT-A-50."""
    sources = _build(library)

    assert len(sources.quote_marks) == len(ANSWER.quotes) == 2
    found, missing = sources.quote_marks
    assert found.found and found.span is not None
    assert PROSE[found.span.start : found.span.end] == "Demand was strong in every region"
    assert (missing.found, missing.span) == (False, None)
    assert sources.complete  # words that cannot be marked are not a failure


def test_ut_a_51_figure_rows_get_their_marks_by_their_kind(library: WrittenLibrary) -> None:
    """UT-A-51: row and cell, or characters, or nothing; none for a filed figure or a
    calculation."""
    sources = _build(library)
    filed_row, table_row, prose_row, calculated_row, unknown_row = sources.figure_marks

    assert len(sources.figure_marks) == len(ANSWER.figures)
    assert (filed_row.level, filed_row.row, filed_row.cell) == ("none", None, None)
    assert (calculated_row.level, calculated_row.row, calculated_row.cell) == ("none", None, None)
    assert (table_row.level, table_row.column_year) == ("cell", 2030)
    assert table_row.row is not None and table_row.cell is not None
    assert TABLE[table_row.row.start : table_row.row.end] == "Net sales 1,250 1,100"
    assert TABLE[table_row.cell.start : table_row.cell.end] == "1,250"
    assert (prose_row.level, prose_row.row, prose_row.column_year) == ("value", None, None)
    assert prose_row.cell is not None
    assert PROSE[prose_row.cell.start : prose_row.cell.end] == "12"
    assert (unknown_row.level, unknown_row.row, unknown_row.cell) == ("passage", None, None)


def test_ut_a_52_a_cited_calculation_gets_its_details_and_its_operands(
    library: WrittenLibrary,
) -> None:
    """UT-A-52: a calculation that is an operand of another one is included."""
    sources = _build(library)

    assert list(sources.calculations) == ["CALC-002", "CALC-001"]
    growth = sources.calculations["CALC-002"]
    assert (growth.operation, growth.formula) == ("ratio", "150,000,000 / 1,100,000,000")
    assert growth.result == "0.1363636363636363636363636364"
    assert (growth.unit, growth.fiscal_year, growth.based_on_quoted) == ("ratio", 2030, False)
    assert [(o.value, o.value_text, o.source_id) for o in growth.operands] == [
        ("150000000", "150,000,000", "CALC-001"),
        ("1100000000", "1,100,000,000", REV29.figure_id),
    ]
    difference = sources.calculations["CALC-001"]
    assert (difference.result, difference.unit, difference.fiscal_year) == (
        "150000000",
        "USD",
        None,
    )
    assert [operand.source_id for operand in difference.operands] == [
        REV30.figure_id,
        REV29.figure_id,
    ]
    # Each operand is an item of its own, so that it can open its own card.
    assert sources.items["CALC-001"].kind == "calculation"
    assert sources.items[REV29.figure_id].kind == "figure"


def test_ut_a_52_an_operand_quoted_from_a_passage_is_a_passage(library: WrittenLibrary) -> None:
    """BR-U4-58: an operand that is a quoted figure opens a passage card."""
    answer = CheckedAnswer(
        [],
        [FigureRow("Total", 2030, "1,262", "", "CALC-003", "12 + 1,250", False, True)],
        [],
        [],
        [],
        [],
        "answered",
        [],
    )
    sources = _build(library, answer, QUOTED_INPUT)

    assert sources.complete
    assert sources.calculations["CALC-003"].based_on_quoted
    assert [sources.items[item].kind for item in ("CALC-003", P_PROSE, P_TABLE)] == [
        "calculation",
        "passage",
        "passage",
    ]
    assert sources.figure_marks[0].level == "none"


def test_ut_a_53_without_an_evidence_record_the_calculations_are_left_out(
    library: WrittenLibrary,
) -> None:
    """UT-A-53: the conversation was cleared; ``complete`` is false and nothing fails."""
    registry, conversation_id = _registry(DIFFERENCE, GROWTH)
    registry.clear(conversation_id)
    options: dict[str, Any] = {"passages": library.passages, "figures": library.figures}

    for cleared in (
        build_sources(ANSWER, conversation_id, registry=registry, **options),
        build_sources(ANSWER, "an-unknown-conversation", registry=registry, **options),
        build_sources(ANSWER, conversation_id, registry=None, **options),
    ):
        assert not cleared.complete
        assert cleared.calculations == {}
        assert cleared.items["CALC-002"].found is False
        assert cleared.items["CALC-002"].kind == "calculation"
        # What the library holds is still there.
        assert cleared.items[REV30.figure_id].found and cleared.items[P_TABLE].found
        assert cleared.quote_marks[0].found
        assert [mark.level for mark in cleared.figure_marks] == [
            "none",
            "cell",
            "value",
            "none",
            "passage",
        ]


def test_ut_a_54_a_cited_id_that_the_library_does_not_hold_is_marked_not_found(
    library: WrittenLibrary,
) -> None:
    """UT-A-54."""
    answer = CheckedAnswer(
        sentences=[AnswerSentence("A sentence.", [MISSING_PASSAGE, MISSING_FIGURE], "topic")],
        figures=[FigureRow("Stores", 2030, "12", "", MISSING_PASSAGE, None, True, False, 2030)],
        quotes=[QuoteItem("Demand was strong in every region", MISSING_PASSAGE, 2030, "demand")],
        comparison=[],
        gaps=[],
        notes=[],
        scope="answered",
        suggestions=[],
    )
    sources = _build(library, answer)

    for item_id, kind in ((MISSING_PASSAGE, "passage"), (MISSING_FIGURE, "figure")):
        item = sources.items[item_id]
        assert (item.kind, item.found) == (kind, False)
        assert item.ticker is None and item.report_year is None and item.section is None
    assert (sources.quote_marks[0].found, sources.quote_marks[0].span) == (False, None)
    assert sources.figure_marks[0].level == "passage"


def test_ut_a_55_building_the_sources_changes_no_field_of_the_answer(
    library: WrittenLibrary,
) -> None:
    """UT-A-55."""
    answer = copy.deepcopy(ANSWER)
    _build(library, answer)
    assert answer == ANSWER


def test_ut_a_55_a_failure_of_one_part_leaves_the_rest_and_the_answer(
    library: WrittenLibrary, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BR-U4-25: a part that fails is left out and ``complete`` is false."""

    def broken(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("a failure with a path C:\\secret")

    answer = copy.deepcopy(ANSWER)
    monkeypatch.setattr(sources_module, "quote_span", broken)
    monkeypatch.setattr(sources_module, "quoted_figure_mark", broken)

    sources = _build(library, answer)

    assert not sources.complete
    assert answer == ANSWER
    assert [mark.found for mark in sources.quote_marks] == [False, False]
    assert [mark.level for mark in sources.figure_marks] == [
        "none",
        "passage",
        "passage",
        "none",
        "passage",
    ]
    assert sources.items[P_TABLE].found and "CALC-002" in sources.calculations


def test_ut_a_55_a_failing_store_never_raises(library: WrittenLibrary) -> None:
    """BR-U4-25: ``build_sources`` never raises."""

    class Broken:
        def __getattr__(self, name: str) -> Any:
            raise RuntimeError(name)

    registry, conversation_id = _registry(DIFFERENCE, GROWTH)
    sources = build_sources(
        ANSWER,
        conversation_id,
        passages=Broken(),
        figures=Broken(),
        registry=registry,  # type: ignore[arg-type]
    )

    assert not sources.complete
    assert len(sources.quote_marks) == 2 and len(sources.figure_marks) == 5
    assert "CALC-002" in sources.calculations
    empty = empty_sources()
    assert (empty.complete, empty.items, empty.calculations) == (False, {}, {})
