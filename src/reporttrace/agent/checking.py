"""The answer check (C8, U2): what of the agent's answer the evidence supports.

Plain code with no model call and no network (FR-8.1). ``AnswerChecker.check`` finds the
failures; ``AnswerChecker.build_checked_answer`` drops them, adds neutral gap lines, and builds
the answer that is shown (BR-U2-23 to BR-U2-48, BR-U2-49 to BR-U2-66).

The rules for numbers live in ``tools/numbers.py``, so that ``calculate`` and this check read a
number in the same way. They are exported here again for the callers of the check.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from reporttrace.agent.answer_schema import AgentAnswer, AgentFigure, AgentSentence
from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import (
    AnswerSentence,
    Calculation,
    CheckedAnswer,
    CheckFailure,
    CheckResult,
    ComparisonRow,
    Figure,
    FigureRow,
    GapItem,
    QuoteItem,
    RemovedItem,
    Selection,
)
from reporttrace.tools.formatting import (
    PERCENT_OPERATIONS,
    PERCENT_UNIT,
    RATIO_UNIT,
    display_value,
)
from reporttrace.tools.numbers import (
    Direction,
    ShownNumber,
    YearMention,
    clause_of,
    direction_of,
    find_numbers,
    fits,
    number_matches,
    read_sentence,
    same_as_written,
    word_set,
    written_in,
)

__all__ = [
    "FALLBACK_GAP",
    "NOTE_LIMIT",
    "NOTE_NO_ANSWER",
    "NOTE_OUTSIDE",
    "STATUS_INCOMPLETE",
    "AnswerChecker",
    "ShownNumber",
    "find_numbers",
    "gap_line",
    "normalise_quote",
    "number_matches",
    "number_supported",
    "quote_in_passage",
]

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


def figure_quoted_in_passage(quoted_text: str, passage_text: str) -> bool:
    """True when a quoted figure stands in the passage exactly as written (BR-U2-37, BR-U2-52).

    The text must hold a number, and each of its numbers must be a whole number of the passage
    at that place: ``14.5 billion`` is not in ``$414.5 billion``, and ``$104.2`` is not in
    ``$104.2 billion``. A year is not a figure.
    """
    quoted = normalise_quote(quoted_text)
    passage = normalise_quote(passage_text)
    wanted = [number for number in find_numbers(quoted) if not number.looks_like_a_year]
    if not quoted or not wanted:
        return False
    present = {(number.start, number.end): number for number in find_numbers(passage)}
    start = passage.find(quoted)
    while start != -1:
        end = start + len(quoted)
        cut_word = (quoted[0].isalnum() and start > 0 and passage[start - 1].isalnum()) or (
            quoted[-1].isalnum() and end < len(passage) and passage[end].isalnum()
        )
        if not cut_word and all(
            (other := present.get((start + number.start, start + number.end))) is not None
            and same_as_written(number, other)
            for number in wanted
        ):
            return True
        start = passage.find(quoted, start + 1)
    return False


# --- Numbers (BR-U2-34 to BR-U2-36, BR-U2-49 to BR-U2-53) ---------------------------------

CHANGE_OPERATIONS = frozenset({"difference", "percent_change"})


@dataclass(frozen=True)
class Support:
    """One cited value that a number of a sentence states.

    ``years`` and ``line_items`` say what the value is about; both are empty for a passage,
    because a passage carries no year or line item that code can read.
    """

    item_id: str
    years: frozenset[int] = frozenset()
    line_items: frozenset[str] = frozenset()
    figures: tuple[Figure, ...] = ()


def calculation_unit(calculation: Calculation, evidence: EvidenceRecord) -> str:
    """The unit of a result: as recorded by ``calculate``, else worked out from its inputs."""
    if calculation.unit is not None:
        return calculation.unit
    if calculation.operation in PERCENT_OPERATIONS:
        return PERCENT_UNIT
    if calculation.operation == "ratio":
        return RATIO_UNIT
    for source in calculation.operand_sources:
        figure = evidence.figure(source)
        if figure is not None:
            return figure.unit
        inner = evidence.calculation(source)
        if inner is not None and inner.calculation_id != calculation.calculation_id:
            return calculation_unit(inner, evidence)
    return ""


def _unit_fits(number: ShownNumber, unit: str) -> bool:
    """A percent sign needs a percent value and a currency sign a currency value (BR-U2-53)."""
    if number.is_percent != (unit in (PERCENT_UNIT, "%")):
        return False
    return not number.is_currency or unit.startswith("USD")


def _of_figures(item_id: str, figures: tuple[Figure, ...]) -> Support:
    return Support(
        item_id,
        frozenset(figure.fiscal_year for figure in figures),
        frozenset(figure.line_item for figure in figures),
        figures,
    )


def _calculation_supports(
    number: ShownNumber, direction: Direction, calculation: Calculation, evidence: EvidenceRecord
) -> list[Support]:
    item_id = calculation.calculation_id
    found: list[Support] = []
    is_change = calculation.operation in CHANGE_OPERATIONS
    if _unit_fits(number, calculation_unit(calculation, evidence)) and fits(
        number, calculation.result, direction, change=is_change
    ):
        found.append(_of_figures(item_id, tuple(evidence.source_figures(item_id))))
    for operand, source in zip(calculation.operands, calculation.operand_sources, strict=False):
        figure = evidence.figure(source)
        inner = evidence.calculation(source)
        passage = evidence.passage(source)
        behind: tuple[Figure, ...] = ()
        if figure is not None:
            stated = _unit_fits(number, figure.unit) and fits(
                number, operand, direction, change=False
            )
            behind = (figure,)
        elif inner is not None:
            stated = _unit_fits(number, calculation_unit(inner, evidence)) and fits(
                number, operand, direction, change=inner.operation in CHANGE_OPERATIONS
            )
            behind = tuple(evidence.source_figures(source))
        else:
            # A quoted input: the passage it was quoted from must write the number.
            stated = passage is not None and written_in(number, passage.text)
        if stated:
            found.append(_of_figures(item_id, behind))
    return found


def supports_of(
    number: ShownNumber, direction: Direction, cited: list[str], evidence: EvidenceRecord
) -> list[Support]:
    """Return every cited value that the number states (BR-U2-36).

    A filed figure and a result must equal the number at the precision shown, with its sign
    and its unit. A filed figure also supports the different value that another selected
    report filed for it, because the tool returned that value too. A passage supports a number
    that it writes as a whole number in the same scale.
    """
    found: list[Support] = []
    for item_id in cited:
        figure = evidence.figure(item_id)
        calculation = evidence.calculation(item_id)
        passage = evidence.passage(item_id)
        if figure is not None:
            for filed in (figure, *evidence.differences(item_id)):
                if _unit_fits(number, filed.unit) and fits(
                    number, filed.value, direction, change=False
                ):
                    found.append(_of_figures(item_id, (filed,)))
        elif calculation is not None:
            found.extend(_calculation_supports(number, direction, calculation, evidence))
        elif passage is not None and written_in(number, passage.text):
            found.append(Support(item_id))
    return found


def number_supported(
    number: ShownNumber, cited: list[str], evidence: EvidenceRecord, text: str = ""
) -> bool:
    """True when a cited figure, calculation, or passage supports the number (BR-U2-36).

    ``text`` is the sentence the number stands in; its words give the direction of a change.
    """
    return bool(supports_of(number, direction_of(text or number.text, number), cited, evidence))


# --- Years (BR-U2-61) ---------------------------------------------------------------------

# A year or a number after one of these words is what something is compared with.
_BASE_WORDS = word_set("from with to versus vs than over against since after before following")
_FILLER_WORDS = word_set("a an the about approximately roughly nearly around")
_YEAR_PREFIX = re.compile(r"(?:\bfiscal(?:\s+years?)?|\bFY)\s*$", re.IGNORECASE)
_REPORT_AFTER = re.compile(r"\s+(?:annual\s+)?(?:report|form|filing|10-K)\b", re.IGNORECASE)
_TIED_YEAR = re.compile(
    r"\s+(?:in|for|during|of)\s+(?:the\s+)?(?:fiscal\s+(?:years?\s+)?|FY\s?)?", re.IGNORECASE
)


def _words_before(text: str) -> list[str]:
    words = [word.lower() for word in re.findall(r"[A-Za-z]+", text)]
    while words and words[-1] in _FILLER_WORDS:
        words.pop()
    return words


def _is_base_year(text: str, mention: YearMention) -> bool:
    """True for a year that is only compared with: "up from FY2024", "than in FY2023"."""
    words = _words_before(_YEAR_PREFIX.sub("", text[: mention.start]))
    if words and words[-1] == "in":
        return len(words) > 1 and words[-2] == "than"
    return bool(words) and words[-1] in _BASE_WORDS


def _is_report_year(text: str, mention: YearMention) -> bool:
    """True for a year that names a report ("the FY2025 report"), not the year of a value."""
    return _REPORT_AFTER.match(text, mention.end) is not None


def _tied_year(text: str, number: ShownNumber, years: list[YearMention]) -> int | None:
    """Return the year that the sentence ties a number to, or ``None``.

    "$391.0 billion in FY2024" ties the number to that year. Otherwise a number belongs to
    the one year that its clause names; when its clause names none, to the one year named
    earlier in the sentence ("In FY2025, revenue was ..."). A number or a year that is only
    compared with ("up from $391.0 billion", "compared with FY2024") and a year that names a
    report are left out, and two or more years tie nothing.
    """
    for mention in years:
        if mention.start >= number.end and _TIED_YEAR.fullmatch(text[number.end : mention.start]):
            return mention.year
    left, right = clause_of(text, number.start, number.end)
    before = _words_before(text[left : number.start])
    if before and before[-1] in _BASE_WORDS:
        return None
    named = [
        mention
        for mention in years
        if not _is_base_year(text, mention) and not _is_report_year(text, mention)
    ]
    own = {mention.year for mention in named if left <= mention.start < right}
    earlier = {mention.year for mention in named if mention.start < left}
    tied = own or earlier
    return next(iter(tied)) if len(tied) == 1 else None


def _backs_year(item_id: str, year: int, evidence: EvidenceRecord, *, report: bool) -> bool:
    """True when a cited item can stand behind a year that the sentence names.

    A figure backs its fiscal year; a calculation backs the years of its inputs. When the
    sentence names a report ("the FY2025 report"), the report that filed the figure, or a
    different value of it, counts as well.
    """
    if evidence.passage(item_id) is not None:
        return True  # a report writes about many years; code cannot tell which
    figures = evidence.source_figures(item_id)
    covered = {figure.fiscal_year for figure in figures}
    if report:
        for figure in figures:
            covered.add(figure.source_fiscal_year)
            covered.update(o.source_fiscal_year for o in evidence.differences(figure.figure_id))
    return not covered or year in covered


# --- Line items (BR-U2-62) ----------------------------------------------------------------

_EPS = ("eps_basic", "eps_diluted")
_MEASURE_WORDS: dict[str, tuple[str, ...]] = {
    "cost of revenue": ("cost_of_revenue",),
    "cost of revenues": ("cost_of_revenue",),
    "cost of sales": ("cost_of_revenue",),
    "cost of goods sold": ("cost_of_revenue",),
    "gross profit": ("gross_profit",),
    "gross margin": ("gross_profit",),
    "research and development": ("research_and_development",),
    "r&d": ("research_and_development",),
    "operating income": ("operating_income",),
    "operating profit": ("operating_income",),
    "operating loss": ("operating_income",),
    "operating margin": ("operating_income",),
    "income from operations": ("operating_income",),
    "net income": ("net_income",),
    "net earnings": ("net_income",),
    "net profit": ("net_income",),
    "net loss": ("net_income",),
    "net margin": ("net_income",),
    "net profit margin": ("net_income",),
    "basic earnings per share": ("eps_basic",),
    "basic eps": ("eps_basic",),
    "diluted earnings per share": ("eps_diluted",),
    "earnings per diluted share": ("eps_diluted",),
    "diluted eps": ("eps_diluted",),
    "earnings per share": _EPS,
    "eps": _EPS,
    "total assets": ("total_assets",),
    "total liabilities": ("total_liabilities",),
    "total equity": ("total_equity",),
    "shareholders' equity": ("total_equity",),
    "stockholders' equity": ("total_equity",),
    "shareholders equity": ("total_equity",),
    "stockholders equity": ("total_equity",),
    "operating cash flow": ("operating_cash_flow",),
    "cash flow from operations": ("operating_cash_flow",),
    "cash flow from operating activities": ("operating_cash_flow",),
    "cash from operations": ("operating_cash_flow",),
    "cash from operating activities": ("operating_cash_flow",),
    "cash generated by operating activities": ("operating_cash_flow",),
    "cash provided by operating activities": ("operating_cash_flow",),
    "capital expenditures": ("capital_expenditure",),
    "capital expenditure": ("capital_expenditure",),
    "capex": ("capital_expenditure",),
    "total net sales": ("revenue",),
    "net sales": ("revenue",),
    "net revenues": ("revenue",),
    "net revenue": ("revenue",),
    "total revenues": ("revenue",),
    "total revenue": ("revenue",),
    "revenues": ("revenue",),
    "revenue": ("revenue",),
    "sales": ("revenue",),
}
_TOTAL_REVENUE_RE = re.compile(r"\btotal\s+revenues?\b", re.IGNORECASE)
_TOTAL_REVENUE_LABELS = frozenset({"revenues", "revenue", "total revenues", "total revenue"})
_TOTAL_REVENUE_CONCEPT = "Revenues"


def _line_item_names(labels: dict[str, str]) -> dict[str, tuple[str, ...]]:
    names = dict(_MEASURE_WORDS)
    for key, label in labels.items():
        names.setdefault(normalise_quote(label).casefold(), (key,))
    return names


def named_line_items(text: str, labels: dict[str, str] | None = None) -> set[str]:
    """Return the fixed line items that a text names, reading the longest name first.

    "cost of sales" names the cost of revenue, not revenue; "gross margin" names gross profit.
    """
    lowered = normalise_quote(text).casefold()
    names = _line_item_names(labels or {})
    taken = [False] * len(lowered)
    named: set[str] = set()
    for phrase in sorted(names, key=len, reverse=True):
        pattern = rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])"
        for match in re.finditer(pattern, lowered):
            if not any(taken[match.start() : match.end()]):
                taken[match.start() : match.end()] = [True] * (match.end() - match.start())
                named.update(names[phrase])
    return named


def is_total_revenue(figure: Figure) -> bool:
    """True when a revenue figure was filed as total revenues, not as net sales or the like."""
    if figure.concept:
        return figure.concept == _TOTAL_REVENUE_CONCEPT
    return figure.filed_label.strip().casefold() in _TOTAL_REVENUE_LABELS


def _names_the_line_item(text: str, support: Support, named: set[str]) -> bool:
    """False when the sentence names another line item than the one behind the value."""
    if not support.line_items:
        return True
    if named and not named & support.line_items:
        return False
    if _TOTAL_REVENUE_RE.search(text):
        revenue = [figure for figure in support.figures if figure.line_item == "revenue"]
        if revenue and not all(is_total_revenue(figure) for figure in revenue):
            return False
    return True


# --- Gap lines (BR-U2-40) -----------------------------------------------------------------

_ID_RE = re.compile(
    r"[A-Z]{1,5}-FY\d{4}-[A-Z0-9]{4,8}-\d{4}|[A-Z]{1,5}-FIG-[A-Z0-9]{2,12}-FY\d{4}-R\d{4}|CALC-\d{3}"
)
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
STATUS_INCOMPLETE = "incomplete"

# The limits of the answer form. The provider does not enforce them, so the check does
# (BR-U2-65).
MAX_ANSWER_SENTENCES = 5
MAX_SUGGESTIONS = 3
MAX_TEXT_LENGTH = 600
MAX_LABEL_LENGTH = 120
MAX_CITATIONS = 6
MAX_QUOTED_FIGURE_LENGTH = 200
# Removed for the form of the answer, not for a missing support: no gap line is shown.
_FORM_REASONS = frozenset({"too_many_sentences"})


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
        kept = 0
        for index, sentence in enumerate(answer.answer):
            reason = self._sentence_reason(sentence, evidence, cell_year=None)
            if reason is None:
                kept += 1
                if kept > MAX_ANSWER_SENTENCES:
                    reason = "too_many_sentences"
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
        text = sentence.text
        if not text.strip():
            return "empty_text"
        if len(text) > MAX_TEXT_LENGTH:
            return "too_long"
        if not sentence.citations or not all(evidence.contains(c) for c in sentence.citations):
            return "no_valid_citation"
        if len(sentence.citations) > MAX_CITATIONS:
            return "too_many_citations"
        if cell_year is not None and not self._cell_year_ok(sentence, evidence, cell_year):
            return "wrong_year"
        reason = _numbers_reason(text, sentence.citations, evidence)
        if reason:
            return reason
        passages = [p for c in sentence.citations if (p := evidence.passage(c)) is not None]
        for quoted in _INLINE_QUOTE_RE.findall(normalise_quote(text)):
            if not any(quote_in_passage(quoted, p.text, min_words=1) for p in passages):
                return "quote_not_found"
        return None

    def _cell_year_ok(
        self, sentence: AgentSentence, evidence: EvidenceRecord, cell_year: int
    ) -> bool:
        """A comparison cell cites items of its own selected year only (BR-U2-27)."""
        if cell_year not in self.selection.fiscal_years:
            return False
        for cited in sentence.citations:
            year = evidence.fiscal_year_of(cited)
            if evidence.calculation(cited) is not None:
                covered = evidence.fiscal_years_of(cited)
                if covered and cell_year not in covered:
                    return False
                if not covered and year is not None and year != cell_year:
                    return False
            elif year != cell_year:
                return False
        return True

    @staticmethod
    def _figure_ok(source_id: str, quoted_text: str | None, evidence: EvidenceRecord) -> bool:
        if evidence.figure(source_id) is not None or evidence.calculation(source_id) is not None:
            return True
        passage = evidence.passage(source_id)
        if passage is None or not quoted_text:
            return False
        if len(quoted_text) > MAX_QUOTED_FIGURE_LENGTH:
            return False
        return figure_quoted_in_passage(quoted_text, passage.text)

    @staticmethod
    def _quote_reason(text: str, evidence_id: str, evidence: EvidenceRecord) -> str | None:
        passage = evidence.passage(evidence_id)
        if passage is None:
            return "no_valid_citation"
        if len(text) > MAX_TEXT_LENGTH:
            return "too_long"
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

        suggestions: list[str] = []
        for text in answer.suggestions:
            if re.search(r"\d|[\"\u201c\u201d]", text):
                removed.append(RemovedItem("suggestions", text, "suggestion_with_claim", attempt))
            elif len(suggestions) >= MAX_SUGGESTIONS:
                removed.append(RemovedItem("suggestions", text, "too_many_suggestions", attempt))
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

        used: list[str] = []
        sentences: list[AnswerSentence] = []
        for index, sentence in enumerate(answer.answer):
            reason = failed.get(("answer", index))
            if reason:
                removed.append(RemovedItem("answer", sentence.text, reason, attempt))
                if reason not in _FORM_REASONS:
                    gaps.append(gap_line(sentence.topic))
            else:
                sentences.append(_shown_sentence(sentence))
                used.extend(sentence.citations)

        comparison = self._comparison(answer, failed, gaps, removed, attempt, used)

        figures: list[FigureRow] = []
        for index, figure in enumerate(answer.figures):
            reason = failed.get(("figures", index))
            shown_as = f"{figure.label}: {figure.source_id}"
            if reason:
                removed.append(RemovedItem("figures", shown_as, reason, attempt))
                gaps.append(gap_line(figure.label))
                continue
            row, label_replaced = _figure_row(figure, evidence)
            figures.append(row)
            used.append(figure.source_id)
            if label_replaced:
                removed.append(RemovedItem("figures", shown_as, "label_replaced", attempt))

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
                quotes.append(
                    QuoteItem(text, quote.evidence_id, passage.fiscal_year, _short(quote.topic))
                )

        if not sentences:
            notes.append(NOTE_NO_ANSWER)
        if limit_reached:
            notes.append(NOTE_LIMIT)
        notes.extend(_difference_notes(used, evidence))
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
        used: list[str],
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
                        used.extend(sentence.citations)
            if not self.selection.is_comparison:
                continue
            if not any(cells.values()):
                gaps.append(gap_line(row.aspect))
                continue
            for year, shown in cells.items():
                if not shown:
                    gaps.append(gap_line(row.aspect, f" for FY{year}"))
            status = _row_status(row.status, cells)
            aspect = _short(row.aspect) or "Comparison"
            rows.append(ComparisonRow(aspect=aspect, status=status, cells=cells))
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
            notes=list(dict.fromkeys(notes)),
            scope=scope,
            suggestions=suggestions,
        )


# --- Helpers ------------------------------------------------------------------------------


def _numbers_reason(text: str, citations: list[str], evidence: EvidenceRecord) -> str | None:
    """Check every number of a sentence, then the years it names (BR-U2-36, 61, 62)."""
    numbers, years = read_sentence(text)
    named = named_line_items(text, evidence.line_item_labels()) if numbers else set()
    for number in numbers:
        supports = supports_of(number, direction_of(text, number), citations, evidence)
        if not supports:
            return "unsupported_number"
        tied = _tied_year(text, number, years)
        if tied is not None:
            supports = [s for s in supports if not s.years or tied in s.years]
            if not supports:
                return "wrong_year"
        if not any(_names_the_line_item(text, support, named) for support in supports):
            return "wrong_metric"
    for mention in years:
        if _is_base_year(text, mention):
            continue
        report = _is_report_year(text, mention)
        if not any(_backs_year(i, mention.year, evidence, report=report) for i in citations):
            return "wrong_year"
    return None


def _row_status(status: str, cells: dict[int, list[AnswerSentence]]) -> str:
    """Keep "changed" or "same" only when every selected year still has a sentence (BR-U2-64).

    A row that lost a year cannot say how the years compare: its status becomes "incomplete"
    and the gap lines name the missing years. "only_some_years" already says that.
    """
    if status in ("changed", "same") and not all(cells.values()):
        return STATUS_INCOMPLETE
    return status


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


def _short(text: str) -> str:
    """Collapse white space and cut a label, topic, or aspect to the length allowed."""
    return " ".join(text.split())[:MAX_LABEL_LENGTH]


def _shown_sentence(sentence: AgentSentence) -> AnswerSentence:
    return AnswerSentence(
        text=sentence.text, citations=list(sentence.citations), topic=_short(sentence.topic)
    )


def _line_item_label(line_item: str, evidence: EvidenceRecord) -> str:
    label = evidence.line_item_label(line_item)
    return line_item.replace("_", " ").capitalize() if label == line_item else label


def figure_label(figure: Figure, evidence: EvidenceRecord) -> str:
    """The label of a filed figure, taken from the filed data (BR-U2-63).

    The name of the line item, then the label and the us-gaap concept it was filed under when
    they say more: ``Revenue (filed as "Net sales")``.
    """
    label = _line_item_label(figure.line_item, evidence)
    filed = figure.filed_label.strip()
    details = []
    if filed and filed.casefold() != label.casefold():
        details.append(f'filed as "{filed}"')
    if figure.concept:
        details.append(f"us-gaap {figure.concept}")
    return f"{label} ({'; '.join(details)})" if details else label


def _calculation_year(calculation: Calculation, evidence: EvidenceRecord) -> int:
    if calculation.fiscal_year is not None:
        return calculation.fiscal_year
    years = list(evidence.fiscal_years_of(calculation.calculation_id))
    for source in calculation.operand_sources:
        year = evidence.fiscal_year_of(source)
        if year is not None:
            years.append(year)
    return max(years) if years else 0


# Words that say what a calculation is. A label needs a word of its own operation and must
# not use a word of another one: "Total revenue" does not name a change in revenue.
_CHANGE_WORDS = (
    "growth",
    "change",
    "increase",
    "decrease",
    "decline",
    "grew",
    "rose",
    "rise",
    "fell",
    "drop",
    "difference",
    "gain",
    "higher",
    "lower",
    "yoy",
    "year over year",
)
_SHARE_WORDS = ("margin", "share", "ratio", "percent of", "percentage of", "% of", "per")
_RELATION_WORDS = (*_SHARE_WORDS, "percent", "percentage", "%", "rate", "proportion", "multiple")
_TOTAL_WORDS = ("total", "sum", "combined", "together", "cumulative")
_WORDS_FOR: dict[str, tuple[str, ...]] = {
    "difference": _CHANGE_WORDS,
    "percent_change": _CHANGE_WORDS,
    "ratio": _RELATION_WORDS,
    "percent_of": _RELATION_WORDS,
    "sum": _TOTAL_WORDS,
}
_WORDS_AGAINST: dict[str, tuple[str, ...]] = {
    "difference": _SHARE_WORDS + _TOTAL_WORDS,
    "percent_change": _SHARE_WORDS + _TOTAL_WORDS,
    "ratio": _CHANGE_WORDS + _TOTAL_WORDS,
    "percent_of": _CHANGE_WORDS + _TOTAL_WORDS,
    "sum": _CHANGE_WORDS + _SHARE_WORDS,
}


def _has_word(text: str, words: tuple[str, ...]) -> bool:
    return any(re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text) for word in words)


def _operand_name(source: str, evidence: EvidenceRecord) -> str:
    figure = evidence.figure(source)
    if figure is not None:
        return f"FY{figure.fiscal_year} {_line_item_label(figure.line_item, evidence)}"
    return source if evidence.calculation(source) is not None else "a quoted figure"


def calculation_label(calculation: Calculation, evidence: EvidenceRecord) -> str:
    """A label for a result, built from its operation and its inputs."""
    sources = calculation.operand_sources
    names = [_operand_name(source, evidence) for source in sources]
    operation = calculation.operation
    if len(names) != 2 or operation == "sum":
        return f"{operation.replace('_', ' ').capitalize()} of {', '.join(names)}"
    first, second = evidence.figure(sources[0]), evidence.figure(sources[1])
    if operation in CHANGE_OPERATIONS:
        if first is not None and second is not None and first.line_item == second.line_item:
            label = _line_item_label(first.line_item, evidence)
            span = f"{label}, FY{first.fiscal_year} to FY{second.fiscal_year}"
            return (
                f"Percent change in {span}"
                if operation == "percent_change"
                else (f"Change in {span}")
            )
        if operation == "percent_change":
            return f"Percent change from {names[0]} to {names[1]}"
        return f"{names[1]} minus {names[0]}"
    if operation == "ratio":
        return f"{names[0]} divided by {names[1]}"
    return f"{names[0]} as a percentage of {names[1]}"


def label_fits_calculation(label: str, calculation: Calculation, evidence: EvidenceRecord) -> bool:
    """True when the model's label agrees with the operation and the line items (BR-U2-63).

    The label must not name a line item that is not an input of the calculation. It must say
    what the calculation is, with a word such as "growth" for a change, "margin" for a share,
    or "total" for a sum, and it must not use the words of another operation. A calculation
    on a quoted figure is not checked for these words, because its inputs carry no name.
    """
    if not label.strip() or len(label) > MAX_LABEL_LENGTH:
        return False
    labels = evidence.line_item_labels()
    behind = {figure.line_item for figure in evidence.source_figures(calculation.calculation_id)}
    named = named_line_items(label, labels)
    if behind and named and not named <= behind:
        return False
    sources = calculation.operand_sources
    if any(evidence.passage(source) is not None for source in sources):
        return True
    whole = normalise_quote(label).casefold().replace("-", " ")
    if not _has_word(whole, _WORDS_FOR.get(calculation.operation, ())):
        return False
    if not all(evidence.figure(source) for source in sources):
        return True
    rest = whole
    for phrase in sorted(_line_item_names(labels), key=len, reverse=True):
        rest = rest.replace(phrase, " ")
    return not _has_word(rest, _WORDS_AGAINST.get(calculation.operation, ()))


def _figure_row(figure: AgentFigure, evidence: EvidenceRecord) -> tuple[FigureRow, bool]:
    """Build the shown row from the evidence, not from the model's text (BR-U2-38, BR-U2-63).

    Returns the row and whether the model's label was replaced.
    """
    source_id = figure.source_id
    filed = evidence.figure(source_id)
    if filed is not None:
        row = FigureRow(
            label=figure_label(filed, evidence),
            fiscal_year=filed.fiscal_year,
            display_value=display_value(filed.value, filed.unit),
            unit=filed.unit,
            source_id=source_id,
            formula=None,
            quoted=False,
            based_on_quoted=False,
            source_report=filed.source_fiscal_year,
        )
        return row, False
    calculation = evidence.calculation(source_id)
    if calculation is not None:
        unit = calculation_unit(calculation, evidence)
        fits_label = label_fits_calculation(figure.label, calculation, evidence)
        row = FigureRow(
            label=figure.label if fits_label else calculation_label(calculation, evidence),
            fiscal_year=_calculation_year(calculation, evidence),
            display_value=display_value(calculation.result, unit, calculation.operation),
            unit={PERCENT_UNIT: "%", RATIO_UNIT: ""}.get(unit, unit),
            source_id=source_id,
            formula=calculation.formula,
            quoted=False,
            based_on_quoted=calculation.based_on_quoted,
        )
        return row, not fits_label
    passage = evidence.passage(source_id)
    assert passage is not None and figure.quoted_text is not None  # guaranteed by the check
    row = FigureRow(
        label=_short(figure.label) or "Quoted figure",
        fiscal_year=passage.fiscal_year,
        display_value=figure.quoted_text.strip(),
        unit="",
        source_id=source_id,
        formula=None,
        quoted=True,
        based_on_quoted=False,
        source_report=passage.fiscal_year,
    )
    return row, False


def _exact(figure: Figure) -> str:
    return f"{figure.value:,f} {figure.unit}".strip()


def _difference_notes(used: list[str], evidence: EvidenceRecord) -> list[str]:
    """One note for each shown figure that selected reports filed with different values.

    The note is written by code from the filed values (BR-U2-58), so the difference is shown
    whether or not the agent mentions it.
    """
    notes: list[str] = []
    seen: set[str] = set()
    for item_id in used:
        for figure in evidence.source_figures(item_id):
            others = evidence.differences(figure.figure_id)
            if not others or figure.figure_id in seen:
                continue
            seen.add(figure.figure_id)
            filed = (figure, *others)
            shown = [display_value(f.value, f.unit) for f in filed]
            if len(set(shown)) != len(shown):
                shown = [_exact(f) for f in filed]
            rest = " and ".join(
                f"{text} in the FY{other.source_fiscal_year} report"
                for text, other in zip(shown[1:], others, strict=True)
            )
            notes.append(
                "The selected reports file different values of "
                f"{_line_item_label(figure.line_item, evidence)} for FY{figure.fiscal_year}: "
                f"{shown[0]} in the FY{figure.source_fiscal_year} report, which this answer "
                f"uses, and {rest}. The values may not be on the same basis, for example after "
                "a restatement or a stock split."
            )
    return notes
