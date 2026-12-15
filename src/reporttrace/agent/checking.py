"""The answer check (C8, U2): what of the agent's answer the evidence supports.

Plain code with no model call and no network (FR-8.1). ``AnswerChecker.check`` finds the
failures; ``AnswerChecker.build_checked_answer`` drops them, adds neutral gap lines, and builds
the answer that is shown (BR-U2-23 to BR-U2-48).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from reporttrace.agent.answer_schema import AgentAnswer, AgentSentence
from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import (
    AnswerSentence,
    Calculation,
    CheckedAnswer,
    CheckFailure,
    CheckResult,
    ComparisonRow,
    FigureRow,
    GapItem,
    QuoteItem,
    RemovedItem,
    Selection,
)
from reporttrace.tools.formatting import PERCENT_OPERATIONS, display_value, round_half_up

# --- Quotes (BR-U2-30, BR-U2-31) ----------------------------------------------------------

_QUOTE_MAP = str.maketrans(
    {
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u2033": '"',
        "\u2018": "'",
        "\u2019": "'",
        "\u2032": "'",
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
)
MIN_QUOTE_WORDS = 3


def normalise_quote(text: str) -> str:
    """Unify quotation marks, apostrophes, and dashes, and collapse white space (case is kept)."""
    return " ".join(text.translate(_QUOTE_MAP).split())


def _strip_outer_quotes(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] in "\"'" and text[-1] == text[0]:
        return text[1:-1].strip()
    return text


def _has_ellipsis(text: str) -> bool:
    return "..." in text or "\u2026" in text


def quote_in_passage(quote: str, passage_text: str, *, min_words: int = MIN_QUOTE_WORDS) -> bool:
    """True when the quote appears in the passage after normalisation (BR-U2-31)."""
    cleaned = _strip_outer_quotes(normalise_quote(quote))
    if _has_ellipsis(cleaned) or len(cleaned.split()) < min_words:
        return False
    return cleaned in normalise_quote(passage_text)


# --- Numbers (BR-U2-34 to BR-U2-36) -------------------------------------------------------

_ID_RE = re.compile(
    r"[A-Z]{1,5}-FY\d{4}-[A-Z0-9]{4,8}-\d{4}|[A-Z]{1,5}-FIG-[A-Z0-9]{2,12}-FY\d{4}-R\d{4}|CALC-\d{3}"
)
_NUMBER_RE = re.compile(
    r"(?<![\w.,])(?P<cur>\$\s?)?(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?P<dec>\.\d+)?(?!\w)"
    r"(?:\s?(?P<suf>%|percent\b|thousand\b|million\b|billion\b|trillion\b))?",
    re.IGNORECASE,
)
_LABEL_BEFORE_RE = re.compile(r"\b(item|items|note|notes)\s*$", re.IGNORECASE)
_SCALES = {
    "thousand": Decimal(10) ** 3,
    "million": Decimal(10) ** 6,
    "billion": Decimal(10) ** 9,
    "trillion": Decimal(10) ** 12,
}
MIN_YEAR, MAX_YEAR = 1990, 2100


@dataclass(frozen=True)
class ShownNumber:
    """One number found in a text."""

    raw: str
    digits: Decimal
    decimals: int
    scale: Decimal
    is_percent: bool
    is_currency: bool

    @property
    def value(self) -> Decimal:
        """The number after its scale word."""
        return self.digits * self.scale

    @property
    def written(self) -> str:
        """The digits as written, for example ``391,035`` or ``6.11``."""
        return self.raw


def find_numbers(text: str) -> list[ShownNumber]:
    """Every number in a text, without years, Item and Note numbers, and IDs (BR-U2-34)."""
    cleaned = _ID_RE.sub(" ", text.translate(_QUOTE_MAP))
    numbers: list[ShownNumber] = []
    for match in _NUMBER_RE.finditer(cleaned):
        integer, decimal_part = match.group("int"), match.group("dec") or ""
        suffix = (match.group("suf") or "").lower()
        currency = match.group("cur") is not None
        if _LABEL_BEFORE_RE.search(cleaned[: match.start()]):
            continue
        if cleaned[match.end() : match.end() + 2].upper() in ("-K", "-Q"):
            continue
        whole = int(integer.replace(",", ""))
        if (
            not currency
            and not decimal_part
            and not suffix
            and "," not in integer
            and len(integer) == 4
            and MIN_YEAR <= whole <= MAX_YEAR
        ):
            continue
        written = integer + decimal_part
        numbers.append(
            ShownNumber(
                raw=written,
                digits=Decimal(written.replace(",", "")),
                decimals=len(decimal_part) - 1 if decimal_part else 0,
                scale=_SCALES.get(suffix, Decimal(1)),
                is_percent=suffix in ("%", "percent"),
                is_currency=currency,
            )
        )
    return numbers


def _matches(number: ShownNumber, exact: Decimal) -> bool:
    return round_half_up(abs(exact) / number.scale, number.decimals) == number.digits


def number_matches(shown: str, exact: Decimal) -> bool:
    """True when ``exact``, rounded to the precision shown, equals the shown number (FR-6.6)."""
    found = find_numbers(shown)
    return len(found) == 1 and _matches(found[0], exact)


def _number_in_passage(number: ShownNumber, passage_text: str) -> bool:
    text = normalise_quote(passage_text)
    return number.written in text or number.written.replace(",", "") in text.replace(",", "")


def number_supported(number: ShownNumber, cited: list[str], evidence: EvidenceRecord) -> bool:
    """A cited figure, calculation, or passage supports the number (BR-U2-36)."""
    for item_id in cited:
        figure = evidence.figure(item_id)
        if figure is not None and not number.is_percent and _matches(number, figure.value):
            return True
        calculation = evidence.calculation(item_id)
        if calculation is not None and _calculation_supports(number, calculation):
            return True
        passage = evidence.passage(item_id)
        if passage is not None and _number_in_passage(number, passage.text):
            return True
    return False


def _calculation_supports(number: ShownNumber, calculation: Calculation) -> bool:
    is_percent_result = calculation.operation in PERCENT_OPERATIONS
    if number.is_percent:
        return is_percent_result and _matches(number, calculation.result)
    if not is_percent_result and _matches(number, calculation.result):
        return True
    return any(_matches(number, operand) for operand in calculation.operands)


# --- Gap lines (BR-U2-40) -----------------------------------------------------------------

FALLBACK_GAP = "No supported statement on part of the question."
MAX_TOPIC_LENGTH = 80


def gap_line(topic: str, suffix: str = "") -> str:
    """A neutral line about what is missing; it never carries a number, quote, or ID."""
    cleaned = " ".join(topic.split()).rstrip(". ")
    if not cleaned or re.search(r"\d|[\"\u201c\u201d]", cleaned) or _ID_RE.search(cleaned):
        return FALLBACK_GAP
    if len(cleaned) > MAX_TOPIC_LENGTH:
        cut = cleaned[:MAX_TOPIC_LENGTH]
        cleaned = cut.rsplit(" ", 1)[0] if " " in cut else cut
    return f"No supported statement on {cleaned}{suffix}."


# --- The checker --------------------------------------------------------------------------

_INLINE_QUOTE_RE = re.compile(r'"([^"]+)"')
NOTE_OUTSIDE = "The annual reports cannot answer this question."
NOTE_NO_ANSWER = "No supported answer was found in the selected reports."
NOTE_LIMIT = "The search limit of 10 steps was reached; the answer uses the evidence found so far."


class AnswerChecker:
    """Checks one answer against the evidence of its conversation."""

    def __init__(self, selection: Selection) -> None:
        self.selection = selection

    # Checking ------------------------------------------------------------------------

    def check(self, answer: AgentAnswer, evidence: EvidenceRecord) -> CheckResult:
        """Check sentences, figures, quotes, and comparison cells (FR-8.2 to FR-8.4)."""
        if answer.scope != "answered":
            return CheckResult(failures=[])
        failures: list[CheckFailure] = []
        for index, sentence in enumerate(answer.answer):
            reason = self._sentence_reason(sentence, evidence, cell_year=None)
            if reason:
                failures.append(
                    CheckFailure("answer", index, reason, sentence.text, sentence.topic)
                )
        for index, figure in enumerate(answer.figures):
            if not self._figure_ok(figure.source_id, figure.quoted_text, evidence):
                failures.append(
                    CheckFailure(
                        "figures",
                        index,
                        "unsupported_figure",
                        figure.quoted_text or "",
                        figure.label,
                    )
                )
        for index, quote in enumerate(answer.quotes):
            reason = self._quote_reason(quote.text, quote.evidence_id, evidence)
            if reason:
                failures.append(CheckFailure("quotes", index, reason, quote.text, quote.topic))
        for index, (year, sentence) in enumerate(_comparison_sentences(answer)):
            reason = self._sentence_reason(sentence, evidence, cell_year=year)
            if reason:
                failures.append(
                    CheckFailure("comparison", index, reason, sentence.text, sentence.topic)
                )
        return CheckResult(failures=failures)

    def _sentence_reason(
        self, sentence: AgentSentence, evidence: EvidenceRecord, cell_year: int | None
    ) -> str | None:
        if not sentence.citations or not all(evidence.contains(c) for c in sentence.citations):
            return "no_valid_citation"
        if cell_year is not None:
            if cell_year not in self.selection.fiscal_years:
                return "wrong_year"
            for cited in sentence.citations:
                year = evidence.fiscal_year_of(cited)
                if year is not None and year != cell_year:
                    return "wrong_year"
        for number in find_numbers(sentence.text):
            if not number_supported(number, sentence.citations, evidence):
                return "unsupported_number"
        passages = [p for c in sentence.citations if (p := evidence.passage(c)) is not None]
        for quoted in _INLINE_QUOTE_RE.findall(normalise_quote(sentence.text)):
            if not any(quote_in_passage(quoted, p.text, min_words=1) for p in passages):
                return "quote_not_found"
        return None

    @staticmethod
    def _figure_ok(source_id: str, quoted_text: str | None, evidence: EvidenceRecord) -> bool:
        if evidence.figure(source_id) is not None or evidence.calculation(source_id) is not None:
            return True
        passage = evidence.passage(source_id)
        if passage is None or not quoted_text or not re.search(r"\d", quoted_text):
            return False
        return normalise_quote(quoted_text) in normalise_quote(passage.text)

    @staticmethod
    def _quote_reason(text: str, evidence_id: str, evidence: EvidenceRecord) -> str | None:
        passage = evidence.passage(evidence_id)
        if passage is None:
            return "no_valid_citation"
        if not quote_in_passage(text, passage.text):
            return "quote_not_found"
        return None

    # Building the shown answer ----------------------------------------------------------

    def build_checked_answer(
        self,
        answer: AgentAnswer,
        result: CheckResult,
        evidence: EvidenceRecord,
        limit_reached: bool,
        attempt: int = 1,
    ) -> tuple[CheckedAnswer, list[RemovedItem]]:
        """Drop what failed, add neutral gap lines, and return the removed items (FR-8.7)."""
        failed = {(f.part, f.item_index): f.reason for f in result.failures}
        removed: list[RemovedItem] = []
        gaps: list[str] = [gap_line(gap.topic) for gap in answer.not_found]
        notes: list[str] = []

        suggestions = []
        for text in answer.suggestions:
            if re.search(r"\d|[\"\u201c\u201d]", text):
                removed.append(RemovedItem("suggestions", text, "suggestion_with_claim", attempt))
            else:
                suggestions.append(text)

        if answer.scope != "answered":
            for part, texts in _all_texts(answer):
                removed.extend(RemovedItem(part, t, "outside_scope", attempt) for t in texts)
            note = (
                NOTE_OUTSIDE
                if answer.scope == "outside_reports"
                else f"The selection covers {self.selection.ticker} only."
            )
            return self._finish([], [], [], [], gaps, [note], answer.scope, suggestions), removed

        sentences: list[AnswerSentence] = []
        for index, sentence in enumerate(answer.answer):
            reason = failed.get(("answer", index))
            if reason:
                removed.append(RemovedItem("answer", sentence.text, reason, attempt))
                gaps.append(gap_line(sentence.topic))
            else:
                sentences.append(_shown_sentence(sentence))

        comparison = self._comparison(answer, failed, gaps, removed, attempt)

        figures: list[FigureRow] = []
        for index, figure in enumerate(answer.figures):
            reason = failed.get(("figures", index))
            if reason:
                removed.append(
                    RemovedItem("figures", f"{figure.label}: {figure.source_id}", reason, attempt)
                )
                gaps.append(gap_line(figure.label))
            else:
                figures.append(
                    _figure_row(figure.label, figure.source_id, figure.quoted_text, evidence)
                )

        quotes: list[QuoteItem] = []
        for index, quote in enumerate(answer.quotes):
            reason = failed.get(("quotes", index))
            passage = evidence.passage(quote.evidence_id)
            if reason or passage is None:
                removed.append(
                    RemovedItem("quotes", quote.text, reason or "no_valid_citation", attempt)
                )
                gaps.append(gap_line(quote.topic))
            else:
                text = _strip_outer_quotes(quote.text)
                quotes.append(QuoteItem(text, quote.evidence_id, passage.fiscal_year, quote.topic))

        if not sentences:
            notes.append(NOTE_NO_ANSWER)
        if limit_reached:
            notes.append(NOTE_LIMIT)
        return (
            self._finish(
                sentences, figures, quotes, comparison, gaps, notes, "answered", suggestions
            ),
            removed,
        )

    def _comparison(
        self,
        answer: AgentAnswer,
        failed: dict[tuple[str, int], str],
        gaps: list[str],
        removed: list[RemovedItem],
        attempt: int,
    ) -> list[ComparisonRow]:
        rows: list[ComparisonRow] = []
        flat = 0
        for row in answer.comparison:
            cells: dict[int, list[AnswerSentence]] = {y: [] for y in self.selection.fiscal_years}
            for cell in row.cells:
                for sentence in cell.sentences:
                    reason = failed.get(("comparison", flat))
                    flat += 1
                    if not self.selection.is_comparison:
                        reason = reason or "not_a_comparison"
                    if reason or cell.fiscal_year not in cells:
                        removed.append(
                            RemovedItem(
                                "comparison", sentence.text, reason or "wrong_year", attempt
                            )
                        )
                        if self.selection.is_comparison:
                            gaps.append(gap_line(sentence.topic))
                    else:
                        cells[cell.fiscal_year].append(_shown_sentence(sentence))
            if not self.selection.is_comparison:
                continue
            if not any(cells.values()):
                gaps.append(gap_line(row.aspect))
                continue
            for year, shown in cells.items():
                if not shown:
                    gaps.append(gap_line(row.aspect, f" for FY{year}"))
            rows.append(ComparisonRow(aspect=row.aspect, status=row.status, cells=cells))
        return rows

    @staticmethod
    def _finish(
        sentences: list[AnswerSentence],
        figures: list[FigureRow],
        quotes: list[QuoteItem],
        comparison: list[ComparisonRow],
        gaps: list[str],
        notes: list[str],
        scope: str,
        suggestions: list[str],
    ) -> CheckedAnswer:
        unique = list(dict.fromkeys(gaps))
        return CheckedAnswer(
            sentences=sentences,
            figures=figures,
            quotes=quotes,
            comparison=comparison,
            gaps=[GapItem(text) for text in unique],
            notes=notes,
            scope=scope,
            suggestions=suggestions,
        )


# --- Helpers ------------------------------------------------------------------------------


def _comparison_sentences(answer: AgentAnswer) -> list[tuple[int, AgentSentence]]:
    return [
        (cell.fiscal_year, sentence)
        for row in answer.comparison
        for cell in row.cells
        for sentence in cell.sentences
    ]


def _all_texts(answer: AgentAnswer) -> list[tuple[str, list[str]]]:
    return [
        ("answer", [s.text for s in answer.answer]),
        ("figures", [f"{f.label}: {f.source_id}" for f in answer.figures]),
        ("quotes", [q.text for q in answer.quotes]),
        ("comparison", [s.text for _, s in _comparison_sentences(answer)]),
    ]


def _shown_sentence(sentence: AgentSentence) -> AnswerSentence:
    return AnswerSentence(
        text=sentence.text, citations=list(sentence.citations), topic=sentence.topic
    )


def _calculation_unit(calculation: Calculation, evidence: EvidenceRecord) -> str:
    if calculation.operation in PERCENT_OPERATIONS:
        return "%"
    if calculation.operation == "ratio":
        return ""
    for source in calculation.operand_sources:
        figure = evidence.figure(source)
        if figure is not None:
            return figure.unit
        inner = evidence.calculation(source)
        if inner is not None:
            return _calculation_unit(inner, evidence)
    return ""


def _calculation_year(calculation: Calculation, evidence: EvidenceRecord) -> int:
    if calculation.fiscal_year is not None:
        return calculation.fiscal_year
    years = [
        y for s in calculation.operand_sources if (y := evidence.fiscal_year_of(s)) is not None
    ]
    for source in calculation.operand_sources:
        inner = evidence.calculation(source)
        if inner is not None:
            years.append(_calculation_year(inner, evidence))
    return max(years) if years else 0


def _figure_row(
    label: str, source_id: str, quoted_text: str | None, evidence: EvidenceRecord
) -> FigureRow:
    """The shown row is built from the evidence, not from the model's text (BR-U2-38)."""
    figure = evidence.figure(source_id)
    if figure is not None:
        return FigureRow(
            label=label,
            fiscal_year=figure.fiscal_year,
            display_value=display_value(figure.value, figure.unit),
            unit=figure.unit,
            source_id=source_id,
            formula=None,
            quoted=False,
            based_on_quoted=False,
        )
    calculation = evidence.calculation(source_id)
    if calculation is not None:
        unit = _calculation_unit(calculation, evidence)
        return FigureRow(
            label=label,
            fiscal_year=_calculation_year(calculation, evidence),
            display_value=display_value(calculation.result, unit, calculation.operation),
            unit=unit,
            source_id=source_id,
            formula=calculation.formula,
            quoted=False,
            based_on_quoted=calculation.based_on_quoted,
        )
    passage = evidence.passage(source_id)
    assert passage is not None and quoted_text is not None  # guaranteed by the check
    return FigureRow(
        label=label,
        fiscal_year=passage.fiscal_year,
        display_value=quoted_text.strip(),
        unit="",
        source_id=source_id,
        formula=None,
        quoted=True,
        based_on_quoted=False,
    )
