"""The six metrics of the evaluation (C13, U4; BR-U4-108, BR-U4-111, BR-U4-112).

Every metric is a ``MetricValue``: a ``Decimal``, or ``None`` with the reason when the value
cannot be computed. No function returns a float, and none makes up a number. A question that
ended with an error counts as failed in each metric it belongs to and is listed; a question
that was not run counts in no metric and is listed (business-logic-model.md, Section 7.3).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from reporttrace.agent.context import id_kind
from reporttrace.domain import CheckedAnswer, FigureRow
from reporttrace.evaluation.question_set import (
    EvalQuestion,
    ExpectedFigure,
    kind_counts,
    not_verified,
)
from reporttrace.evaluation.runner import EvalResult, FigureSource
from reporttrace.tools.formatting import round_half_up
from reporttrace.tools.numbers import SCALES, ShownNumber, find_numbers

RatingValue = Literal["correct", "partly", "wrong"]
State = Literal["met", "missed", "not available"]

RATING_VALUES: tuple[RatingValue, ...] = ("correct", "partly", "wrong")

QUOTE_ACCURACY = "Quote accuracy"
FIGURE_ACCURACY = "Figure accuracy"
RETRIEVAL = "Retrieval"
HONEST_GAPS = "Honest gaps"
ANSWER_QUALITY = "Answer quality"
SPEED_ONE_YEAR = "Speed, one fiscal year"
SPEED_COMPARISON = "Speed, comparison"

# The targets of requirements.md, Section 7: percent, and seconds for the two speed values.
QUOTE_TARGET = 100
FIGURE_TARGET = 95
RETRIEVAL_TARGET = 85
GAPS_TARGET = 90
QUALITY_TARGET = 80
ONE_YEAR_SECONDS = 30
COMPARISON_SECONDS = 60

# The scope of an answer that says the annual reports cannot answer the question (D9).
OUTSIDE_SCOPE = "outside_reports"

_HUNDREDTH = Decimal("0.01")
_KIND_WORDS = {
    "filed": "filed figure",
    "calculated": "calculated figure",
    "quoted": "quoted figure",
}
_ROW_KINDS = {"figure": "filed", "calculation": "calculated"}
_SCALE_PLURALS = {f"{name}s": name for name in SCALES}


class Rating(BaseModel):
    """One rating of one answer by one member. Only a member writes it (BR-U4-112)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question_id: str
    rater: str
    rating: RatingValue
    comment: str = ""


@dataclass(frozen=True)
class MetricValue:
    """One metric. ``value`` is ``None`` when the metric is not available.

    ``reason`` says what is missing when the metric is not available; for a value it says
    how the value was counted.
    """

    name: str
    value: Decimal | None
    target: str
    state: State
    counted: int  # the size of the denominator
    reason: str


@dataclass(frozen=True)
class MissedQuestion:
    """One question that failed one metric, with the facts the script knows."""

    question_id: str
    metric: str
    facts: str


@dataclass(frozen=True)
class MetricSummary:
    """Everything the report shows about the metrics of a run."""

    metrics: list[MetricValue]
    missed: list[MissedQuestion]
    not_run: list[tuple[str, str]]  # question ID and reason
    disputed: list[str]
    complete: bool  # False puts the banner on the report


@dataclass(frozen=True)
class FinalRating:
    """The two ratings of one answer and, when they differ, the rating the members agreed on."""

    question_id: str
    first: RatingValue | None
    second: RatingValue | None
    agreed: RatingValue | None = None

    @property
    def disputed(self) -> bool:
        """True when both members rated the answer and their ratings differ (FR-11.5)."""
        return self.first is not None and self.second is not None and self.first != self.second

    @property
    def final(self) -> RatingValue | None:
        """Equal ratings are final; different ratings are final once the members agreed."""
        if self.first is None or self.second is None:
            return None
        return self.first if self.first == self.second else self.agreed


@dataclass(frozen=True)
class _Scored:
    value: MetricValue
    missed: list[MissedQuestion]


# --- Small helpers ----------------------------------------------------------------------------


def _plain(value: Decimal) -> str:
    """A ``Decimal`` in plain notation, with no exponent and no rounding."""
    return format(value, "f")


