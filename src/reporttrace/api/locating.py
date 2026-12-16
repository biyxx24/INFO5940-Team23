"""Where a cited quote or a quoted figure stands in the stored text of its passage.

A place is returned only when code proves it from the stored text (BR-U4-43). Nothing here
compares text by a rule of its own: the quote is found in the comparison form that
``normalise_quote`` of U2 builds, and the table is read with ``table_rows`` of U3. No place
is ever returned only because a number looks the same.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from reporttrace.agent.checking import figure_quoted_in_passage, normalise_quote
from reporttrace.agent.tables import TableRow, cells_with, content_words, names, table_rows
from reporttrace.api.schemas import FigureMark, Span
from reporttrace.domain import Figure, Passage
from reporttrace.tools.numbers import find_numbers

_OUTER_QUOTES = "\"'"
# The scales that a table may name for a filed figure (BR-U4-49).
_SCALE_WORD = re.compile(r"\bin\s+(thousands|millions|billions)\b", re.IGNORECASE)
_FACTORS = {
    "thousands": Decimal(10) ** 3,
    "millions": Decimal(10) ** 6,
    "billions": Decimal(10) ** 9,
}
_PER_SHARE_MARK = "/shares"


# --- Quotes (BR-U4-45, BR-U4-46) ----------------------------------------------------------


def comparison_form(text: str) -> tuple[str, list[int]]:
    """The comparison form of a text, and for each of its characters the place of the
    stored character it came from.

    Each stored character is given to ``normalise_quote``. A character that comes back
    empty is white space, and a run of white space becomes one space. The first value
    equals ``normalise_quote(text)``; a contract test proves it.
    """
    characters: list[str] = []
    origins: list[int] = []
    gap: int | None = None
    for index, character in enumerate(text):
        normal = normalise_quote(character)
        if not normal:
            gap = index if gap is None else gap
            continue
        if gap is not None and characters:
            characters.append(" ")
            origins.append(gap)
        gap = None
        for piece in normal:
            characters.append(piece)
            origins.append(index)
    return "".join(characters), origins


def _needle(quote: str) -> str:
    """The words to look for: the comparison form of the quote, without a pair of outer
    quotation marks, as the answer check of U2 reads it."""
    cleaned = normalise_quote(quote)
    if len(cleaned) >= 2 and cleaned[0] in _OUTER_QUOTES and cleaned[-1] == cleaned[0]:
        cleaned = cleaned[1:-1].strip()
    return cleaned


def _places(form: str, needle: str) -> list[int]:
    """Every place of the needle in the form, also places that overlap."""
    places: list[int] = []
    start = form.find(needle)
    while start != -1:
        places.append(start)
        start = form.find(needle, start + 1)
    return places


def quote_span(quote: str, text: str) -> Span | None:
    """The stored characters of the first place of a quote in a passage, or ``None``.

    The case is kept. When the words stand more than once, the first place is returned.
    """
    needle = _needle(quote)
    if not needle:
        return None
    form, origins = comparison_form(text)
    start = form.find(needle)
    if start == -1:
        return None
    return Span(start=origins[start], end=origins[start + len(needle) - 1] + 1)


# --- The lines of a table row (BR-U4-47) --------------------------------------------------


@dataclass(frozen=True)
class _Line:
    """One line of the stored text: where its content stands, and its content after the
    white-space rule of ``table_rows``."""

    start: int
    end: int
    words: str


def _lines(text: str) -> list[_Line]:
    """The lines of the stored text that hold something, as ``table_rows`` reads them."""
    lines: list[_Line] = []
    offset = 0
    for raw, kept in zip(text.splitlines(), text.splitlines(keepends=True), strict=True):
        words = " ".join(raw.split())
        if words:
            lead = len(raw) - len(raw.lstrip())
            lines.append(_Line(offset + lead, offset + len(raw.rstrip()), words))
        offset += len(kept)
    return lines


def row_spans(row: TableRow, text: str) -> list[Span]:
    """Every place in the stored text where the line of the row stands.

    A row whose label stands on the line before covers both lines.
    """
    lines = _lines(text)
    spans = [Span(start=line.start, end=line.end) for line in lines if line.words == row.line]
    spans.extend(
        Span(start=first.start, end=second.end)
        for first, second in zip(lines, lines[1:], strict=False)
        if f"{first.words} {second.words}" == row.line
    )
    return sorted(spans, key=lambda span: span.start)


def _whole_number_places(number: str, text: str) -> list[int]:
    """The places where the number stands in the text as a whole number."""
    pattern = re.compile(r"(?<!\d)(?<!\d[.,])" + re.escape(number) + r"(?![.,]?\d)")
    return [match.start() for match in pattern.finditer(text)]


def _cell_span(number: str, row_span: Span, text: str) -> Span | None:
    """The cell, when its number stands exactly once in the line of its row."""
    places = _whole_number_places(number, text[row_span.start : row_span.end])
    if len(places) != 1:
        return None
    start = row_span.start + places[0]
    return Span(start=start, end=start + len(number))


def _column_year(row: TableRow, index: int, report_year: int) -> int | None:
    """The fiscal year above a cell, or ``None`` when the heading does not give it for
    certain: it counts only when its newest year is the fiscal year of the report."""
    if not row.years or max(row.years) != report_year or index >= len(row.years):
        return None
    return row.years[index]


# --- Quoted figures (BR-U4-47, BR-U4-48) --------------------------------------------------


def _value_mark(display_value: str, passage: Passage) -> FigureMark:
    """The characters of the value, when it stands exactly once in the passage as a whole
    number; otherwise nothing inside the passage."""
    needle = normalise_quote(display_value)
    if needle:
        form, origins = comparison_form(passage.text)
        places = _places(form, needle)
        if len(places) == 1 and figure_quoted_in_passage(display_value, passage.text):
            start = places[0]
            span = Span(start=origins[start], end=origins[start + len(needle) - 1] + 1)
            return FigureMark(level="value", cell=span)
    return FigureMark(level="passage")


def quoted_figure_mark(
    label: str, fiscal_year: int, display_value: str, passage: Passage
) -> FigureMark:
    """Where a figure that the answer quotes from a passage stands in that passage.

    The row and the column are confirmed only when exactly one cell writes the number, the
    label names its row, the heading gives the fiscal year of the figure above it, and the
    line of the row stands once in the stored text.
    """
    numbers = [number for number in find_numbers(display_value) if not number.looks_like_a_year]
    if len(numbers) == 1 and not numbers[0].is_percent and numbers[0].scale == 1:
        number = numbers[0].raw
        words = content_words(label)
        kept = [
            (row, index)
            for row, index in cells_with(number, table_rows(passage.text))
            if names(row, words) and _column_year(row, index, passage.fiscal_year) == fiscal_year
        ]
        if len(kept) == 1:
            row, _index = kept[0]
            spans = row_spans(row, passage.text)
            if len(spans) == 1:
                cell = _cell_span(number, spans[0], passage.text)
                return FigureMark(
                    level="cell" if cell else "row",
                    row=spans[0],
                    cell=cell,
                    column_year=fiscal_year,
                )
    return _value_mark(display_value, passage)


# --- Filed figures (BR-U4-49, priority 2) -------------------------------------------------


@dataclass(frozen=True)
class FiledPlace:
    """One table row of the report text that matches a filed figure in every check."""

    passage: Passage
    row: Span
    cell: Span | None


def _scale_factor(row: TableRow, unit: str) -> Decimal | None:
    """The scale of a row: exactly one of thousands, millions, and billions, named by the
    note of the table or by the label of the row. A per-share value has no scale."""
    if _PER_SHARE_MARK in unit:
        return Decimal(1)
    named = {match.group(1).lower() for match in _SCALE_WORD.finditer(f"{row.scale} {row.label}")}
    return _FACTORS[next(iter(named))] if len(named) == 1 else None


def _amount(cell: str) -> Decimal | None:
    try:
        return Decimal(cell.replace(",", ""))
    except (InvalidOperation, ValueError):
        return None


def filed_figure_places(
    figure: Figure, line_item_label: str, passages: list[Passage]
) -> list[FiledPlace]:
    """The rows of the given passages that match a filed figure, in their order.

    The caller gives the passages of the report of the same company and of the source
    fiscal year of the figure, and nothing else. A row matches when the filed label or the
    name of the line item names it, the heading gives the fiscal year of the figure above
    one cell, the table names one scale (or the value is per share), and the cell times the
    scale equals the filed value exactly, without its sign.
    """
    words = content_words(figure.filed_label) | content_words(line_item_label)
    wanted = abs(figure.value)
    places: list[FiledPlace] = []
    for passage in passages:
        if passage.ticker != figure.ticker or passage.fiscal_year != figure.source_fiscal_year:
            continue
        for row in table_rows(passage.text):
            if not names(row, words):
                continue
            columns = [
                index
                for index in range(len(row.cells))
                if _column_year(row, index, passage.fiscal_year) == figure.fiscal_year
            ]
            if len(columns) != 1:
                continue
            index = columns[0]
            factor = _scale_factor(row, figure.unit)
            amount = _amount(row.cells[index]) if row.cells[index] else None
            if row.percent[index] or factor is None or amount is None:
                continue
            if amount * factor != wanted:
                continue
            spans = row_spans(row, passage.text)
            if len(spans) != 1:
                continue
            cell = _cell_span(row.cells[index], spans[0], passage.text)
            places.append(FiledPlace(passage=passage, row=spans[0], cell=cell))
    return places
