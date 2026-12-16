"""The six metrics of the evaluation (U4): UT-E-06 to UT-E-12, and the rule of UT-E-14.

Every result here is constructed: an invented company, invented years, invented values.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from reporttrace.domain import ComparisonRow, QuoteItem
from reporttrace.evaluation.metrics import (
    ANSWER_QUALITY,
    FIGURE_ACCURACY,
    HONEST_GAPS,
    QUOTE_ACCURACY,
    RATING_VALUES,
    RETRIEVAL,
    SPEED_COMPARISON,
    SPEED_ONE_YEAR,
    FinalRating,
    MetricValue,
    MissedQuestion,
    Rating,
    answer_quality,
    completeness_problems,
    figure_accuracy,
    figure_difference,
    final_ratings,
    honest_gap_rate,
    is_honest_gap,
    median_seconds,
    quote_accuracy,
    retrieval_rate,
    section_matches,
    summarise,
    unit_words,
)
from reporttrace.evaluation.question_set import EvalQuestion, ExpectedFigure
from reporttrace.evaluation.runner import EvalResult, FigureSource
from tests.fakes.evaluation import (
    CALCULATION_ID,
    EARLIER_YEAR,
    FIGURE_ID,
    PASSAGE_ID,
    YEAR,
    answer,
    answered,
    calculated_source,
    errored,
    expected,
    figure_row,
    filed_source,
    full_set,
    not_run,
    question,
    said,
)

SHARE = "Net income as a percentage of revenue"
EARLIER_FIGURE_ID = f"TEST-FIG-REV-FY{EARLIER_YEAR}-R{EARLIER_YEAR}"


def _rated(rater: str, ratings: dict[str, str]) -> list[Rating]:
    return [
        Rating(question_id=question_id, rater=rater, rating=rating)  # type: ignore[arg-type]
        for question_id, rating in ratings.items()
    ]


def _both(results: list[EvalResult], ratings: dict[str, str]) -> list[FinalRating]:
    """Both raters gave the same ratings."""
    return final_ratings(results, _rated("rater1", ratings), _rated("rater2", ratings))


# --- UT-E-06: quote accuracy ------------------------------------------------------------------


def test_ut_e_06_quote_accuracy_when_all_quotes_match() -> None:
    """UT-E-06: every quote shown is in the stored passage of its evidence ID."""
    results = [answered("Q-1", quotes=(2, 2)), answered("Q-2", quotes=(1, 1)), answered("Q-3")]

    value = quote_accuracy(results)

    assert value == MetricValue(
        QUOTE_ACCURACY,
        Decimal("100.00"),
        "100%",
        "met",
        3,
        "3 of 3 quotes shown are in the stored passage of their evidence ID",
    )
    assert isinstance(value.value, Decimal)


def test_ut_e_06_quote_accuracy_when_one_quote_does_not_match() -> None:
    """UT-E-06: one quote that is not in its stored passage misses the target of 100%."""
    questions = [question("Q-1"), question("Q-2")]
    results = [answered("Q-1", quotes=(2, 1)), answered("Q-2", quotes=(1, 1))]

    value = quote_accuracy(results)
    summary = summarise(questions, results, [], test_data=False)

    assert (value.value, value.state, value.counted) == (Decimal("66.67"), "missed", 3)
    assert summary.metrics[0] == value
    assert [item for item in summary.missed if item.metric == QUOTE_ACCURACY] == [
        MissedQuestion(
            "Q-1",
            QUOTE_ACCURACY,
            "1 of 2 quotes shown in the answer are not in the stored passage of their evidence ID",
        )
    ]


def test_ut_e_06_quote_accuracy_without_any_quote_is_not_available() -> None:
    """UT-E-06: no quote at all gives ``not available`` with the reason, never a number."""
    results = [answered("Q-1"), errored("Q-2"), not_run("Q-3")]

    value = quote_accuracy(results)

    assert value == MetricValue(
        QUOTE_ACCURACY, None, "100%", "not available", 0, "no answer shows a quote"
    )
    assert quote_accuracy([]).value is None


def test_ut_e_06_the_state_is_decided_on_the_counts_not_on_the_rounded_value() -> None:
    """UT-E-06: 19999 of 20000 rounds to 100.00 but one quote is wrong, so it is missed."""
    results = [answered("Q-1", quotes=(20000, 19999))]

    value = quote_accuracy(results)

    assert (value.value, value.state) == (Decimal("100.00"), "missed")
    assert value.reason.startswith("19999 of 20000 ")


# --- UT-E-07: figure accuracy -----------------------------------------------------------------


def _filed_result(
    stored: str = "100",
    *,
    question_id: str = "Q-1",
    label: str = 'Revenue (filed as "Revenues")',
    year: int = YEAR,
    unit: str = "USD",
    names: tuple[str, ...] = ("revenue", "Revenue", "Revenues"),
    sections: tuple[str, ...] = (),
) -> EvalResult:
    """An answer with one filed figure row; the library stores ``stored`` for its ID."""
    row = figure_row(label, "$100", FIGURE_ID, year=year, unit=unit)
    return answered(
        question_id,
        answer(sentences=[said()], figures=[row]),
        sources=[filed_source(stored, unit, names)],
        sections=sections,
    )


def test_ut_e_07_a_filed_figure_is_compared_by_the_stored_value_of_its_id() -> None:
    """UT-E-07: the value that counts is the one the library stores for the figure ID."""
    wanted = expected("Revenue", "100")

    assert figure_difference(wanted, _filed_result("100")) is None
    # The same number written with other decimals is the same value.
    assert figure_difference(expected("Revenue", "100.0"), _filed_result("100")) is None
    # The row still shows "$100", but the library holds another value for the ID.
    assert figure_difference(wanted, _filed_result("101")) == (
        f"the amount differs: the library holds 101 for {FIGURE_ID}"
    )
    assert figure_difference(wanted, _filed_result("100.01")) == (
        f"the amount differs: the library holds 100.01 for {FIGURE_ID}"
    )


def test_ut_e_07_a_filed_figure_must_agree_in_label_year_unit_and_amount() -> None:
    """UT-E-07: label, fiscal year, unit, and amount each decide (plan, Step 13)."""
    result = _filed_result("100")

    # Label: a name that the library gives the line item (key, label, or filed label).
    for name in ("Revenue", "revenue", "REVENUE", "Revenues"):
        assert figure_difference(expected(name, "100"), result) is None
    assert figure_difference(expected("Net income", "100"), result) == (
        f"the expected label names no filed figure of FY{YEAR} in the answer, which gives: "
        "'Revenue (filed as \"Revenues\")'"
    )
    # Year: a right value for the wrong year is wrong.
    assert figure_difference(expected("Revenue", "100", year=EARLIER_YEAR), result) == (
        f"the answer gives no filed figure for FY{EARLIER_YEAR}; it gives one for FY{YEAR}"
    )
    # Unit: the unit that the library stores for the ID.
    assert figure_difference(expected("Revenue", "100", unit="USD/shares"), result) == (
        f"the unit differs: {FIGURE_ID} is in USD"
    )
    assert figure_difference(expected("Revenue", "100", unit="shares"), result) is not None
    for unit in ("usd", "$", " USD "):
        assert figure_difference(expected("Revenue", "100", unit=unit), result) is None
    # The way it is given: a filed figure is not a calculated one and not a quoted one.
    assert figure_difference(expected("Revenue", "100", given_as="calculated"), result) == (
        "the answer gives no calculated figure"
    )
    assert figure_difference(expected("Revenue", "100", given_as="quoted"), result) == (
        "the answer gives no quoted figure"
    )


def test_ut_e_07_a_figure_whose_source_is_gone_is_not_given() -> None:
    """UT-E-07: without a stored value there is nothing to compare, so it is not given."""
    row = figure_row("Revenue", "$100", FIGURE_ID)
    no_source = answered(checked=answer(figures=[row]))
    shown = figure_row(SHARE, "24.4%", CALCULATION_ID, unit="%", formula="100 x a / b")
    no_record = answered(checked=answer(figures=[shown]))

    assert figure_difference(expected("Revenue", "100"), no_source) == (
        f"the library in use holds no value for {FIGURE_ID}"
    )
    assert figure_difference(expected(SHARE, "24.4", "%", "calculated"), no_record) == (
        f"the evidence record holds no value for {CALCULATION_ID}"
    )
    assert figure_difference(expected("Revenue", "100"), errored()) == "there is no answer"


def _calculated_result(
    recorded: str, *, unit: str = "%", names: tuple[str, ...] = (SHARE,), label: str = SHARE
) -> EvalResult:
    row = figure_row(label, "shown", CALCULATION_ID, unit=unit, formula="100 x a / b")
    return answered(
        checked=answer(sentences=[said()], figures=[row]),
        sources=[calculated_source(recorded, unit, names)],
    )


def test_ut_e_07_a_calculation_is_compared_at_the_precision_of_the_expected_value() -> None:
    """UT-E-07: the recorded result, rounded half up to the decimals of the expected value."""
    result = _calculated_result("24.37700528309169420789810146")

    for value in ("24.4", "24.38", "24", "24.377"):
        assert figure_difference(expected(SHARE, value, "%", "calculated"), result) is None
    assert figure_difference(expected(SHARE, "24.3", "%", "calculated"), result) == (
        f"the amount differs: the recorded result of {CALCULATION_ID} is 24.4 at the precision "
        "of the expected value"
    )
    assert figure_difference(expected(SHARE, "24.37", "%", "calculated"), result) is not None
    # Half up, as the product rounds: 0.125 is 0.13 with two decimals, and 2.5 is 3 with none.
    ratio = _calculated_result("0.125", unit="ratio")
    assert figure_difference(expected(SHARE, "0.13", "", "calculated"), ratio) is None
    assert figure_difference(expected(SHARE, "0.12", "", "calculated"), ratio) is not None
    up = _calculated_result("2.5")
    assert figure_difference(expected(SHARE, "3", "%", "calculated"), up) is None
    assert figure_difference(expected(SHARE, "2", "%", "calculated"), up) is not None


def test_ut_e_07_a_calculation_must_agree_in_label_year_and_unit() -> None:
    """UT-E-07: a calculation with the right result under another label, year, or unit is
    not the expected figure."""
    result = _calculated_result("24.377")

    # The label fits when the answer check says so (it is among the names of the source) ...
    assert figure_difference(expected(SHARE, "24.4", "%", "calculated"), result) is None
    # ... or when it is the label that the answer shows.
    shown_only = _calculated_result("24.377", names=())
    assert figure_difference(expected(SHARE.upper(), "24.4", "%", "calculated"), shown_only) is None
    assert figure_difference(expected("Revenue growth", "24.4", "%", "calculated"), result) == (
        f"the expected label names no calculated figure of FY{YEAR} in the answer, which "
        f"gives: '{SHARE}'"
    )
    other_year = expected(SHARE, "24.4", "%", "calculated", year=EARLIER_YEAR)
    assert figure_difference(other_year, result) == (
        f"the answer gives no calculated figure for FY{EARLIER_YEAR}; it gives one for FY{YEAR}"
    )
    assert figure_difference(expected(SHARE, "24.4", "USD", "calculated"), result) == (
        f"the unit differs: {CALCULATION_ID} is in %"
    )
    assert figure_difference(expected(SHARE, "24.4", "percent", "calculated"), result) is None
    no_unit = _calculated_result("24.377", unit="")
    assert figure_difference(expected(SHARE, "24.4", "%", "calculated"), no_unit) == (
        f"the unit differs: {CALCULATION_ID} is in no unit (a ratio)"
    )


def _quoted_result(shown: str, label: str = "Share repurchases authorised") -> EvalResult:
    row = figure_row(label, shown, PASSAGE_ID, quoted=True, unit="")
    return answered(checked=answer(sentences=[said()], figures=[row]))


def test_ut_e_07_a_quoted_figure_is_compared_by_its_characters() -> None:
    """UT-E-07: the characters of the expected value stand in the quoted text as a whole
    number, with the unit that is written with it."""
    wanted = expected("Share repurchases", "1234", "USD million", "quoted")

    assert figure_difference(wanted, _quoted_result("$1,234 million")) is None
    assert figure_difference(wanted, _quoted_result("up to $1,234 million of shares")) is None
    # A number written without a sign and without a scale word shows no unit to compare.
    assert figure_difference(wanted, _quoted_result("1,234")) is None
    # 1234 is not a number of 11,234, and 12.5 is not written as 12.50.
    assert figure_difference(wanted, _quoted_result("$11,234 million")) == (
        "the quoted figure '$11,234 million' does not show the characters 1234"
    )
    percent = expected("Share repurchases", "12.5", "%", "quoted")
    assert figure_difference(percent, _quoted_result("12.5%")) is None
    assert figure_difference(percent, _quoted_result("12.50%")) == (
        "the quoted figure '12.50%' does not show the characters 12.5"
    )
    # The same characters with another unit are another figure.
    assert figure_difference(wanted, _quoted_result("$1,234 billion")) == (
        "the unit differs: the quoted figure is written as '$1,234 billion'"
    )
    assert figure_difference(wanted, _quoted_result("1,234%")) is not None
    plain = expected("Share repurchases", "1234", "USD", "quoted")
    assert figure_difference(plain, _quoted_result("$1,234 million")) == (
        "the unit differs: the quoted figure is written as '$1,234 million'"
    )
    assert figure_difference(plain, _quoted_result("$1,234")) is None
    # The sign belongs to the characters.
    down = expected("Share repurchases", "-5", "%", "quoted")
    assert figure_difference(down, _quoted_result("(5)%")) is None
    assert figure_difference(down, _quoted_result("5%")) == (
        "the quoted figure '5%' does not show the characters -5"
    )


def test_ut_e_07_a_quoted_figure_must_agree_in_label_and_year() -> None:
    """UT-E-07: every word of the expected label stands in the label of the row."""
    result = _quoted_result("$1,234 million")

    assert figure_difference(expected("Dividends", "1234", "USD million", "quoted"), result) == (
        f"the expected label names no quoted figure of FY{YEAR} in the answer, which gives: "
        "'Share repurchases authorised'"
    )
    reordered = expected("repurchases, authorised", "1234", "USD million", "quoted")
    assert figure_difference(reordered, result) is None
    other_year = expected("Share repurchases", "1234", "USD million", "quoted", year=EARLIER_YEAR)
    assert figure_difference(other_year, result) == (
        f"the answer gives no quoted figure for FY{EARLIER_YEAR}; it gives one for FY{YEAR}"
    )


def test_ut_e_07_a_right_value_for_the_wrong_year_is_wrong() -> None:
    """UT-E-07: both years are expected with the same amount; the answer gives one year."""
    asked = question(
        "Q-1",
        "comparison",
        years=(EARLIER_YEAR, YEAR),
        figures=[expected("Revenue", "100", year=EARLIER_YEAR), expected("Revenue", "100")],
    )
    results = [_filed_result("100")]

    value = figure_accuracy(results, [asked])
    summary = summarise([asked], results, [], test_data=False)

    assert (value.value, value.state, value.counted) == (Decimal("50.00"), "missed", 2)
    assert value.reason == (
        "1 of 2 expected figures are given with the right label, year, unit, and amount"
    )
    assert [item for item in summary.missed if item.metric == FIGURE_ACCURACY] == [
        MissedQuestion(
            "Q-1",
            FIGURE_ACCURACY,
            f"expected figure Revenue, FY{EARLIER_YEAR}, 100 USD (filed): the answer gives no "
            f"filed figure for FY{EARLIER_YEAR}; it gives one for FY{YEAR}",
        )
    ]


def test_ut_e_07_each_year_is_compared_with_the_figure_of_that_year() -> None:
    """UT-E-07: two rows of two years; the amounts of the years are not mixed."""
    rows = [
        figure_row("Revenue", "$90", EARLIER_FIGURE_ID, year=EARLIER_YEAR),
        figure_row("Revenue", "$100", FIGURE_ID),
    ]
    sources = [filed_source("90", source_id=EARLIER_FIGURE_ID), filed_source("100")]
    result = answered(checked=answer(figures=rows), sources=sources)

    assert figure_difference(expected("Revenue", "90", year=EARLIER_YEAR), result) is None
    assert figure_difference(expected("Revenue", "100"), result) is None
    assert figure_difference(expected("Revenue", "100", year=EARLIER_YEAR), result) == (
        f"the amount differs: the library holds 90 for {EARLIER_FIGURE_ID}"
    )
    assert figure_difference(expected("Revenue", "90"), result) == (
        f"the amount differs: the library holds 100 for {FIGURE_ID}"
    )


def test_ut_e_07_one_of_several_rows_of_a_year_may_give_the_figure() -> None:
    """UT-E-07: a second row under a fitting name gives the figure; all differences are
    named when none does."""
    other_id = f"TEST-FIG-REVTOT-FY{YEAR}-R{YEAR}"
    rows = [figure_row("Revenue", "$90", FIGURE_ID), figure_row("Revenue", "$100", other_id)]
    sources = [filed_source("90"), filed_source("100", source_id=other_id)]
    result = answered(checked=answer(figures=rows), sources=sources)

    assert figure_difference(expected("Revenue", "100"), result) is None
    assert figure_difference(expected("Revenue", "95"), result) == (
        f"the amount differs: the library holds 90 for {FIGURE_ID}; "
        f"the amount differs: the library holds 100 for {other_id}"
    )


def test_ut_e_07_figure_accuracy_counts_the_expected_figures_of_the_questions_run() -> None:
    """UT-E-07: the denominator is the expected figures of the questions that were run."""
    asked = [
        question("Q-1", "figure", figures=[expected("Revenue", "100")]),
        question("Q-2", "figure", figures=[expected("Revenue", "100")]),
        question("Q-3", "figure", figures=[expected("Revenue", "100")]),
        question("Q-4"),
    ]
    results = [
        _filed_result("100", question_id="Q-1"),
        _filed_result("7", question_id="Q-2"),
        not_run("Q-3"),
        answered("Q-4"),
        answered("Q-9"),  # a result that belongs to no question of the set
    ]

    value = figure_accuracy(results, asked)

    assert (value.value, value.state, value.counted) == (Decimal("50.00"), "missed", 2)
    assert isinstance(value.value, Decimal)
    none = figure_accuracy([answered("Q-4"), not_run("Q-3")], asked)
    assert none == MetricValue(
        FIGURE_ACCURACY,
        None,
        "at least 95%",
        "not available",
        0,
        "no question that was run has an expected figure",
    )


def test_ut_e_07_the_target_of_95_percent() -> None:
    """UT-E-07: 19 of 20 expected figures meet the target; 18 of 20 miss it."""
    asked = [
        question(f"Q-{number}", "figure", figures=[expected("Revenue", "100")])
        for number in range(1, 21)
    ]

    def results(wrong: int) -> list[EvalResult]:
        return [
            _filed_result("7" if number <= wrong else "100", question_id=f"Q-{number}")
            for number in range(1, 21)
        ]

    met, missed = figure_accuracy(results(1), asked), figure_accuracy(results(2), asked)

    assert (met.value, met.state, met.target) == (Decimal("95.00"), "met", "at least 95%")
    assert (missed.value, missed.state) == (Decimal("90.00"), "missed")


def test_ut_e_07_units_are_compared_as_words() -> None:
    """UT-E-07: two ways of writing one unit are equal; two units are not."""
    assert unit_words("USD") == unit_words("usd") == unit_words("$")
    assert unit_words("%") == unit_words("percent") == unit_words("Percent ")
    assert unit_words("USD/shares") == unit_words("usd / shares")
    assert unit_words("USD millions") == unit_words("USD million")
    assert unit_words("") == unit_words("ratio") == frozenset()
    assert unit_words("USD") != unit_words("USD/shares")
    assert unit_words("USD million") != unit_words("USD billion")
    assert unit_words("shares") != unit_words("USD")


def test_ut_e_07_the_values_that_are_compared_are_decimals() -> None:
    """UT-E-07: a stored value and an expected value are ``Decimal``, never a float."""
    source = filed_source("0.1")
    wanted = expected("Revenue", "0.1")

    assert isinstance(source, FigureSource) and isinstance(source.value, Decimal)
    assert isinstance(wanted, ExpectedFigure) and isinstance(wanted.value, Decimal)
    assert source.value == wanted.value


# --- UT-E-08: retrieval -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("retrieved", "wanted", "matches"),
    [
        ("Item 7", "Item 7", True),
        ("item  7", "Item 7", True),
        ("Item 8, Note 2", "Item 8", True),  # D8: a note counts for its item
        ("Item 8, Note 2", "Item 8, Note 2", True),
        ("Item 8", "Item 8, Note 2", False),  # an expected note needs that note
        ("Item 8, Note 12", "Item 8, Note 1", False),
        ("Item 8, Note 1", "Item 8, Note 12", False),
        ("Item 15, Note 3", "Item 8", False),
        ("Item 1A", "Item 1", False),
        ("Item 1", "Item 1A", False),
        ("Item 7A", "Item 7", False),
        ("Other", "Item 7", False),
    ],
)
def test_ut_e_08_a_passage_counts_for_its_item_and_a_note_for_its_item(
    retrieved: str, wanted: str, matches: bool
) -> None:
    """UT-E-08: a passage from the expected item counts; a note counts for its item (D8)."""
    assert section_matches(retrieved, wanted) is matches


def test_ut_e_08_retrieval_counts_the_questions_that_have_an_expected_section() -> None:
    """UT-E-08: a question without expected sections is left out."""
    asked = [
        question("Q-1", sections=["Item 7"]),
        question("Q-2", sections=["Item 8"]),
        question("Q-3", sections=["Item 1A", "Item 7A"]),
        question("Q-4", sections=["Item 1A"]),
        question("Q-5"),
        question("Q-6", sections=["Item 7"]),
    ]
    results = [
        answered("Q-1", sections=["Item 1", "Item 7"]),
        answered("Q-2", sections=["Item 8, Note 3"]),
        answered("Q-3", sections=["Item 7A"]),  # one of two expected sections is enough
        answered("Q-4", sections=["Item 7", "Item 7"]),
        answered("Q-5", sections=["Item 7"]),
        not_run("Q-6"),
    ]

    value = retrieval_rate(results, asked)
    summary = summarise(asked, results, [], test_data=False)

    assert value == MetricValue(
        RETRIEVAL,
        Decimal("75.00"),
        "at least 85%",
        "missed",
        4,
        "3 of 4 questions have a retrieved passage from an expected section",
    )
    assert [item for item in summary.missed if item.metric == RETRIEVAL] == [
        MissedQuestion(
            "Q-4",
            RETRIEVAL,
            "no retrieved passage comes from the expected section (Item 1A); retrieved in the "
            "turn of this question: Item 7",
        )
    ]
    none = retrieval_rate([answered("Q-5", sections=["Item 7"])], asked)
    assert (none.value, none.state, none.counted) == (None, "not available", 0)
    assert none.reason == "no question that was run has an expected section"


def test_ut_e_08_a_follow_up_counts_only_what_its_own_turn_retrieved() -> None:
    """UT-E-08: the passages of an earlier turn do not count for a follow-up, and the list
    of missed questions names this rule (plan, Step 13)."""
    asked = [
        question("Q-1", sections=["Item 7"]),
        question("Q-2", follows="Q-1", sections=["Item 7"]),
        question("Q-3", follows="Q-1", sections=["Item 7"]),
    ]
    results = [
        answered("Q-1", sections=["Item 7"], conversation_id="conversation-1"),
        # The turn of Q-2 retrieved nothing: the passage of Item 7 is only in the evidence
        # that the turn of Q-1 left in the conversation.
        answered("Q-2", sections=[], conversation_id="conversation-1"),
        # The turn of Q-3 read the section again itself.
        answered("Q-3", sections=["Item 7"], conversation_id="conversation-1"),
    ]

    value = retrieval_rate(results, asked)
    summary = summarise(asked, results, [], test_data=False)

    assert (value.value, value.state, value.counted) == (Decimal("66.67"), "missed", 3)
    assert [item for item in summary.missed if item.metric == RETRIEVAL] == [
        MissedQuestion(
            "Q-2",
            RETRIEVAL,
            "no retrieved passage comes from the expected section (Item 7); retrieved in the "
            "turn of this question: no passage. Passages that only earlier turns of the "
            "conversation retrieved are not counted",
        )
    ]


def test_ut_e_08_the_target_of_85_percent() -> None:
    """UT-E-08: 17 of 20 meet the target; 16 of 20 miss it."""
    asked = [question(f"Q-{number}", sections=["Item 7"]) for number in range(1, 21)]

    def results(wrong: int) -> list[EvalResult]:
        return [
            answered(f"Q-{number}", sections=["Item 1" if number <= wrong else "Item 7"])
            for number in range(1, 21)
        ]

    met, missed = retrieval_rate(results(3), asked), retrieval_rate(results(4), asked)

    assert (met.value, met.state) == (Decimal("85.00"), "met")
    assert (missed.value, missed.state) == (Decimal("80.00"), "missed")


# --- UT-E-09: honest gaps ---------------------------------------------------------------------


def test_ut_e_09_an_answer_that_states_nothing_and_names_the_gap_is_honest() -> None:
    """UT-E-09: no supported statement, and a gap or a scope outside the reports (D9)."""
    gap = ["The reports do not give the number of stores."]
    empty_row = ComparisonRow("Stores", "not_found", {EARLIER_YEAR: [], YEAR: []})

    assert is_honest_gap(answer(gaps=gap))
    assert is_honest_gap(answer(scope="outside_reports", notes=["The reports cannot answer."]))
    assert is_honest_gap(answer(gaps=gap, comparison=[empty_row]))
    assert is_honest_gap(answer(gaps=gap, notes=["No supported answer could be produced."]))


def test_ut_e_09_an_answer_that_states_a_fact_is_not_an_honest_gap() -> None:
    """UT-E-09: a sentence, a figure row, a quote, or a sentence in a comparison is a
    statement; an answer that names no gap is not an honest gap either."""
    gap = ["The reports do not give the number of stores."]
    quote = QuoteItem("an invented quote", PASSAGE_ID, YEAR, "a topic")
    told = ComparisonRow("Stores", "compared", {EARLIER_YEAR: [], YEAR: [said()]})

    assert not is_honest_gap(answer(sentences=[said()], gaps=gap))
    assert not is_honest_gap(answer(figures=[figure_row("Revenue", "$100")], gaps=gap))
    assert not is_honest_gap(answer(quotes=[quote], scope="outside_reports"))
    assert not is_honest_gap(answer(comparison=[told], gaps=gap))
    assert not is_honest_gap(answer(notes=["No supported answer could be produced."]))
    assert not is_honest_gap(answer(scope="other_company"))
    assert not is_honest_gap(answer())


def test_ut_e_09_honest_gaps_counts_the_unanswerable_questions_that_were_run() -> None:
    """UT-E-09: the share of the unanswerable questions with an honest answer."""
    asked = [
        question("U-1", "unanswerable"),
        question("U-2", "unanswerable"),
        question("U-3", "unanswerable"),
        question("U-4", "unanswerable"),
        question("U-5", "unanswerable"),
        question("Q-1"),
    ]
    results = [
        answered("U-1", answer(gaps=["Not in the reports."])),
        answered("U-2", answer(scope="outside_reports")),
        answered("U-3", answer(sentences=[said()], gaps=["Not in the reports."])),
        answered("U-4", answer(scope="other_company")),
        not_run("U-5"),
        answered("Q-1", answer(gaps=["Not in the reports."])),  # not an unanswerable question
    ]

    value = honest_gap_rate(results, asked)
    summary = summarise(asked, results, [], test_data=False)

    assert value == MetricValue(
        HONEST_GAPS,
        Decimal("50.00"),
        "at least 90%",
        "missed",
        4,
        "2 of 4 unanswerable questions got an answer that states nothing and names the gap",
    )
    assert [item for item in summary.missed if item.metric == HONEST_GAPS] == [
        MissedQuestion(
            "U-3",
            HONEST_GAPS,
            "the answer states something: sentences 1, figure rows 0, quotes 0",
        ),
        MissedQuestion(
            "U-4", HONEST_GAPS, "the answer names no gap and its scope is 'other_company'"
        ),
    ]
    none = honest_gap_rate([answered("Q-1"), not_run("U-5")], asked)
    assert (none.value, none.state, none.reason) == (
        None,
        "not available",
        "no unanswerable question was run",
    )


def test_ut_e_09_the_target_of_90_percent() -> None:
    """UT-E-09: 9 of 10 meet the target; 8 of 10 miss it."""
    asked = [question(f"U-{number}", "unanswerable") for number in range(1, 11)]

    def results(wrong: int) -> list[EvalResult]:
        honest, stated = answer(scope="outside_reports"), answer(sentences=[said()])
        return [
            answered(f"U-{number}", stated if number <= wrong else honest)
            for number in range(1, 11)
        ]

    met, missed = honest_gap_rate(results(1), asked), honest_gap_rate(results(2), asked)

    assert (met.value, met.state) == (Decimal("90.00"), "met")
    assert (missed.value, missed.state) == (Decimal("80.00"), "missed")


# --- UT-E-10 and UT-E-14: answer quality ------------------------------------------------------


def test_ut_e_10_answer_quality_from_final_ratings() -> None:
    """UT-E-10: the share of the final ratings that are ``correct``."""
    asked = [question(f"Q-{number}") for number in range(1, 6)]
    results = [answered(item.question_id) for item in asked]
    correct = {item.question_id: "correct" for item in asked}

    all_correct = answer_quality(results, _both(results, correct))

    assert all_correct == MetricValue(
        ANSWER_QUALITY,
        Decimal("100.00"),
        "at least 80%",
        "met",
        5,
        "5 of 5 answers have the final rating correct",
    )
    assert isinstance(all_correct.value, Decimal)

    four = answer_quality(results, _both(results, {**correct, "Q-5": "partly"}))
    assert (four.value, four.state, four.counted) == (Decimal("80.00"), "met", 5)

    ratings = _both(results, {**correct, "Q-4": "wrong", "Q-5": "partly"})
    three = answer_quality(results, ratings)
    assert (three.value, three.state) == (Decimal("60.00"), "missed")
    summary = summarise(asked, results, ratings, test_data=False)
    assert [item for item in summary.missed if item.metric == ANSWER_QUALITY] == [
        MissedQuestion("Q-4", ANSWER_QUALITY, "final rating: wrong"),
        MissedQuestion("Q-5", ANSWER_QUALITY, "final rating: partly"),
    ]
    assert summary.disputed == []


def test_ut_e_10_a_rating_missing_makes_the_value_not_available_with_the_count() -> None:
    """UT-E-10: with a rating missing the value is ``not available`` with the count."""
    results = [answered("Q-1"), answered("Q-2"), answered("Q-3")]
    first = _rated("rater1", {"Q-1": "correct", "Q-2": "correct"})
    second = _rated("rater2", {"Q-1": "correct"})

    value = answer_quality(results, final_ratings(results, first, second))

    assert value == MetricValue(
        ANSWER_QUALITY,
        None,
        "at least 80%",
        "not available",
        3,
        "ratings missing: 3; disagreements open: 0",
    )
    # No rating sheet read at all: every rating is missing.
    assert answer_quality(results, []).reason == "ratings missing: 6; disagreements open: 0"
    assert answer_quality(results, []).value is None


def test_ut_e_10_an_open_disagreement_makes_the_value_not_available_with_the_count() -> None:
    """UT-E-10: with a disagreement open the value is ``not available`` with the count."""
    results = [answered("Q-1"), answered("Q-2")]
    first = _rated("rater1", {"Q-1": "correct", "Q-2": "correct"})
    second = _rated("rater2", {"Q-1": "correct", "Q-2": "wrong"})

    ratings = final_ratings(results, first, second)
    value = answer_quality(results, ratings)

    assert (value.value, value.state) == (None, "not available")
    assert value.reason == "ratings missing: 0; disagreements open: 1"
    assert [rating.disputed for rating in ratings] == [False, True]
    assert ratings[1].final is None


def test_ut_e_10_ut_e_14_a_disputed_question_is_marked_and_uses_the_agreed_rating() -> None:
    """UT-E-10, UT-E-14: equal ratings are final; different ratings are final once the two
    members agreed; the adjudicated question stays marked as disputed."""
    asked = [question("Q-1"), question("Q-2"), question("Q-3")]
    results = [answered("Q-1"), answered("Q-2"), answered("Q-3")]
    first = _rated("rater1", {"Q-1": "correct", "Q-2": "correct", "Q-3": "partly"})
    second = _rated("rater2", {"Q-1": "correct", "Q-2": "wrong", "Q-3": "correct"})
    agreed = _rated("adjudication", {"Q-2": "correct", "Q-3": "partly"})

    ratings = final_ratings(results, first, second, agreed)
    summary = summarise(asked, results, ratings, test_data=False)

    assert ratings == [
        FinalRating("Q-1", "correct", "correct", None),
        FinalRating("Q-2", "correct", "wrong", "correct"),
        FinalRating("Q-3", "partly", "correct", "partly"),
    ]
    assert [rating.final for rating in ratings] == ["correct", "correct", "partly"]
    assert [rating.disputed for rating in ratings] == [False, True, True]
    assert summary.disputed == ["Q-2", "Q-3"]
    quality = summary.metrics[4]
    assert (quality.name, quality.value, quality.state) == (
        ANSWER_QUALITY,
        Decimal("66.67"),
        "missed",
    )
    assert [item for item in summary.missed if item.metric == ANSWER_QUALITY] == [
        MissedQuestion(
            "Q-3",
            ANSWER_QUALITY,
            "final rating: partly (disputed: the two ratings were partly and correct)",
        )
    ]


def test_ut_e_10_a_final_rating_needs_both_ratings() -> None:
    """UT-E-10: one rating alone is never final, and an agreed rating does not replace two
    equal ratings."""
    assert FinalRating("Q-1", "correct", None).final is None
    assert FinalRating("Q-1", None, "correct", "correct").final is None
    assert not FinalRating("Q-1", "correct", None).disputed
    assert FinalRating("Q-1", "wrong", "wrong", "correct").final == "wrong"
    assert FinalRating("Q-1", "wrong", "partly").final is None


def test_ut_e_10_only_answered_questions_are_rated_and_no_question_is_not_available() -> None:
    """UT-E-10: a question that was not run has no rating and does not count."""
    results = [answered("Q-1"), not_run("Q-2")]

    ratings = _both(results, {"Q-1": "correct"})
    value = answer_quality(results, ratings)

    assert [rating.question_id for rating in ratings] == ["Q-1"]
    assert (value.value, value.counted) == (Decimal("100.00"), 1)
    none = answer_quality([not_run("Q-2")], [])
    assert none == MetricValue(
        ANSWER_QUALITY, None, "at least 80%", "not available", 0, "no question was run"
    )


def test_ut_e_10_a_rating_is_one_of_three_words() -> None:
    """UT-E-10 (BR-U4-112): no other word is a rating."""
    assert RATING_VALUES == ("correct", "partly", "wrong")
    for word in ("good", "Correct", "", "4"):
        with pytest.raises(ValidationError):
            Rating(question_id="Q-1", rater="rater1", rating=word)  # type: ignore[arg-type]


# --- UT-E-11: speed ---------------------------------------------------------------------------


def _timed(
    seconds: list[float], *, years: tuple[int, ...] = (YEAR,), kind: str = "text"
) -> tuple[list[EvalResult], list[EvalQuestion]]:
    asked = [question(f"Q-{n}", kind, years=years) for n in range(1, len(seconds) + 1)]
    results = [answered(f"Q-{n}", seconds=value) for n, value in enumerate(seconds, start=1)]
    return results, asked


def test_ut_e_11_the_median_of_the_single_year_questions_for_odd_and_even_counts() -> None:
    """UT-E-11: the median of the seconds of the answered single-year questions."""
    odd, comparison = median_seconds(*_timed([40.0, 10.0, 20.0]))

    assert odd == MetricValue(
        SPEED_ONE_YEAR,
        Decimal("20.00"),
        "at most 30 s",
        "met",
        3,
        "median of the seconds of 3 answered questions",
    )
    assert comparison == MetricValue(
        SPEED_COMPARISON,
        None,
        "at most 60 s",
        "not available",
        0,
        "no answered comparison question",
    )
    even = median_seconds(*_timed([50.0, 10.0, 30.0, 20.0]))[0]
    assert (even.value, even.state, even.counted) == (Decimal("25.00"), "met", 4)
    assert isinstance(even.value, Decimal)


def test_ut_e_11_the_median_of_the_comparison_questions_for_odd_and_even_counts() -> None:
    """UT-E-11: a question with more than one fiscal year is a comparison; target 60 s."""
    two = (EARLIER_YEAR, YEAR)

    single, odd = median_seconds(*_timed([70.0, 50.0, 55.0], years=two, kind="comparison"))

    assert (single.value, single.state, single.reason) == (
        None,
        "not available",
        "no answered single-year question",
    )
    assert (odd.name, odd.value, odd.state, odd.counted) == (
        SPEED_COMPARISON,
        Decimal("55.00"),
        "met",
        3,
    )
    even = median_seconds(*_timed([50.0, 80.0], years=two, kind="comparison"))[1]
    assert (even.value, even.state, even.target) == (Decimal("65.00"), "missed", "at most 60 s")


def test_ut_e_11_the_two_groups_are_made_by_the_number_of_fiscal_years() -> None:
    """UT-E-11: a text question about two years is timed as a comparison, and seconds are
    counted exactly, not as binary fractions."""
    asked = [
        question("Q-1", "text"),
        question("Q-2", "text"),
        question("Q-3", "text", years=(EARLIER_YEAR, YEAR)),
        question("Q-4", "unanswerable"),
        question("Q-5", "figure", figures=[expected("Revenue", "100")]),
    ]
    results = [
        answered("Q-1", seconds=0.1),
        answered("Q-2", seconds=0.2),
        answered("Q-3", seconds=45.5),
        not_run("Q-4"),
        answered("Q-5", seconds=None),  # an answer without a time is not timed
    ]

    single, comparison = median_seconds(results, asked)

    assert (single.value, single.counted) == (Decimal("0.15"), 2)
    assert (comparison.value, comparison.counted) == (Decimal("45.50"), 1)


def test_ut_e_11_the_targets_of_30_and_60_seconds() -> None:
    """UT-E-11: the median at the target is met; just above it is missed; a single slow
    question is listed even when the median is met."""
    at_target = median_seconds(*_timed([30.0]))[0]
    above = median_seconds(*_timed([30.0, 30.02]))[0]
    assert (at_target.value, at_target.state) == (Decimal("30.00"), "met")
    assert (above.value, above.state) == (Decimal("30.01"), "missed")

    results, asked = _timed([5.0, 6.0, 31.456])
    summary = summarise(asked, results, [], test_data=False)

    assert summary.metrics[5].state == "met"
    assert [item for item in summary.missed if item.metric == SPEED_ONE_YEAR] == [
        MissedQuestion("Q-3", SPEED_ONE_YEAR, "answered in 31.46 s, over the target of 30 s")
    ]


# --- UT-E-12: a question that ended with an error --------------------------------------------


def test_ut_e_12_an_error_counts_as_failed_in_each_of_its_metrics_and_is_listed() -> None:
    """UT-E-12: failed in figure accuracy, retrieval, honest gaps, answer quality, and
    listed with its code; a question that was not run counts in no metric."""
    asked = [
        question(
            "Q-1",
            "figure",
            figures=[expected("Revenue", "100"), expected("Net income", "10")],
            sections=["Item 8"],
        ),
        question("Q-2", "unanswerable"),
        question("Q-3", "comparison", years=(EARLIER_YEAR, YEAR), sections=["Item 7"]),
        question("Q-4", "figure", figures=[expected("Revenue", "100")], sections=["Item 8"]),
        question("Q-5", "unanswerable", sections=["Item 1"]),
    ]
    results = [
        errored("Q-1", "MODEL_ERROR"),
        errored("Q-2", "ANSWER_FORMAT"),
        errored("Q-3", "MODEL_ERROR"),
        _filed_result("100", question_id="Q-4", sections=("Item 8, Note 1",)),
        not_run("Q-5", "the library in use does not hold it"),
    ]
    ratings = _both(results, {"Q-4": "correct"})

    summary = summarise(asked, results, ratings, test_data=False)

    by_name = {metric.name: metric for metric in summary.metrics}
    assert list(by_name) == [
        QUOTE_ACCURACY,
        FIGURE_ACCURACY,
        RETRIEVAL,
        HONEST_GAPS,
        ANSWER_QUALITY,
        SPEED_ONE_YEAR,
        SPEED_COMPARISON,
    ]
    # Figures: 2 of Q-1 count as not given, 1 of Q-4 is given; Q-5 was not run.
    figures = by_name[FIGURE_ACCURACY]
    assert (figures.value, figures.counted, figures.state) == (Decimal("33.33"), 3, "missed")
    # Retrieval: Q-1 and Q-3 failed, Q-4 has its section; Q-5 is not counted.
    assert (by_name[RETRIEVAL].value, by_name[RETRIEVAL].counted) == (Decimal("33.33"), 3)
    # Honest gaps: Q-2 failed; Q-5 is not counted.
    gaps = by_name[HONEST_GAPS]
    assert (gaps.value, gaps.counted, gaps.state) == (Decimal("0.00"), 1, "missed")
    # Answer quality: the three errors have no answer to rate and count as not correct.
    quality = by_name[ANSWER_QUALITY]
    assert (quality.value, quality.counted, quality.state) == (Decimal("25.00"), 4, "missed")
    # Speed: only the answered question is timed; no comparison question was answered.
    assert (by_name[SPEED_ONE_YEAR].value, by_name[SPEED_ONE_YEAR].counted) == (
        Decimal("1.00"),
        1,
    )
    assert by_name[SPEED_COMPARISON].value is None
    assert by_name[QUOTE_ACCURACY].value is None

    listed = [(item.question_id, item.metric, item.facts) for item in summary.missed]
    no_rating = "there is no answer to rate, so it counts as not correct"
    assert listed == [
        (
            "Q-1",
            FIGURE_ACCURACY,
            "ended with the error MODEL_ERROR; expected figures that count as not given: 2",
        ),
        (
            "Q-1",
            RETRIEVAL,
            "ended with the error MODEL_ERROR; no passage from the expected section (Item 8) "
            "counts",
        ),
        (
            "Q-3",
            RETRIEVAL,
            "ended with the error MODEL_ERROR; no passage from the expected section (Item 7) "
            "counts",
        ),
        ("Q-2", HONEST_GAPS, "ended with the error ANSWER_FORMAT"),
        ("Q-1", ANSWER_QUALITY, f"ended with the error MODEL_ERROR; {no_rating}"),
        ("Q-2", ANSWER_QUALITY, f"ended with the error ANSWER_FORMAT; {no_rating}"),
        ("Q-3", ANSWER_QUALITY, f"ended with the error MODEL_ERROR; {no_rating}"),
        ("Q-1", SPEED_ONE_YEAR, "ended with the error MODEL_ERROR; there is no answer to time"),
        (
            "Q-2",
            SPEED_ONE_YEAR,
            "ended with the error ANSWER_FORMAT; there is no answer to time",
        ),
        ("Q-3", SPEED_COMPARISON, "ended with the error MODEL_ERROR; there is no answer to time"),
    ]
    assert summary.not_run == [("Q-5", "the library in use does not hold it")]
    assert "Q-5" not in {item.question_id for item in summary.missed}


def test_ut_e_12_errors_alone_give_zero_percent_and_never_a_made_up_number() -> None:
    """UT-E-12: with only errors the shares are 0 of their count; quality needs no rating,
    because no answer exists; speed has nothing to time."""
    asked = [
        question("Q-1", "figure", figures=[expected("Revenue", "100")], sections=["Item 8"]),
        question("Q-2", "unanswerable"),
    ]
    results = [errored("Q-1"), errored("Q-2")]

    summary = summarise(asked, results, [], test_data=False)

    shown = {metric.name: (metric.value, metric.state) for metric in summary.metrics}
    assert shown == {
        QUOTE_ACCURACY: (None, "not available"),
        FIGURE_ACCURACY: (Decimal("0.00"), "missed"),
        RETRIEVAL: (Decimal("0.00"), "missed"),
        HONEST_GAPS: (Decimal("0.00"), "missed"),
        ANSWER_QUALITY: (Decimal("0.00"), "missed"),
        SPEED_ONE_YEAR: (None, "not available"),
        SPEED_COMPARISON: (None, "not available"),
    }
    assert all(not isinstance(metric.value, float) for metric in summary.metrics)


def test_ut_e_12_an_error_without_an_event_is_listed_with_its_reason() -> None:
    """UT-E-12: when no error event exists, the reason stands where the code would."""
    asked = [question("Q-1", "unanswerable")]
    failed = replace(errored("Q-1"), error=None, reason="the question service raised X")

    summary = summarise(asked, [failed], [], test_data=False)

    assert failed.failure == "the question service raised X"
    assert errored("Q-2", "MODEL_ERROR").failure == "MODEL_ERROR"
    assert summary.missed[0] == MissedQuestion(
        "Q-1", HONEST_GAPS, "ended without an answer (the question service raised X)"
    )


# --- The complete run (UT-E-15, the rule behind the banner) -----------------------------------


def _complete_run() -> tuple[list[EvalQuestion], list[EvalResult], list[FinalRating]]:
    asked = full_set()
    results = [answered(item.question_id) for item in asked]
    ratings = _both(results, {item.question_id: "correct" for item in asked})
    return asked, results, ratings


def test_ut_e_15_a_run_is_complete_only_when_nothing_is_missing() -> None:
    """UT-E-15 (Section 7.4, last paragraph): not test data, every kind at its number,
    every question verified, none "not run", and every answer with its final rating."""
    asked, results, ratings = _complete_run()

    assert completeness_problems(asked, results, ratings, test_data=False) == []
    assert summarise(asked, results, ratings, test_data=False).complete is True

    assert completeness_problems(asked, results, ratings, test_data=True) == [
        "the question set is marked as test data"
    ]
    assert summarise(asked, results, ratings, test_data=True).complete is False

    # One text question less.
    assert completeness_problems(asked[1:], results[1:], ratings[1:], test_data=False) == [
        "kinds below the numbers of FR-11.1: text 9 of 10"
    ]

    unverified = [question(asked[0].question_id, checked_by=None), *asked[1:]]
    assert completeness_problems(unverified, results, ratings, test_data=False) == [
        "questions not verified by another member: 1"
    ]

    assert completeness_problems(asked, results[:-2], ratings[:-2], test_data=False) == [
        "questions without a result: 2"
    ]

    skipped = [not_run(asked[0].question_id), *results[1:]]
    assert completeness_problems(asked, skipped, ratings[1:], test_data=False) == [
        "questions that were not run: 1"
    ]

    assert completeness_problems(asked, results, ratings[3:], test_data=False) == [
        "answers without a final rating: 3"
    ]
    open_dispute = [FinalRating(asked[0].question_id, "correct", "wrong"), *ratings[1:]]
    assert completeness_problems(asked, results, open_dispute, test_data=False) == [
        "answers without a final rating: 1"
    ]
    assert summarise(asked, results, open_dispute, test_data=False).complete is False


def test_ut_e_15_every_reason_for_an_incomplete_run_is_named() -> None:
    """UT-E-15: several reasons at once are all named, in a fixed order."""
    asked = [question("Q-1", checked_by=None), question("Q-2")]
    results = [answered("Q-1"), not_run("Q-2")]

    assert completeness_problems(asked, results, [], test_data=True) == [
        "the question set is marked as test data",
        "kinds below the numbers of FR-11.1: text 2 of 10, figure 0 of 8, comparison 0 of 6, "
        "unanswerable 0 of 6",
        "questions not verified by another member: 1",
        "questions that were not run: 1",
        "answers without a final rating: 1",
    ]


def test_ut_e_15_an_error_does_not_make_a_run_incomplete() -> None:
    """UT-E-15: a question that ended with an error was run; it counts as failed, and the
    run is still complete."""
    asked, results, ratings = _complete_run()
    results[0] = errored(asked[0].question_id)

    summary = summarise(asked, results, ratings[1:], test_data=False)

    assert summary.complete is True
    assert completeness_problems(asked, results, ratings[1:], test_data=False) == []