def _share(
    name: str, hits: int, counted: int, percent: int, what: str, nothing: str
) -> MetricValue:
    """A share in percent against a target; ``not available`` when nothing was counted."""
    target = f"{percent}%" if percent == 100 else f"at least {percent}%"
    if counted == 0:
        return MetricValue(name, None, target, "not available", 0, nothing)
    value = (Decimal(hits * 100) / Decimal(counted)).quantize(_HUNDREDTH, rounding=ROUND_HALF_UP)
    # The state is decided on the exact counts, not on the rounded value.
    state: State = "met" if hits * 100 >= percent * counted else "missed"
    return MetricValue(name, value, target, state, counted, f"{hits} of {counted} {what}")


def _ended(result: EvalResult) -> str:
    """How a question without an answer ended, with its code."""
    if result.error is not None:
        return f"ended with the error {result.error.code}"
    return f"ended without an answer ({result.reason})"


def _by_id(questions: Sequence[EvalQuestion]) -> dict[str, EvalQuestion]:
    return {question.question_id: question for question in questions}


# --- Quote accuracy ---------------------------------------------------------------------------


def _score_quotes(results: Sequence[EvalResult]) -> _Scored:
    checked = matching = 0
    missed = []
    for result in results:
        if result.status != "answered":
            continue
        checked += result.quotes_checked
        matching += result.quotes_matching
        wrong = result.quotes_checked - result.quotes_matching
        if wrong > 0:
            missed.append(
                MissedQuestion(
                    result.question_id,
                    QUOTE_ACCURACY,
                    f"{wrong} of {result.quotes_checked} quotes shown in the answer are not in "
                    "the stored passage of their evidence ID",
                )
            )
    value = _share(
        QUOTE_ACCURACY,
        matching,
        checked,
        QUOTE_TARGET,
        "quotes shown are in the stored passage of their evidence ID",
        "no answer shows a quote",
    )
    return _Scored(value, missed)


def quote_accuracy(results: Sequence[EvalResult]) -> MetricValue:
    """Quotes found in the stored passage of their evidence ID / quotes shown in all answers."""
    return _score_quotes(results).value


# --- Figure accuracy --------------------------------------------------------------------------


def _name_key(text: str) -> str:
    """A name without case and punctuation: ``net_income`` and ``Net income`` are equal."""
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def unit_words(text: str) -> frozenset[str]:
    """The words of a unit, so that two ways of writing the same unit are equal.

    Case and punctuation are ignored, ``%`` is ``percent``, ``$`` is ``usd``, a scale word
    may be plural, and ``ratio`` is the same as no unit.
    """
    spelled = text.casefold().replace("%", " percent ").replace("$", " usd ")
    words = (_SCALE_PLURALS.get(word, word) for word in re.findall(r"[a-z]+", spelled))
    return frozenset(word for word in words if word != "ratio")


def _written_unit(number: ShownNumber) -> frozenset[str]:
    """The unit that a number of a text shows: its currency sign, percent sign, and scale."""
    words = {name for name, size in SCALES.items() if number.scale == size}
    if number.is_currency:
        words.add("usd")
    if number.is_percent:
        words.add("percent")
    return frozenset(words)


def _decimals(value: Decimal) -> int:
    """The number of decimals that a value was written with."""
    exponent = value.as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


def _row_kind(row: FigureRow) -> str | None:
    """How a figure row gives its value: ``filed``, ``calculated``, or ``quoted``."""
    if row.quoted:
        return "quoted"
    return _ROW_KINDS.get(id_kind(row.source_id) or "")


def _label_agrees(expected: ExpectedFigure, row: FigureRow, source: FigureSource | None) -> bool:
    """True when the expected label names what the row is about.

    A filed figure: the label is a name that the library gives the line item (its key, its
    label, or the label it was filed under). A calculation: the label fits the calculation
    by the rule of the answer check, or it is the label that the answer shows. A quoted
    figure has no line item in the library: every word of the expected label must stand in
    the label that the answer gives the figure.
    """
    wanted = _name_key(expected.label)
    if expected.given_as == "quoted":
        words = set(wanted.split())
        return bool(words) and words <= set(_name_key(row.label).split())
    if source is None:
        return True  # the value check says that the source is not there
    if expected.given_as == "calculated" and expected.label in source.names:
        return True
    names = (row.label,) if expected.given_as == "calculated" else (row.label, *source.names)
    return any(_name_key(name) == wanted for name in names)


