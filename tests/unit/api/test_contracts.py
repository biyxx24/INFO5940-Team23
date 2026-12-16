"""Contracts with U2 and U3 that U4 depends on: UT-A-06 and UT-A-07.

They fail when a public name that U4 calls changes, so that a change of another unit is
seen in a test of U4 and not on the page.
"""

from __future__ import annotations

import dataclasses
import inspect
from datetime import date
from decimal import Decimal

from reporttrace.agent import tables
from reporttrace.agent.checking import figure_quoted_in_passage, normalise_quote, quote_in_passage
from reporttrace.agent.context import EvidenceRecord, id_kind
from reporttrace.agent.conversations import Conversation, ConversationRegistry
from reporttrace.agent.factory import new_checkpointer
from reporttrace.agent.service import QuestionService
from reporttrace.agent.tables import TableRow, cells_with, content_words, names, table_rows
from reporttrace.domain import Calculation, Figure, Passage, Selection
from reporttrace.tools.numbers import find_numbers

PASSAGE = Passage(
    "ABC-FY2030-ITEM7-0001", "ABC", 2030, "Item 7", 1, "Revenue 120 100", "https://www.sec.gov/x"
)
FIGURE = Figure(
    figure_id="ABC-FIG-REV-FY2030-R2030",
    ticker="ABC",
    line_item="revenue",
    filed_label="Revenues",
    fiscal_year=2030,
    period_start=date(2030, 1, 1),
    period_end=date(2030, 12, 31),
    value=Decimal("120000000"),
    unit="USD",
    source_fiscal_year=2030,
    filing_url="https://www.sec.gov/x",
)
CALCULATION = Calculation(
    "CALC-001", "difference", [Decimal("120"), Decimal("100")], ["A", "B"], Decimal("20"), "a - b"
)


def test_ut_a_06_the_registry_gives_the_conversation_with_its_evidence_record() -> None:
    """UT-A-06: ``ConversationRegistry.get`` and ``Conversation.evidence`` (UC-9)."""
    registry = ConversationRegistry(new_checkpointer())
    assert registry.get("unknown") is None

    conversation = registry.resolve(None, Selection("ABC", (2030,)))
    found = registry.get(conversation.conversation_id)

    assert isinstance(found, Conversation)
    assert isinstance(found.evidence, EvidenceRecord)
    assert isinstance(found.conversation_id, str) and found.conversation_id


def test_ut_a_06_the_read_methods_of_the_evidence_record_return_what_u4_expects() -> None:
    """UT-A-06: ``passage``, ``figure``, ``calculation`` and the three lists."""
    record = EvidenceRecord()
    record.add_passages([PASSAGE])
    record.add_figures([FIGURE])
    record.add_calculation(CALCULATION)

    assert record.passage(PASSAGE.evidence_id) == PASSAGE
    assert record.figure(FIGURE.figure_id) == FIGURE
    assert record.calculation("CALC-001") == CALCULATION
    assert record.passage("ABC-FY2030-ITEM7-9999") is None
    assert record.figure("ABC-FIG-REV-FY2029-R2029") is None
    assert record.calculation("CALC-999") is None
    assert record.passages() == [PASSAGE]
    assert record.figures() == [FIGURE]
    assert record.calculations() == [CALCULATION]
    fields = {item.name for item in dataclasses.fields(Calculation)}
    assert {
        "calculation_id",
        "operation",
        "operands",
        "operand_sources",
        "result",
        "formula",
        "based_on_quoted",
        "fiscal_year",
        "unit",
    } <= fields


def test_ut_a_06_the_service_has_ask_and_clear() -> None:
    """UT-A-06: the two methods of the question service that U4 calls."""
    assert list(inspect.signature(QuestionService.ask).parameters) == ["self", "request"]
    assert list(inspect.signature(QuestionService.clear).parameters) == [
        "self",
        "conversation_id",
    ]


def test_ut_a_07_the_table_reader_of_u3_has_the_names_and_fields_that_u4_uses() -> None:
    """UT-A-07: ``table_rows``, ``cells_with``, ``names``, ``content_words``, ``TableRow``."""
    assert {item.name for item in dataclasses.fields(TableRow)} == {
        "label",
        "cells",
        "percent",
        "years",
        "scale",
        "line",
    }
    text = "(in millions)\n2030 2029\nTotal revenue 120 100\nGrowth 20 % 5 %"
    rows = table_rows(text)

    assert isinstance(rows, tuple) and len(rows) == 2
    first = rows[0]
    assert (first.label, first.cells, first.percent) == (
        "Total revenue",
        ("120", "100"),
        (False, False),
    )
    assert first.years == (2030, 2029)
    assert "millions" in first.scale
    assert first.line == "Total revenue 120 100"
    assert cells_with("120", rows) == [(first, 0)]
    assert cells_with("20", rows) == []  # a percentage cell is never matched
    assert names(first, content_words("total revenues of the year"))
    assert not names(first, content_words("net income"))
    assert all(callable(item) for item in (tables.table_rows, tables.cells_with, tables.names))


def test_ut_a_07_the_number_and_quote_helpers_of_u2_behave_as_u4_expects() -> None:
    """UT-A-07: ``find_numbers``, ``figure_quoted_in_passage``, ``id_kind``, and the two
    quote functions."""
    numbers = find_numbers("$1,234 million in 2030")
    assert [number.raw for number in numbers if not number.looks_like_a_year] == ["1,234"]
    plain = find_numbers("1,234")[0]
    assert (plain.raw, plain.is_percent, plain.scale) == ("1,234", False, 1)
    assert find_numbers("12.5%")[0].is_percent

    assert figure_quoted_in_passage("1,234", "Revenue 1,234 900")
    assert not figure_quoted_in_passage("234", "Revenue 1,234 900")

    assert id_kind("ABC-FY2030-ITEM7-0001") == "passage"
    assert id_kind("ABC-FIG-REV-FY2030-R2030") == "figure"
    assert id_kind("CALC-001") == "calculation"
    assert id_kind("something else") is None

    assert normalise_quote("a “b” —\n c") == 'a "b" - c'
    assert quote_in_passage("demand was strong", "Overall demand  was\nstrong this year.")
