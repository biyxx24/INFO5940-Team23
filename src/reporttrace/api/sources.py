"""The ``sources`` of an answer: what the page needs to open a card and to mark a place
without a second question to the model (BR-U4-24).

Everything here is read from the library and from the evidence record of the conversation,
after the answer passed the answer check. Nothing comes from the model, and no field of the
answer is changed. A part that cannot be built is left out and ``complete`` is false; the
checked answer is still sent (BR-U4-25).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from reporttrace.agent.context import EvidenceRecord, id_kind
from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.api.locating import quote_span, quoted_figure_mark
from reporttrace.api.schemas import (
    AnswerSources,
    CalculationSource,
    FigureMark,
    OperandSource,
    QuoteMark,
    SourceItem,
    grouped_number,
    plain_number,
)
from reporttrace.domain import Calculation, CheckedAnswer, FigureRow, Passage
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.passages import PassageStore

logger = logging.getLogger(__name__)

PASSAGE = "passage"
FIGURE = "figure"
CALCULATION = "calculation"


def cited_ids(answer: CheckedAnswer) -> list[str]:
    """Every ID that the answer cites, once, in the order of the answer."""
    ids: list[str] = []
    for sentence in answer.sentences:
        ids.extend(sentence.citations)
    ids.extend(row.source_id for row in answer.figures)
    ids.extend(quote.evidence_id for quote in answer.quotes)
    for comparison in answer.comparison:
        for year in sorted(comparison.cells):
            for sentence in comparison.cells[year]:
                ids.extend(sentence.citations)
    return list(dict.fromkeys(ids))


def empty_sources() -> AnswerSources:
    """The sources when nothing could be built."""
    return AnswerSources(complete=False, items={}, quote_marks=[], figure_marks=[], calculations={})


@dataclass
class _Builder:
    passages: PassageStore
    figures: FigureStore
    record: EvidenceRecord | None
    complete: bool = True
    items: dict[str, SourceItem] = field(default_factory=dict)
    calculations: dict[str, CalculationSource] = field(default_factory=dict)
    _titles: dict[tuple[str, int], dict[str, str]] = field(default_factory=dict)
    _passages: dict[str, Passage | None] = field(default_factory=dict)

    def failed(self, part: str, error: Exception) -> None:
        # Only the type is logged: the text of an exception may hold report text or a path.
        logger.warning("sources: %s could not be built: %s", part, type(error).__name__)
        self.complete = False

    def passage(self, evidence_id: str) -> Passage | None:
        """The stored passage of the library, read once for an answer."""
        if evidence_id not in self._passages:
            self._passages[evidence_id] = self.passages.get(evidence_id)
        return self._passages[evidence_id]

    def _title(self, passage: Passage) -> str | None:
        key = (passage.ticker, passage.fiscal_year)
        if key not in self._titles:
            self._titles[key] = dict(self.passages.list_section_titles(*key))
        return self._titles[key].get(passage.section) or None

    def add(self, item_id: str) -> None:
        """Add the item of one cited ID, and for a calculation its details and operands."""
        if item_id in self.items:
            return
        kind = id_kind(item_id)
        if kind == PASSAGE:
            self.items[item_id] = self._passage_item(item_id)
        elif kind == FIGURE:
            self.items[item_id] = self._figure_item(item_id)
        elif kind == CALCULATION:
            self._add_calculation(item_id)
        else:
            self.complete = False

    def _passage_item(self, evidence_id: str) -> SourceItem:
        passage = self.passage(evidence_id)
        if passage is None:
            return SourceItem(id=evidence_id, kind="passage", found=False)
        return SourceItem(
            id=evidence_id,
            kind="passage",
            found=True,
            ticker=passage.ticker,
            fiscal_year=passage.fiscal_year,
            report_year=passage.fiscal_year,
            section=passage.section,
            section_title=self._title(passage),
        )

    def _figure_item(self, figure_id: str) -> SourceItem:
        figure = self.figures.get(figure_id)
        if figure is None:
            return SourceItem(id=figure_id, kind="figure", found=False)
        return SourceItem(
            id=figure_id,
            kind="figure",
            found=True,
            ticker=figure.ticker,
            fiscal_year=figure.fiscal_year,
            report_year=figure.source_fiscal_year,
            label=figure.filed_label,
            unit=figure.unit,
        )

    def _add_calculation(self, calculation_id: str) -> None:
        calculation = self.record.calculation(calculation_id) if self.record else None
        if calculation is None:
            # The conversation is no longer there: "no details", not an error (BR-U4-33).
            self.items[calculation_id] = SourceItem(
                id=calculation_id, kind="calculation", found=False
            )
            self.complete = False
            return
        self.items[calculation_id] = SourceItem(
            id=calculation_id,
            kind="calculation",
            found=True,
            fiscal_year=calculation.fiscal_year,
            label=calculation.operation,
            unit=calculation.unit,
        )
        self.calculations[calculation_id] = _calculation_source(calculation)
        # An operand is a citation of its own; a calculation that is an operand is followed.
        for source_id in calculation.operand_sources:
            self.add(source_id)


def _calculation_source(calculation: Calculation) -> CalculationSource:
    return CalculationSource(
        calculation_id=calculation.calculation_id,
        operation=calculation.operation,
        formula=calculation.formula,
        result=plain_number(calculation.result),
        unit=calculation.unit,
        fiscal_year=calculation.fiscal_year,
        based_on_quoted=calculation.based_on_quoted,
        operands=[
            OperandSource(
                value=plain_number(value), value_text=grouped_number(value), source_id=source_id
            )
            for value, source_id in zip(
                calculation.operands, calculation.operand_sources, strict=False
            )
        ],
    )


def _figure_mark(row: FigureRow, builder: _Builder) -> FigureMark:
    """The mark of one figure row. Only a row quoted from a passage can have one."""
    if id_kind(row.source_id) != PASSAGE:
        return FigureMark(level="none")
    passage = builder.passage(row.source_id)
    if passage is None:
        return FigureMark(level="passage")
    return quoted_figure_mark(row.label, row.fiscal_year, row.display_value, passage)


def build_sources(
    answer: CheckedAnswer,
    conversation_id: str,
    *,
    passages: PassageStore,
    figures: FigureStore,
    registry: ConversationRegistry | None,
) -> AnswerSources:
    """Build the sources of a checked answer. It never raises and never changes the answer."""
    conversation = registry.get(conversation_id) if registry is not None else None
    builder = _Builder(passages, figures, conversation.evidence if conversation else None)

    for item_id in cited_ids(answer):
        try:
            builder.add(item_id)
        except Exception as error:
            builder.failed("an item", error)

    quote_marks: list[QuoteMark] = []
    for quote in answer.quotes:
        mark = QuoteMark(found=False)
        try:
            passage = builder.passage(quote.evidence_id)
            span = quote_span(quote.text, passage.text) if passage is not None else None
            mark = QuoteMark(found=span is not None, span=span)
        except Exception as error:
            builder.failed("a quote mark", error)
        quote_marks.append(mark)

    figure_marks: list[FigureMark] = []
    for row in answer.figures:
        quoted = id_kind(row.source_id) == PASSAGE
        figure_mark = FigureMark(level="passage" if quoted else "none")
        try:
            figure_mark = _figure_mark(row, builder)
        except Exception as error:
            builder.failed("a figure mark", error)
        figure_marks.append(figure_mark)

    return AnswerSources(
        complete=builder.complete,
        items=builder.items,
        quote_marks=quote_marks,
        figure_marks=figure_marks,
        calculations=builder.calculations,
    )