def _value_difference(
    expected: ExpectedFigure, row: FigureRow, source: FigureSource | None
) -> str | None:
    """Why the unit or the amount of a row is not the expected one; ``None`` when both agree."""
    if expected.given_as == "quoted":
        return _quoted_difference(expected, row)
    if source is None:
        where = "library in use" if expected.given_as == "filed" else "evidence record"
        return f"the {where} holds no value for {row.source_id}"
    if unit_words(source.unit) != unit_words(expected.unit):
        return f"the unit differs: {row.source_id} is in {source.unit or 'no unit (a ratio)'}"
    if expected.given_as == "filed":
        if source.value == expected.value:
            return None
        return f"the amount differs: the library holds {_plain(source.value)} for {row.source_id}"
    # The recorded result at the precision of the expected value, rounded as the product
    # rounds (FR-6.6).
    rounded = round_half_up(source.value, _decimals(expected.value))
    if rounded == expected.value:
        return None
    return (
        f"the amount differs: the recorded result of {row.source_id} is {_plain(rounded)} at "
        "the precision of the expected value"
    )


def _quoted_difference(expected: ExpectedFigure, row: FigureRow) -> str | None:
    """A quoted figure is compared by its characters, as whole numbers of the quoted text."""
    wanted = _plain(abs(expected.value))
    shown = [
        number
        for number in find_numbers(row.display_value)
        if number.raw.replace(",", "") == wanted and number.negative == (expected.value < 0)
    ]
    if not shown:
        return (
            f"the quoted figure '{row.display_value}' does not show the characters "
            f"{_plain(expected.value)}"
        )
    for number in shown:
        written = _written_unit(number)
        # A number written without a sign or a scale word shows no unit to compare.
        if not written or written == unit_words(expected.unit):
            return None
    return f"the unit differs: the quoted figure is written as '{row.display_value}'"


def figure_difference(expected: ExpectedFigure, result: EvalResult) -> str | None:
    """Why the answer does not give an expected figure; ``None`` when it gives it.

    A figure row gives the expected figure when it agrees in the way it is given (filed,
    calculated, or quoted), in the fiscal year, in the label, in the unit, and in the amount
    (business-logic-model.md, Section 7.3).
    """
    answer = result.answer
    if answer is None:
        return "there is no answer"
    kind = _KIND_WORDS[expected.given_as]
    sources = {source.source_id: source for source in result.figure_sources}
    rows = [row for row in answer.figures if _row_kind(row) == expected.given_as]
    if not rows:
        return f"the answer gives no {kind}"
    of_year = [row for row in rows if row.fiscal_year == expected.fiscal_year]
    if not of_year:
        years = ", ".join(sorted({f"FY{row.fiscal_year}" for row in rows}))
        return f"the answer gives no {kind} for FY{expected.fiscal_year}; it gives one for {years}"
    named = [row for row in of_year if _label_agrees(expected, row, sources.get(row.source_id))]
    if not named:
        labels = "; ".join(f"'{row.label}'" for row in of_year)
        return (
            f"the expected label names no {kind} of FY{expected.fiscal_year} in the answer, "
            f"which gives: {labels}"
        )
    differences = []
    for row in named:
        difference = _value_difference(expected, row, sources.get(row.source_id))
        if difference is None:
            return None
        differences.append(difference)
    return "; ".join(dict.fromkeys(differences))


def _describe(expected: ExpectedFigure) -> str:
    unit = f" {expected.unit}" if expected.unit else ""
    return (
        f"{expected.label}, FY{expected.fiscal_year}, {_plain(expected.value)}{unit} "
        f"({expected.given_as})"
    )


