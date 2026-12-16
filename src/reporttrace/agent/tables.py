"""Reading the tables of a passage (C6, U3; change request UC-7).

A passage keeps a table of the report as lines of text: a heading with the fiscal years of
the columns, and one line for each row, with the label of the row first and its cells after
it. The answer check of U2 confirms that a number stands in a cited passage, but it cannot
tell in which row and in which column the number stands. This module reads the lines, so
that U3 can

- refuse a table number that is named by the label of another row, stated for another
  fiscal year than that of its column, or given in another scale than that of its table
  (``with_table_failures``), and
- show the model the rows that a failed number belongs to (``related_rows``).

The guard only adds failures to the result of the answer check. It never removes one, and it
changes nothing in U2. Where the lines of a passage do not give the row or the column of a
number for certain, the guard says nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import lru_cache

from reporttrace.agent.answer_schema import AgentAnswer, AgentSentence
from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import CheckFailure, CheckResult, Passage
from reporttrace.tools.numbers import (
    ShownNumber,
    find_numbers,
    number_matches,
    read_sentence,
    word_set,
)

# The reasons of the table guard. They stand next to the reasons of the answer check.
TABLE_ROW = "table_wrong_row"
TABLE_YEAR = "table_wrong_year"
TABLE_SCALE = "table_wrong_scale"

MIN_YEAR = 1990
MAX_YEAR = 2100
MIN_CELLS = 2
MIN_NAMED_WORDS = 2
MIN_DIGITS = 3
ROWS_PER_ITEM = 3
SCALE_LINE_LIMIT = 160

_DASHES = frozenset({"-", "–", "—"})
_SIGNS = frozenset({"$", "%", "(", ")"})
_CELL = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
_FOOTNOTE = re.compile(r"\s*\(\d+\)\s*$")
_MONTHS = word_set(
    "jan january feb february mar march apr april may jun june jul july aug august sep sept "
    "september oct october nov november dec december"
)
_SCALE = re.compile(r"\bin\s+(thousands|millions|billions)\b", re.IGNORECASE)
# The scale that a sentence names right after a number: "12,345, in millions of dollars".
_SCALE_AFTER = re.compile(r"[\s,;:(\[]*in\s+(thousands|millions|billions)\b", re.IGNORECASE)
_FACTORS = {
    "thousands": Decimal(10) ** 3,
    "millions": Decimal(10) ** 6,
    "billions": Decimal(10) ** 9,
}
_NOTE = re.compile(r"\(([^()]*)\)")
_STOP_WORDS = word_set("of and the to in for a an on by at or")
# A number after one of these words is what something is compared with.
_BASE_WORDS = word_set("from with versus vs than over against since after before")
_COMPARED = frozenset({"compared", "relative", "comparison"})
_FILLER_WORDS = word_set("a an the about approximately roughly nearly around")
_REPORT_AFTER = re.compile(r"\s+(?:annual\s+)?(?:report|form|filing|10-K)\b", re.IGNORECASE)
# The reasons for which the rows of a number are also looked for outside the cited passages.
_NUMBER_REASONS = frozenset({"unsupported_number", "unsupported_figure", "wrong_metric"})


@dataclass(frozen=True)
class TableRow:
    """One row of a table, as a passage writes it.

    ``cells`` are the numbers without signs, an empty text for an empty cell. ``years`` are
    the fiscal years of the cells and are empty when the passage does not give them.
    ``scale`` is the note of the heading on the unit and the scale, as written.
    """

    label: str
    cells: tuple[str, ...]
    percent: tuple[bool, ...]
    years: tuple[int, ...]
    scale: str
    line: str

    def described(self, evidence_id: str) -> str:
        """The row for the retry message: where it stands, its columns, and its scale."""
        columns = (
            "columns: " + ", ".join(str(year) for year in self.years)
            if self.years
            else "the passage does not give the years of the columns"
        )
        note = f"{columns}; {self.scale}" if self.scale else columns
        return f"[{evidence_id}] {self.line} ({note})"


# --- Reading the lines ---------------------------------------------------------------------


def _year(token: str) -> int | None:
    if len(token) == 4 and token.isdigit() and MIN_YEAR <= int(token) <= MAX_YEAR:
        return int(token)
    return None


def _heading_years(line: str) -> tuple[int, ...]:
    """The fiscal years of a heading line, in the order of the columns.

    From its first year to its end the line holds only years and the parts of dates, as in
    "2025 2024 2023" and "Jan 26, 2025 Jan 28, 2024". The years are different and in order.
    """
    tokens = line.split()
    first = next((index for index, token in enumerate(tokens) if _year(token)), None)
    if first is None:
        return ()
    years: list[int] = []
    for token in tokens[first:]:
        year = _year(token)
        day = token.rstrip(",")
        if year is not None:
            years.append(year)
        elif not (day.isdigit() and int(day) <= 31) and token.rstrip(".,").lower() not in _MONTHS:
            return ()
    ordered = sorted(years)
    if len(years) < MIN_CELLS or len(set(years)) != len(years):
        return ()
    return tuple(years) if years in (ordered, ordered[::-1]) else ()


def _scale_note(line: str) -> str | None:
    """The note of a heading that names the scale, such as "Amounts in millions"."""
    if not _SCALE.search(line):
        return None
    for note in _NOTE.findall(line):
        if _SCALE.search(note):
            return " ".join(note.split())
    return line if len(line) <= SCALE_LINE_LIMIT and not _year_in(line) else None


def _year_in(line: str) -> bool:
    return any(_year(token) for token in line.split())


def _cell_text(token: str) -> str | None:
    core = token.strip("()$%+")
    if len(core) > 1 and core.startswith("-"):
        core = core[1:]
    return core if _CELL.fullmatch(core) else None


def _split(line: str) -> tuple[str, tuple[str, ...], tuple[bool, ...]]:
    """The label of a line and the cells that end it."""
    tokens = line.split()
    cells: list[str] = []
    percent: list[bool] = []
    is_percent = False
    end = len(tokens)
    while end > 0:
        part = tokens[end - 1]
        if part in _SIGNS:
            is_percent = is_percent or part == "%"
        elif part in _DASHES:
            cells.append("")
            percent.append(False)
            is_percent = False
        else:
            text = _cell_text(part)
            if text is None:
                break
            cells.append(text)
            percent.append(is_percent or part.endswith("%"))
            is_percent = False
        end -= 1
    return " ".join(tokens[:end]), tuple(reversed(cells)), tuple(reversed(percent))


@lru_cache(maxsize=512)
def table_rows(text: str) -> tuple[TableRow, ...]:
    """The rows of the tables in the text of a passage.

    A row is a line that ends with two or more cells. When such a line has no label, the
    line before it is its label, if that line has no cells. A row gets the years of the
    heading above it only when it has one cell for each year.
    """
    rows: list[TableRow] = []
    years: tuple[int, ...] = ()
    scale = ""
    pending = ""
    rows_since_note = False
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            continue
        note = _scale_note(line)
        heading = _heading_years(line)
        if note:
            scale, rows_since_note = note, False
        elif heading and rows_since_note:
            # A new table with no note of its own: the note of the table before is not
            # taken over, because the passage does not say that it holds here too.
            scale = ""
        if heading:
            years, pending = heading, ""
            continue
        label, cells, percent = _split(line)
        if len(cells) < MIN_CELLS:
            pending = line if not cells else ""
            continue
        written = line if label else f"{pending} {line}"
        label = _FOOTNOTE.sub("", label or pending).strip()
        pending = ""
        if not re.search(r"[A-Za-z]", label):
            continue
        rows.append(
            TableRow(
                label=label,
                cells=cells,
                percent=percent,
                years=years if len(cells) == len(years) else (),
                scale=scale,
                line=written,
            )
        )
        rows_since_note = True
    return tuple(rows)


# --- Naming a row --------------------------------------------------------------------------


def _fold(word: str) -> str:
    """One form for the singular and the plural of a word."""
    if word.endswith(("sses", "xes")):
        return word[:-2]
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


@lru_cache(maxsize=2048)
def content_words(text: str) -> frozenset[str]:
    """The words of a text that carry meaning, in one form."""
    words = re.findall(r"[a-z]+", text.lower())
    return frozenset(_fold(word) for word in words if len(word) > 1 and word not in _STOP_WORDS)


def names(row: TableRow, words: frozenset[str]) -> bool:
    """True when the words hold every word of the label of the row."""
    label = content_words(row.label)
    return bool(label) and label <= words


def cells_with(number: str, rows: tuple[TableRow, ...]) -> list[tuple[TableRow, int]]:
    """The cells that write the number, each as its row and its place in the row."""
    return [
        (row, index)
        for row in rows
        for index, cell in enumerate(row.cells)
        if cell == number and not row.percent[index]
    ]


def _column_year(row: TableRow, index: int, passage: Passage) -> int | None:
    """The fiscal year of a cell, or ``None`` when the passage does not give it for certain.

    The years of a heading are taken as fiscal years only when the newest of them is the
    fiscal year of the report, which is so when the heading names the years of the report.
    """
    if not row.years or max(row.years) != passage.fiscal_year:
        return None
    return row.years[index]


# --- The table guard -----------------------------------------------------------------------


def _figure_reason(label: str, quoted_text: str, passage: Passage) -> str | None:
    """Check a figure quoted from a table: its label names its row, and it stands in the
    column of the fiscal year of its report, under which the figure row is shown."""
    numbers = [number for number in find_numbers(quoted_text) if not number.looks_like_a_year]
    if len(numbers) != 1 or numbers[0].is_percent or numbers[0].scale != 1:
        return None
    located = cells_with(numbers[0].raw, table_rows(passage.text))
    if not located:
        return None
    words = content_words(label)
    named = [(row, index) for row, index in located if names(row, words)]
    if not named:
        return TABLE_ROW
    years = [_column_year(row, index, passage) for row, index in named]
    if all(year is not None and year != passage.fiscal_year for year in years):
        return TABLE_YEAR
    return None


def _is_base(text: str, number: ShownNumber) -> bool:
    """True for a number that is only compared with: "up from 100", "compared to 100"."""
    words = [word.lower() for word in re.findall(r"[A-Za-z]+", text[: number.start])]
    while words and words[-1] in _FILLER_WORDS:
        words.pop()
    if not words:
        return False
    if words[-1] == "to":
        return len(words) > 1 and words[-2] in _COMPARED
    return words[-1] in _BASE_WORDS


def _scales(text: str) -> frozenset[str]:
    """The scales that a text names with "in": thousands, millions, billions."""
    return frozenset(match.group(1).lower() for match in _SCALE.finditer(text))


def _wrong_scale(text: str, number: ShownNumber, rows: list[TableRow]) -> bool:
    """True when the sentence gives a table number in a scale that its table does not name.

    The scale of the number is the one that the sentence names right after it, as in
    "12,345, in millions of dollars". It is wrong only when each row that can hold the
    number has a note on the scale, in its heading or in its label, and none of these
    notes names that scale. A row without such a note is not judged, and neither is a
    scale that stands elsewhere in the sentence.
    """
    stated = _SCALE_AFTER.match(text, number.end)
    if stated is None:
        return False
    notes = [_scales(f"{row.scale} {row.label}") for row in rows]
    return all(note and stated.group(1).lower() not in note for note in notes)


def _sentence_reason(sentence: AgentSentence, evidence: EvidenceRecord) -> str | None:
    """Check the numbers of a sentence that are cells of a table in a cited passage."""
    passages = [p for cited in sentence.citations if (p := evidence.passage(cited)) is not None]
    if not passages:
        return None
    text = sentence.text
    numbers, years = read_sentence(text)
    found: list[tuple[ShownNumber, list[tuple[Passage, TableRow, int]]]] = []
    for number in numbers:
        if number.is_percent or number.scale != 1:
            continue
        cells = [
            (passage, row, index)
            for passage in passages
            for row, index in cells_with(number.raw, table_rows(passage.text))
        ]
        if cells:
            found.append((number, cells))
    if not found:
        return None
    words = content_words(text)

    # The row: only when every number of the sentence is a cell, so that each named row can
    # be set against the numbers. A number fails when the sentence names none of its rows
    # but names in full a row that holds none of its numbers.
    if len(found) == len(numbers):
        used = {row for _, cells in found for _, row, _ in cells}
        spare = [
            row
            for passage in passages
            for row in table_rows(passage.text)
            if row not in used
            and len(content_words(row.label)) >= MIN_NAMED_WORDS
            and names(row, words)
        ]
        if spare and any(not any(names(row, words) for _, row, _ in cells) for _, cells in found):
            return TABLE_ROW

    # The column: the year of the cell is one of the fiscal years the sentence names, or
    # the fiscal year of the report when it names none.
    named_years = {mention.year for mention in years if not _REPORT_AFTER.match(text, mention.end)}
    for number, cells in found:
        if _is_base(text, number):
            continue
        own = [cell for cell in cells if names(cell[1], words)] or cells
        fits = False
        for passage, row, index in own:
            year = _column_year(row, index, passage)
            expected = named_years or {passage.fiscal_year}
            if year is None or year in expected:
                fits = True
                break
        if not fits:
            return TABLE_YEAR

    # The scale: the one that the sentence names after the number stands in the heading
    # of its table or in the label of its row.
    for number, cells in found:
        own = [cell for cell in cells if names(cell[1], words)] or cells
        if _wrong_scale(text, number, [row for _, row, _ in own]):
            return TABLE_SCALE
    return None


def table_failures(
    answer: AgentAnswer, evidence: EvidenceRecord, failed: set[tuple[str, int]]
) -> list[CheckFailure]:
    """The items that pass the answer check but misread a table (BR-U3-103, BR-U3-104,
    BR-U3-110).

    ``failed`` holds the items the answer check already refused; they are left alone. The
    comparison sentences are numbered as the answer check numbers them.
    """
    failures: list[CheckFailure] = []
    for index, sentence in enumerate(answer.answer):
        reason = None if ("answer", index) in failed else _sentence_reason(sentence, evidence)
        if reason:
            failures.append(CheckFailure("answer", index, reason, sentence.text, sentence.topic))
    for index, figure in enumerate(answer.figures):
        if ("figures", index) in failed or not figure.quoted_text:
            continue
        source = figure.source_id
        passage = evidence.passage(source)
        if passage is None or evidence.figure(source) or evidence.calculation(source):
            continue
        reason = _figure_reason(figure.label, figure.quoted_text, passage)
        if reason:
            failures.append(
                CheckFailure("figures", index, reason, figure.quoted_text, figure.label)
            )
    flat = 0
    for comparison_row in answer.comparison:
        for cell in comparison_row.cells:
            for sentence in cell.sentences:
                skip = ("comparison", flat) in failed
                reason = None if skip else _sentence_reason(sentence, evidence)
                if reason:
                    failures.append(
                        CheckFailure("comparison", flat, reason, sentence.text, sentence.topic)
                    )
                flat += 1
    return failures


def with_table_failures(
    result: CheckResult, answer: AgentAnswer, evidence: EvidenceRecord
) -> CheckResult:
    """The result of the answer check with the failures of the table guard added to it."""
    if answer.scope != "answered":
        return result
    failed = {(failure.part, failure.item_index) for failure in result.failures}
    added = table_failures(answer, evidence, failed)
    return CheckResult(failures=[*result.failures, *added]) if added else result


# --- The rows for the retry message --------------------------------------------------------


def _item(failure: CheckFailure, answer: AgentAnswer | None) -> tuple[str, list[str]]:
    """The text of a failed item and the IDs it cites."""
    index = failure.item_index
    if answer is not None:
        if failure.part == "answer" and index < len(answer.answer):
            return answer.answer[index].text, list(answer.answer[index].citations)
        if failure.part == "figures" and index < len(answer.figures):
            figure = answer.figures[index]
            return f"{figure.label} {figure.quoted_text or ''}", [figure.source_id]
        if failure.part == "comparison":
            sentences = [
                sentence
                for row in answer.comparison
                for cell in row.cells
                for sentence in cell.sentences
            ]
            if index < len(sentences):
                return sentences[index].text, list(sentences[index].citations)
    return f"{failure.topic} {failure.text}", []


def _same_amount(number: ShownNumber, row: TableRow, index: int) -> bool:
    """True when a cell writes the amount of a number, also in another form or scale."""
    cell = row.cells[index]
    if not cell or row.percent[index] != number.is_percent:
        return False
    if cell == number.raw:
        return True
    digits = re.sub(r"\D", "", number.raw)
    if len(digits) >= MIN_DIGITS and digits == re.sub(r"\D", "", cell):
        return True
    scale = _SCALE.search(row.scale)
    if scale is None or number.scale == 1:
        return False
    try:
        exact = Decimal(cell.replace(",", "")) * _FACTORS[scale.group(1).lower()]
        return number_matches(number.text, exact)
    except (InvalidOperation, ValueError, ArithmeticError):
        return False


def _rows_of(
    numbers: list[ShownNumber], words: frozenset[str], passages: list[Passage], *, named: bool
) -> list[str]:
    lines: list[str] = []
    for passage in passages:
        for row in table_rows(passage.text):
            holds = any(
                _same_amount(number, row, index)
                for number in numbers
                for index in range(len(row.cells))
            )
            is_named = (
                named and len(content_words(row.label)) >= MIN_NAMED_WORDS and names(row, words)
            )
            if holds or is_named:
                lines.append(row.described(passage.evidence_id))
    return list(dict.fromkeys(lines))


def related_rows(
    failure: CheckFailure,
    answer: AgentAnswer | None,
    evidence: EvidenceRecord,
    limit: int = ROWS_PER_ITEM,
) -> list[str]:
    """The table rows of the evidence that a failed item is about (BR-U3-105).

    They are the rows that write one of its numbers, also in another form or scale, and the
    rows of its cited passages that it names in full. For a number that no cited passage
    writes, the other passages of the conversation are read, the most recent first.
    """
    if failure.part == "quotes":
        return []
    text, cited = _item(failure, answer)
    numbers = [number for number in find_numbers(text) if not number.looks_like_a_year]
    words = content_words(text)
    passages = [p for item in cited if (p := evidence.passage(item)) is not None]
    lines = _rows_of(numbers, words, passages, named=True)
    if not lines and numbers and failure.reason in _NUMBER_REASONS:
        cited_ids = {passage.evidence_id for passage in passages}
        others = [p for p in reversed(evidence.passages()) if p.evidence_id not in cited_ids]
        lines = _rows_of(numbers, words, others, named=False)
    return lines[:limit]