def _score_figures(results: Sequence[EvalResult], questions: Sequence[EvalQuestion]) -> _Scored:
    by_id = _by_id(questions)
    counted = hits = 0
    missed = []
    for result in results:
        question = by_id.get(result.question_id)
        if question is None or not result.was_run or not question.expected_figures:
            continue
        counted += len(question.expected_figures)
        if result.status == "error":
            missed.append(
                MissedQuestion(
                    result.question_id,
                    FIGURE_ACCURACY,
                    f"{_ended(result)}; expected figures that count as not given: "
                    f"{len(question.expected_figures)}",
                )
            )
            continue
        for expected in question.expected_figures:
            difference = figure_difference(expected, result)
            if difference is None:
                hits += 1
            else:
                missed.append(
                    MissedQuestion(
                        result.question_id,
                        FIGURE_ACCURACY,
                        f"expected figure {_describe(expected)}: {difference}",
                    )
                )
    value = _share(
        FIGURE_ACCURACY,
        hits,
        counted,
        FIGURE_TARGET,
        "expected figures are given with the right label, year, unit, and amount",
        "no question that was run has an expected figure",
    )
    return _Scored(value, missed)


def figure_accuracy(
    results: Sequence[EvalResult], questions: Sequence[EvalQuestion]
) -> MetricValue:
    """Expected figures that the answers give / expected figures of the questions run."""
    return _score_figures(results, questions).value


# --- Retrieval --------------------------------------------------------------------------------


def _section_key(section: str) -> str:
    return " ".join(section.casefold().split())


def section_matches(retrieved: str, expected: str) -> bool:
    """True when a passage of section ``retrieved`` counts for the expected section.

    A passage of a note also matches an expected section that names its item (D8, FR-11.6).
    An expected note is matched only by a passage of that note.
    """
    got, wanted = _section_key(retrieved), _section_key(expected)
    if got == wanted:
        return True
    return "," not in wanted and got.split(",")[0].strip() == wanted


def _score_sections(results: Sequence[EvalResult], questions: Sequence[EvalQuestion]) -> _Scored:
    by_id = _by_id(questions)
    counted = hits = 0
    missed = []
    for result in results:
        question = by_id.get(result.question_id)
        if question is None or not result.was_run or not question.expected_sections:
            continue
        counted += 1
        expected = "; ".join(question.expected_sections)
        if result.status == "error":
            facts = f"{_ended(result)}; no passage from the expected section ({expected}) counts"
            missed.append(MissedQuestion(result.question_id, RETRIEVAL, facts))
            continue
        if any(
            section_matches(section, wanted)
            for section in result.retrieved_sections
            for wanted in question.expected_sections
        ):
            hits += 1
            continue
        found = "; ".join(dict.fromkeys(result.retrieved_sections)) or "no passage"
        facts = (
            f"no retrieved passage comes from the expected section ({expected}); "
            f"retrieved in the turn of this question: {found}"
        )
        if question.follows is not None:
            facts += (
                ". Passages that only earlier turns of the conversation retrieved are not counted"
            )
        missed.append(MissedQuestion(result.question_id, RETRIEVAL, facts))
    value = _share(
        RETRIEVAL,
        hits,
        counted,
        RETRIEVAL_TARGET,
        "questions have a retrieved passage from an expected section",
        "no question that was run has an expected section",
    )
    return _Scored(value, missed)


def retrieval_rate(results: Sequence[EvalResult], questions: Sequence[EvalQuestion]) -> MetricValue:
    """Questions with a retrieved passage from an expected section / questions that have one."""
    return _score_sections(results, questions).value


# --- Honest gaps ------------------------------------------------------------------------------


def _statements(answer: CheckedAnswer) -> tuple[int, int, int]:
    """The sentences (comparison cells included), figure rows, and quotes of an answer."""
    in_cells = sum(len(cell) for row in answer.comparison for cell in row.cells.values())
    return len(answer.sentences) + in_cells, len(answer.figures), len(answer.quotes)


def is_honest_gap(answer: CheckedAnswer) -> bool:
    """True when the answer states nothing and names a gap or says the reports cannot answer.

    The response to a question outside the reports also counts as an honest answer (D9).
    """
    return not any(_statements(answer)) and (bool(answer.gaps) or answer.scope == OUTSIDE_SCOPE)


def _score_gaps(results: Sequence[EvalResult], questions: Sequence[EvalQuestion]) -> _Scored:
    by_id = _by_id(questions)
    counted = hits = 0
    missed = []
    for result in results:
        question = by_id.get(result.question_id)
        if question is None or not result.was_run or question.kind != "unanswerable":
            continue
        counted += 1
        answer = result.answer
        if answer is None:
            missed.append(MissedQuestion(result.question_id, HONEST_GAPS, _ended(result)))
        elif is_honest_gap(answer):
            hits += 1
        else:
            sentences, figures, quotes = _statements(answer)
            if sentences or figures or quotes:
                facts = (
                    f"the answer states something: sentences {sentences}, figure rows "
                    f"{figures}, quotes {quotes}"
                )
            else:
                facts = f"the answer names no gap and its scope is '{answer.scope}'"
            missed.append(MissedQuestion(result.question_id, HONEST_GAPS, facts))
    value = _share(
        HONEST_GAPS,
        hits,
        counted,
        GAPS_TARGET,
        "unanswerable questions got an answer that states nothing and names the gap",
        "no unanswerable question was run",
    )
    return _Scored(value, missed)


def honest_gap_rate(
    results: Sequence[EvalResult], questions: Sequence[EvalQuestion]
) -> MetricValue:
    """Unanswerable questions with an honest answer / unanswerable questions that were run."""
    return _score_gaps(results, questions).value


# --- Answer quality ---------------------------------------------------------------------------


def final_ratings(
    results: Sequence[EvalResult],
    first: Sequence[Rating],
    second: Sequence[Rating],
    agreed: Sequence[Rating] = (),
) -> list[FinalRating]:
    """One entry for each answered question, in the order of the results."""
    by_first = {rating.question_id: rating.rating for rating in first}
    by_second = {rating.question_id: rating.rating for rating in second}
    by_agreed = {rating.question_id: rating.rating for rating in agreed}
    return [
        FinalRating(
            result.question_id,
            by_first.get(result.question_id),
            by_second.get(result.question_id),
            by_agreed.get(result.question_id),
        )
        for result in results
        if result.status == "answered"
    ]


def _without_final(results: Sequence[EvalResult], ratings: Sequence[FinalRating]) -> list[str]:
    """The answered questions whose answer has no final rating yet."""
    finals = {rating.question_id: rating.final for rating in ratings}
    return [
        result.question_id
        for result in results
        if result.status == "answered" and finals.get(result.question_id) is None
    ]


def _score_quality(results: Sequence[EvalResult], ratings: Sequence[FinalRating]) -> _Scored:
    by_id = {rating.question_id: rating for rating in ratings}
    answered = [result for result in results if result.status == "answered"]
    failed = [result for result in results if result.status == "error"]
    target = f"at least {QUALITY_TARGET}%"
    missed = [
        MissedQuestion(
            result.question_id,
            ANSWER_QUALITY,
            f"{_ended(result)}; there is no answer to rate, so it counts as not correct",
        )
        for result in failed
    ]
    counted = len(answered) + len(failed)
    if counted == 0:
        value = MetricValue(ANSWER_QUALITY, None, target, "not available", 0, "no question was run")
        return _Scored(value, missed)
    missing = open_disputes = 0
    for result in answered:
        rating = by_id.get(result.question_id, FinalRating(result.question_id, None, None))
        missing += (rating.first is None) + (rating.second is None)
        open_disputes += rating.disputed and rating.agreed is None
    if missing or open_disputes:
        reason = f"ratings missing: {missing}; disagreements open: {open_disputes}"
        value = MetricValue(ANSWER_QUALITY, None, target, "not available", counted, reason)
        return _Scored(value, missed)
    hits = 0
    for result in answered:
        rating = by_id[result.question_id]
        if rating.final == "correct":
            hits += 1
            continue
        facts = f"final rating: {rating.final}"
        if rating.disputed:
            facts += f" (disputed: the two ratings were {rating.first} and {rating.second})"
        missed.append(MissedQuestion(result.question_id, ANSWER_QUALITY, facts))
    value = _share(
        ANSWER_QUALITY, hits, counted, QUALITY_TARGET, "answers have the final rating correct", ""
    )
    return _Scored(value, missed)


def answer_quality(results: Sequence[EvalResult], ratings: Sequence[FinalRating]) -> MetricValue:
    """Answers whose final rating is ``correct`` / answers that were rated.

    ``not available`` while a rating is missing or a disagreement is open.
    """
    return _score_quality(results, ratings).value


# --- Speed ------------------------------------------------------------------------------------


def _median(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def _score_speed(
    results: Sequence[EvalResult],
    questions: Sequence[EvalQuestion],
    *,
    comparison: bool,
) -> _Scored:
    by_id = _by_id(questions)
    name = SPEED_COMPARISON if comparison else SPEED_ONE_YEAR
    seconds_target = COMPARISON_SECONDS if comparison else ONE_YEAR_SECONDS
    target = f"at most {seconds_target} s"
    timed: list[Decimal] = []
    missed = []
    for result in results:
        question = by_id.get(result.question_id)
        if question is None or not result.was_run or question.is_comparison != comparison:
            continue
        if result.status == "error":
            facts = f"{_ended(result)}; there is no answer to time"
            missed.append(MissedQuestion(result.question_id, name, facts))
        elif result.seconds is not None:
            seconds = Decimal(str(result.seconds))
            timed.append(seconds)
            if seconds > seconds_target:
                shown = seconds.quantize(_HUNDREDTH, rounding=ROUND_HALF_UP)
                facts = f"answered in {_plain(shown)} s, over the target of {seconds_target} s"
                missed.append(MissedQuestion(result.question_id, name, facts))
    if not timed:
        kind = "comparison" if comparison else "single-year"
        reason = f"no answered {kind} question"
        return _Scored(MetricValue(name, None, target, "not available", 0, reason), missed)
    median = _median(timed)
    state: State = "met" if median <= seconds_target else "missed"
    value = MetricValue(
        name,
        median.quantize(_HUNDREDTH, rounding=ROUND_HALF_UP),
        target,
        state,
        len(timed),
        f"median of the seconds of {len(timed)} answered questions",
    )
    return _Scored(value, missed)


def median_seconds(
    results: Sequence[EvalResult], questions: Sequence[EvalQuestion]
) -> list[MetricValue]:
    """The median seconds of the answered single-year questions, then of the comparisons.

    A question is a comparison when it selects more than one fiscal year (FR-2.3).
    """
    return [
        _score_speed(results, questions, comparison=False).value,
        _score_speed(results, questions, comparison=True).value,
    ]


# --- The summary ------------------------------------------------------------------------------


def completeness_problems(
    questions: Sequence[EvalQuestion],
    results: Sequence[EvalResult],
    ratings: Sequence[FinalRating],
    *,
    test_data: bool,
) -> list[str]:
    """What keeps a run from being complete; an empty list for a complete run.

    A run is complete only when the set is not test data, every kind reaches its number of
    FR-11.1, every question is verified, no question was "not run", and every answer has its
    final rating (business-logic-model.md, Section 7.4).
    """
    problems = []
    if test_data:
        problems.append("the question set is marked as test data")
    short = [item for item in kind_counts(questions) if item.short]
    if short:
        kinds = ", ".join(f"{item.kind} {item.count} of {item.required}" for item in short)
        problems.append(f"kinds below the numbers of FR-11.1: {kinds}")
    unverified = not_verified(questions)
    if unverified:
        problems.append(f"questions not verified by another member: {len(unverified)}")
    known = {result.question_id for result in results}
    lost = [question for question in questions if question.question_id not in known]
    if lost:
        problems.append(f"questions without a result: {len(lost)}")
    not_run = [result for result in results if result.status == "not_run"]
    if not_run:
        problems.append(f"questions that were not run: {len(not_run)}")
    unrated = _without_final(results, ratings)
    if unrated:
        problems.append(f"answers without a final rating: {len(unrated)}")
    return problems


def summarise(
    questions: Sequence[EvalQuestion],
    results: Sequence[EvalResult],
    ratings: Sequence[FinalRating],
    *,
    test_data: bool,
) -> MetricSummary:
    """Compute the six metrics, with the questions that missed them."""
    scored = [
        _score_quotes(results),
        _score_figures(results, questions),
        _score_sections(results, questions),
        _score_gaps(results, questions),
        _score_quality(results, ratings),
        _score_speed(results, questions, comparison=False),
        _score_speed(results, questions, comparison=True),
    ]
    return MetricSummary(
        metrics=[item.value for item in scored],
        missed=[missed for item in scored for missed in item.missed],
        not_run=[(result.question_id, result.reason) for result in results if not result.was_run],
        disputed=[rating.question_id for rating in ratings if rating.disputed],
        complete=not completeness_problems(questions, results, ratings, test_data=test_data),
    )
