"""Regression tests of the answer check for the peer review of U2 (change request UC-3).

Each group answers one finding of the review: a number with the wrong sign, the wrong size, or
cut from a longer number; a right number under the wrong year or the wrong line item; labels
that the model writes; a comparison that lost a year; and the limits of the answer form.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from reporttrace.agent.answer_schema import (
    AgentAnswer,
    AgentComparisonCell,
    AgentComparisonRow,
    AgentQuote,
    AgentSentence,
)
from reporttrace.agent.checking import (
    STATUS_INCOMPLETE,
    AnswerChecker,
    calculation_label,
    figure_quoted_in_passage,
    label_fits_calculation,
    named_line_items,
    number_supported,
)
from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import Calculation, CheckedAnswer, Passage, RemovedItem, Selection
from reporttrace.tools.calculate import check_operands, compute, result_unit
from reporttrace.tools.numbers import find_numbers
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.custom_library import filed

D = Decimal
BOTH = Selection("AAPL", [2024, 2025])
P25 = "AAPL-FY2025-ITEM7-0000"
P24 = "AAPL-FY2024-ITEM7-0000"
TEXT25 = (
    "Total net sales increased 6% or $23.5 billion during 2025 compared to 2024, to "
    "$414.5 billion. Services net sales were $104.2 billion, as described in Note 12. "
    "The Company repurchased 250 million shares in fiscal 2025."
)
TEXT24 = "Total net sales increased 2% during 2024, to $391.0 billion."

REV23 = filed("AAPL", "revenue", 2023, 2025, "383285000000", filed_label="Net sales")
REV24 = filed("AAPL", "revenue", 2024, 2024, "391035000000", filed_label="Net sales")
REV25 = filed("AAPL", "revenue", 2025, 2025, "414530000000", filed_label="Net sales")
GROSS25 = filed("AAPL", "gross_profit", 2025, 2025, "193570000000")
RND24 = filed("AAPL", "research_and_development", 2024, 2024, "32000000000")
RND25 = filed("AAPL", "research_and_development", 2025, 2025, "31200000000")
LOSS23 = filed("AAPL", "net_income", 2023, 2024, "-4500000000")
NI25 = filed("AAPL", "net_income", 2025, 2025, "112010000000")
EPS25 = filed("AAPL", "eps_diluted", 2025, 2025, "6.75")
LABELS = {
    "revenue": "Revenue",
    "gross_profit": "Gross profit",
    "research_and_development": "Research and development expense",
    "net_income": "Net income",
    "eps_diluted": "Earnings per share, diluted",
}
GROWTH, RISE, RND_CHANGE, RND_DROP, MARGIN = (f"CALC-00{n}" for n in range(1, 6))


def _calculate(evidence: EvidenceRecord, operation: str, *sources: str) -> str:
    """Do what the ``calculate`` tool does, on the evidence of a test."""
    values = []
    for source in sources:
        figure, inner = evidence.figure(source), evidence.calculation(source)
        if figure is not None:
            values.append(f"{figure.value:f}")
        else:
            assert inner is not None
            values.append(f"{inner.result:f}")
    checked = check_operands(values, list(sources), evidence)
    calculation = compute(
        operation,
        checked.values,
        list(sources),
        calculation_id=evidence.next_calculation_id(),
        labels=checked.labels,
        based_on_quoted=checked.based_on_quoted,
        fiscal_year=checked.fiscal_year,
        unit=result_unit(operation, checked.operands, evidence),
    )
    evidence.add_calculation(calculation)
    return calculation.calculation_id


@pytest.fixture
def evidence() -> EvidenceRecord:
    record = EvidenceRecord()
    record.set_line_item_labels(LABELS)
    record.add_passages(
        [
            Passage(P25, "AAPL", 2025, "Item 7", 0, TEXT25, "u"),
            Passage(P24, "AAPL", 2024, "Item 7", 0, TEXT24, "u"),
        ]
    )
    record.add_figures([REV23, REV24, REV25, GROSS25, RND24, RND25, LOSS23, NI25, EPS25])
    assert _calculate(record, "percent_change", REV24.figure_id, REV25.figure_id) == GROWTH
    assert _calculate(record, "difference", REV24.figure_id, REV25.figure_id) == RISE
    assert _calculate(record, "percent_change", RND24.figure_id, RND25.figure_id) == RND_CHANGE
    assert _calculate(record, "difference", RND24.figure_id, RND25.figure_id) == RND_DROP
    assert _calculate(record, "percent_of", GROSS25.figure_id, REV25.figure_id) == MARGIN
    return record


def _s(text: str, *citations: str, topic: str = "the figure") -> AgentSentence:
    return AgentSentence(text=text, citations=list(citations), topic=topic)


def _reason(text: str, citations: list[str], evidence: EvidenceRecord) -> str | None:
    answer = make_answer(answer=[_s(text, *citations)])
    failures = AnswerChecker(BOTH).check(answer, evidence).failures
    return failures[0].reason if failures else None


def _build(
    answer: AgentAnswer, evidence: EvidenceRecord, selection: Selection = BOTH
) -> tuple[CheckedAnswer, list[RemovedItem]]:
    checker = AnswerChecker(selection)
    return checker.build_checked_answer(answer, checker.check(answer, evidence), evidence, False)


# --- 1. the sign of a number ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "citation", "reason"),
    [
        # Research and development expense went down by 2.5% (800 million dollars).
        ("R&D expense fell 2.5% from FY2024 to FY2025.", RND_CHANGE, None),
        ("R&D expense decreased by 2.5%.", RND_CHANGE, None),
        ("R&D expense declined 2.5%.", RND_CHANGE, None),
        ("R&D expense changed by -2.5%.", RND_CHANGE, None),
        ("R&D expense was 2.5% lower.", RND_CHANGE, None),
        ("R&D expense rose 2.5%.", RND_CHANGE, "unsupported_number"),
        ("R&D expense increased 2.5%.", RND_CHANGE, "unsupported_number"),
        ("R&D expense grew by 2.5%.", RND_CHANGE, "unsupported_number"),
        ("R&D expense changed by 2.5%.", RND_CHANGE, "unsupported_number"),
        ("R&D expense changed by +2.5%.", RND_CHANGE, "unsupported_number"),
        ("R&D expense declined by $800.0 million.", RND_DROP, None),
        ("R&D expense increased by $800.0 million.", RND_DROP, "unsupported_number"),
        # Revenue went up by 6.0% (23.5 billion dollars).
        ("Revenue increased 6.0%.", GROWTH, None),
        ("Revenue grew 6.0%.", GROWTH, None),
        ("Revenue decreased 6.0%.", GROWTH, "unsupported_number"),
        ("Revenue declined 6.0%.", GROWTH, "unsupported_number"),
        ("Revenue fell 6.0%.", GROWTH, "unsupported_number"),
        ("Revenue changed by -6.0%.", GROWTH, "unsupported_number"),
        ("Revenue rose by $23.5 billion.", RISE, None),
        ("Revenue fell by $23.5 billion.", RISE, "unsupported_number"),
        # A level below zero: a net loss of 4.5 billion dollars in FY2023.
        ("The company had a net loss of $4.5 billion in FY2023.", LOSS23.figure_id, None),
        ("Net income was -$4.5 billion in FY2023.", LOSS23.figure_id, None),
        ("Net income was $(4.5) billion in FY2023.", LOSS23.figure_id, None),
        ("Net income was $4.5 billion in FY2023.", LOSS23.figure_id, "unsupported_number"),
        ("Net income was -$112.0 billion in FY2025.", NI25.figure_id, "unsupported_number"),
        ("The net loss was $112.0 billion in FY2025.", NI25.figure_id, "unsupported_number"),
    ],
)
def test_a_number_must_have_the_sign_of_its_value(
    evidence: EvidenceRecord, text: str, citation: str, reason: str | None
) -> None:
    assert _reason(text, [citation], evidence) == reason


# --- 2. the size of a number, its unit, and whole numbers -----------------------------------


@pytest.mark.parametrize(
    ("text", "citation", "reason"),
    [
        ("Revenue was $414.5 billion in FY2025.", REV25.figure_id, None),
        ("Revenue was $414.5B in FY2025.", REV25.figure_id, None),
        ("Revenue was $414,530 million in FY2025.", REV25.figure_id, None),
        ("Revenue was $414.5 million in FY2025.", REV25.figure_id, "unsupported_number"),
        ("Revenue was $414.5 in FY2025.", REV25.figure_id, "unsupported_number"),
        ("Revenue was $414.5 trillion in FY2025.", REV25.figure_id, "unsupported_number"),
        ("Revenue was $999B in FY2025.", REV25.figure_id, "unsupported_number"),
        ("Revenue was 414.5% in FY2025.", REV25.figure_id, "unsupported_number"),
        ("Revenue grew 6.0%.", GROWTH, None),
        ("Revenue grew 6.0.", GROWTH, "unsupported_number"),
        ("Revenue grew $6.0.", GROWTH, "unsupported_number"),
        ("Revenue grew 6.0 billion.", GROWTH, "unsupported_number"),
        ("Diluted EPS was $6.75 in FY2025.", EPS25.figure_id, None),
        ("Diluted EPS was $6.75 billion in FY2025.", EPS25.figure_id, "unsupported_number"),
    ],
)
def test_a_number_must_have_the_size_and_unit_of_its_value(
    evidence: EvidenceRecord, text: str, citation: str, reason: str | None
) -> None:
    assert _reason(text, [citation], evidence) == reason


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Net sales reached $414.5 billion.", None),
        ("Services net sales were $104.2 billion.", None),
        ("Net sales increased 6%.", None),
        ("The company repurchased 250 million shares.", None),
        ("The company repurchased 14 stores.", "unsupported_number"),  # from "414.5"
        ("Net sales reached $14.5 billion.", "unsupported_number"),
        ("Net sales reached 4.5 billion.", "unsupported_number"),
        ("Net sales reached $414.5 million.", "unsupported_number"),
        ("Net sales reached $414.5.", "unsupported_number"),
        ("Net sales increased 6.0%.", "unsupported_number"),  # the report writes 6%
        ("Net sales increased 23.5%.", "unsupported_number"),  # $23.5 billion is not 23.5%
        ("The company lists 12 risks.", "unsupported_number"),  # from "Note 12"
        ("The company paid $250 million for shares.", "unsupported_number"),  # 250 million shares
        ("Net sales reached $999B.", "unsupported_number"),
    ],
)
def test_a_passage_supports_only_whole_numbers_as_written(
    evidence: EvidenceRecord, text: str, reason: str | None
) -> None:
    assert _reason(text, [P25], evidence) == reason


def test_a_year_of_the_passage_never_supports_a_number(evidence: EvidenceRecord) -> None:
    # "2025" appears in the passage only as a year; "2,025" is another number.
    assert _reason("The company opened 2,025 stores.", [P25], evidence) == "unsupported_number"
    assert _reason("The company opened 2025 stores.", [P25], evidence) is None  # read as a year


@pytest.mark.parametrize(
    ("quoted", "ok"),
    [
        ("$414.5 billion", True),
        ("$104.2 billion", True),
        ("6%", True),
        ("250 million shares", True),
        ("to $414.5 billion", True),
        ("414.5 billion", False),  # the currency sign was cut off
        ("$414.5", False),  # the scale was cut off
        ("14.5 billion", False),
        ("4.5 billion", False),
        ("$414.5 million", False),
        ("6", False),  # the percent sign was cut off
        ("2025", False),
        ("Note 12", False),
        ("Services", False),
        ("", False),
    ],
)
def test_a_quoted_figure_is_whole_and_exactly_as_written(quoted: str, ok: bool) -> None:
    assert figure_quoted_in_passage(quoted, TEXT25) is ok


# --- 3. the year of a number ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "citations", "reason"),
    [
        ("Revenue was $391.0 billion in FY2024.", [REV24.figure_id], None),
        ("FY2024 revenue was $391.0 billion.", [REV24.figure_id], None),
        ("Revenue was $391.0 billion.", [REV24.figure_id], None),
        ("Revenue was $391.0 billion in FY2025.", [REV24.figure_id], "wrong_year"),
        ("Revenue was $391.0 billion in fiscal 2025.", [REV24.figure_id], "wrong_year"),
        ("Revenue was $391.0 billion for fiscal year 2025.", [REV24.figure_id], "wrong_year"),
        ("FY2025 revenue was $391.0 billion.", [REV24.figure_id], "wrong_year"),
        ("In FY2025, revenue was $391.0 billion.", [REV24.figure_id], "wrong_year"),
        # Citing the figure of the right year as well does not rescue the wrong pairing.
        (
            "Revenue was $391.0 billion in FY2025.",
            [REV24.figure_id, REV25.figure_id],
            "wrong_year",
        ),
        (
            "In FY2025, revenue was $391.0 billion.",
            [REV24.figure_id, REV25.figure_id],
            "wrong_year",
        ),
        (
            "Revenue was $414.5 billion in FY2024 and $391.0 billion in FY2025.",
            [REV24.figure_id, REV25.figure_id],
            "wrong_year",
        ),
        (
            "Revenue was $391.0 billion in FY2024 and $414.5 billion in FY2025.",
            [REV24.figure_id, REV25.figure_id],
            None,
        ),
        (
            "Revenue grew from $391.0 billion in FY2024 to $414.5 billion in FY2025.",
            [REV24.figure_id, REV25.figure_id],
            None,
        ),
        (
            "In FY2025, revenue was $414.5 billion, compared with $391.0 billion a year earlier.",
            [REV24.figure_id, REV25.figure_id],
            None,
        ),
        (
            "FY2025 revenue of $414.5 billion was up 6.0% from $391.0 billion.",
            [REV24.figure_id, REV25.figure_id, GROWTH],
            None,
        ),
        ("Compared with FY2024, revenue was $414.5 billion.", [REV25.figure_id], None),
        ("Revenue was $414.5 billion, up from FY2024.", [REV25.figure_id], None),
        (
            "In FY2025 and FY2024, revenue was $414.5 billion and $391.0 billion, respectively.",
            [REV24.figure_id, REV25.figure_id],
            None,
        ),
        # A calculation belongs to the years of its inputs.
        ("Revenue grew 6.0% in FY2025.", [GROWTH], None),
        ("Revenue grew 6.0% from FY2024 to FY2025.", [GROWTH], None),
        ("Revenue grew 6.0% in FY2023.", [GROWTH], "wrong_year"),
        ("Revenue grew in FY2023.", [GROWTH], "wrong_year"),
        ("Revenue grew in FY2025.", [GROWTH], None),
        # A passage may speak of any year; code cannot tell.
        ("Net sales reached $414.5 billion in FY2025.", [P25], None),
        ("The company plans to be carbon neutral by 2030.", [P25], None),
    ],
)
def test_a_number_must_belong_to_the_year_the_sentence_names(
    evidence: EvidenceRecord, text: str, citations: list[str], reason: str | None
) -> None:
    assert _reason(text, citations, evidence) == reason


def test_an_earlier_year_printed_in_a_selected_report_may_be_used(
    evidence: EvidenceRecord,
) -> None:
    # FR-6.2: only FY2025 is selected; its report also prints FY2023.
    only_2025 = Selection("AAPL", [2025])
    answer = make_answer(
        answer=[
            _s("Revenue was $383.3 billion in FY2023.", REV23.figure_id),
            _s("Revenue was $383.3 billion in FY2025.", REV23.figure_id),
        ],
        figures=[make_figure("Revenue two years ago", REV23.figure_id)],
    )
    checker = AnswerChecker(only_2025)
    result = checker.check(answer, evidence)
    assert [(f.item_index, f.reason) for f in result.failures] == [(1, "wrong_year")]
    shown, _ = checker.build_checked_answer(answer, result, evidence, False)
    [row] = shown.figures
    assert (row.fiscal_year, row.source_report, row.display_value) == (2023, 2025, "$383.3 billion")


# --- 4. the line item of a number -----------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "citation", "reason"),
    [
        ("Revenue was $414.5 billion in FY2025.", REV25.figure_id, None),
        ("Net sales were $414.5 billion in FY2025.", REV25.figure_id, None),
        ("The company took in $414.5 billion in FY2025.", REV25.figure_id, None),
        ("Net income was $414.5 billion in FY2025.", REV25.figure_id, "wrong_metric"),
        ("Gross profit was $414.5 billion in FY2025.", REV25.figure_id, "wrong_metric"),
        ("Cost of sales was $414.5 billion in FY2025.", REV25.figure_id, "wrong_metric"),
        ("Operating cash flow was $414.5 billion in FY2025.", REV25.figure_id, "wrong_metric"),
        ("Revenue was $112.0 billion in FY2025.", NI25.figure_id, "wrong_metric"),
        ("Net income was $112.0 billion in FY2025.", NI25.figure_id, None),
        ("Diluted EPS was $6.75 in FY2025.", EPS25.figure_id, None),
        ("Earnings per share were $6.75 in FY2025.", EPS25.figure_id, None),
        ("Basic EPS was $6.75 in FY2025.", EPS25.figure_id, "wrong_metric"),
        ("Revenue grew 6.0%.", GROWTH, None),
        ("Net income grew 6.0%.", GROWTH, "wrong_metric"),
        ("Gross margin was 46.7% in FY2025.", MARGIN, None),
        ("Gross profit was 46.7% of revenue in FY2025.", MARGIN, None),
        ("Net margin was 46.7% in FY2025.", MARGIN, "wrong_metric"),
        ("Operating margin was 46.7% in FY2025.", MARGIN, "wrong_metric"),
    ],
)
def test_a_number_must_belong_to_the_line_item_the_sentence_names(
    evidence: EvidenceRecord, text: str, citation: str, reason: str | None
) -> None:
    assert _reason(text, [citation], evidence) == reason


def test_line_item_names_are_read_longest_first() -> None:
    assert named_line_items("Cost of sales rose while net sales fell.") == {
        "cost_of_revenue",
        "revenue",
    }
    assert named_line_items("Gross margin and operating income") == {
        "gross_profit",
        "operating_income",
    }
    assert named_line_items("Diluted earnings per share") == {"eps_diluted"}
    assert named_line_items("EPS") == {"eps_basic", "eps_diluted"}
    assert named_line_items("The company grew quickly.") == set()
    assert named_line_items("Research and development expense", LABELS) == {
        "research_and_development"
    }


# --- 5. the labels of figure rows -----------------------------------------------------------


def test_a_filed_figure_is_labelled_from_the_filed_data(evidence: EvidenceRecord) -> None:
    answer = make_answer(
        figures=[
            make_figure("Net income", REV25.figure_id),  # the model wrote the wrong name
            make_figure("anything", EPS25.figure_id),
            make_figure("Services net sales", P25, "$104.2 billion"),
        ]
    )
    shown, removed = _build(answer, evidence)
    rows = [
        (r.label, r.fiscal_year, r.display_value, r.unit, r.source_report) for r in shown.figures
    ]
    assert rows == [
        ('Revenue (filed as "Net sales")', 2025, "$414.5 billion", "USD", 2025),
        ("Earnings per share, diluted", 2025, "$6.75", "USD/shares", 2025),
        ("Services net sales", 2025, "$104.2 billion", "", 2025),
    ]
    assert shown.figures[2].quoted and not shown.figures[0].quoted
    assert removed == []
    assert "Net income" not in repr(shown)


def test_a_calculation_keeps_a_label_that_fits_it(evidence: EvidenceRecord) -> None:
    answer = make_answer(
        figures=[
            make_figure("Revenue growth", GROWTH),
            make_figure("Increase in net sales", RISE),
            make_figure("Gross margin", MARGIN),
            make_figure("Change in R&D expense", RND_CHANGE),
        ]
    )
    shown, removed = _build(answer, evidence)
    assert [(r.label, r.display_value, r.unit) for r in shown.figures] == [
        ("Revenue growth", "6.0%", "%"),
        ("Increase in net sales", "$23.5 billion", "USD"),
        ("Gross margin", "46.7%", "%"),
        ("Change in R&D expense", "-2.5%", "%"),
    ]
    assert all(row.source_report is None for row in shown.figures)
    assert removed == []


def test_a_label_that_does_not_fit_its_calculation_is_replaced(evidence: EvidenceRecord) -> None:
    answer = make_answer(
        figures=[
            make_figure("Net income growth", GROWTH),  # another line item
            make_figure("Revenue margin", GROWTH),  # the words of another operation
            make_figure("Revenue growth", MARGIN),  # a share is not a growth rate
            make_figure("Total revenue", RISE),  # a difference is not a total
            make_figure("", RND_DROP),
        ]
    )
    shown, removed = _build(answer, evidence)
    assert [row.label for row in shown.figures] == [
        "Percent change in Revenue, FY2024 to FY2025",
        "Percent change in Revenue, FY2024 to FY2025",
        "FY2025 Gross profit as a percentage of FY2025 Revenue",
        "Change in Revenue, FY2024 to FY2025",
        "Change in Research and development expense, FY2024 to FY2025",
    ]
    assert [row.display_value for row in shown.figures] == [
        "6.0%",
        "6.0%",
        "46.7%",
        "$23.5 billion",
        "-$800.0 million",
    ]
    assert {item.reason for item in removed} == {"label_replaced"}
    assert len(removed) == 5
    assert shown.gaps == []
    assert "Net income growth" not in repr(shown)


def test_calculation_labels_are_built_from_the_operation_and_the_inputs(
    evidence: EvidenceRecord,
) -> None:
    ratio = _calculate(evidence, "ratio", REV25.figure_id, EPS25.figure_id)
    total = _calculate(evidence, "sum", REV24.figure_id, REV25.figure_id)
    spread = _calculate(evidence, "difference", GROSS25.figure_id, REV25.figure_id)
    nested = _calculate(evidence, "percent_of", RISE, REV24.figure_id)

    def label(calculation_id: str) -> str:
        calculation = evidence.calculation(calculation_id)
        assert calculation is not None
        return calculation_label(calculation, evidence)

    assert label(ratio) == "FY2025 Revenue divided by FY2025 Earnings per share, diluted"
    assert label(total) == "Sum of FY2024 Revenue, FY2025 Revenue"
    assert label(spread) == "FY2025 Revenue minus FY2025 Gross profit"
    assert label(nested) == "CALC-002 as a percentage of FY2024 Revenue"
    growth = evidence.calculation(GROWTH)
    assert growth is not None
    assert label_fits_calculation("Revenue growth", growth, evidence)
    assert label_fits_calculation("Year-over-year change", growth, evidence)
    assert not label_fits_calculation("Share of revenue", growth, evidence)
    assert not label_fits_calculation("x" * 121, growth, evidence)


# --- 6. a comparison that lost a year -------------------------------------------------------


def _row(status: str, *cells: AgentComparisonCell, aspect: str = "revenue") -> AgentComparisonRow:
    return AgentComparisonRow(aspect=aspect, status=status, cells=list(cells))  # type: ignore[arg-type]


def _cell(year: int, *sentences: AgentSentence) -> AgentComparisonCell:
    return AgentComparisonCell(fiscal_year=year, sentences=list(sentences))


def test_the_status_of_a_comparison_follows_the_evidence_that_is_left(
    evidence: EvidenceRecord,
) -> None:
    good24 = _s("Revenue was $391.0 billion.", REV24.figure_id)
    good25 = _s("Revenue was $414.5 billion.", REV25.figure_id)
    bad25 = _s("Revenue was $420.0 billion.", REV25.figure_id, topic="revenue of the later year")
    answer = make_answer(
        answer=[_s("Revenue grew 6.0%.", GROWTH)],
        comparison=[
            _row("changed", _cell(2024, good24), _cell(2025, good25), aspect="revenue"),
            _row("changed", _cell(2024, good24), _cell(2025, bad25), aspect="revenue level"),
            _row("same", _cell(2024, good24), _cell(2025, bad25), aspect="pricing"),
            _row("same", _cell(2024, good24), aspect="strategy"),
            _row("only_some_years", _cell(2024, good24), _cell(2025), aspect="a new segment"),
            _row("changed", _cell(2025, bad25), aspect="margins"),
        ],
    )
    shown, removed = _build(answer, evidence)
    assert [(row.aspect, row.status) for row in shown.comparison] == [
        ("revenue", "changed"),
        ("revenue level", STATUS_INCOMPLETE),
        ("pricing", STATUS_INCOMPLETE),
        ("strategy", STATUS_INCOMPLETE),
        ("a new segment", "only_some_years"),
    ]
    assert shown.comparison[1].cells[2025] == []
    assert [gap.text for gap in shown.gaps] == [
        "No supported statement on revenue of the later year.",
        "No supported statement on revenue level for FY2025.",
        "No supported statement on pricing for FY2025.",
        "No supported statement on strategy for FY2025.",
        "No supported statement on a new segment for FY2025.",
        "No supported statement on margins.",
    ]
    assert len(removed) == 3 and {item.reason for item in removed} == {"unsupported_number"}
    assert "420.0" not in repr(shown)


def test_a_comparison_cell_checks_numbers_years_and_line_items_too(
    evidence: EvidenceRecord,
) -> None:
    answer = make_answer(
        comparison=[
            _row(
                "changed",
                _cell(
                    2024,
                    _s("Revenue was $391.0 billion.", REV24.figure_id),
                    _s("Revenue was $414.5 billion.", REV25.figure_id),  # an item of FY2025
                ),
                _cell(
                    2025,
                    _s("Revenue fell 6.0%.", GROWTH),
                    _s("Net income was $414.5 billion.", REV25.figure_id),
                    _s("Revenue was $414.5 billion in FY2024.", REV25.figure_id),
                ),
            )
        ]
    )
    failures = AnswerChecker(BOTH).check(answer, evidence).failures
    assert [(f.item_index, f.reason) for f in failures] == [
        (1, "wrong_year"),
        (2, "unsupported_number"),
        (3, "wrong_metric"),
        (4, "wrong_year"),
    ]


# --- 7. the limits that the answer schema names ---------------------------------------------


def test_the_answer_part_shows_at_most_five_supported_sentences(evidence: EvidenceRecord) -> None:
    good = [_s(f"Revenue grew 6.0% (point {chr(97 + n)}).", GROWTH) for n in range(6)]
    bad = _s("Revenue grew 9.9%.", GROWTH, topic="a made-up growth rate")
    answer = make_answer(answer=[good[0], bad, *good[1:]])
    checker = AnswerChecker(BOTH)
    result = checker.check(answer, evidence)
    assert [(f.item_index, f.reason) for f in result.failures] == [
        (1, "unsupported_number"),
        (6, "too_many_sentences"),
    ]
    shown, removed = checker.build_checked_answer(answer, result, evidence, False)
    assert [s.text for s in shown.sentences] == [s.text for s in good[:5]]
    # The sixth sentence was supported: it is logged, but no gap line claims it was not.
    assert [gap.text for gap in shown.gaps] == ["No supported statement on a made-up growth rate."]
    assert [(item.text, item.reason) for item in removed] == [
        ("Revenue grew 9.9%.", "unsupported_number"),
        (good[5].text, "too_many_sentences"),
    ]


def test_a_sentence_needs_a_text_a_citation_and_a_reasonable_length(
    evidence: EvidenceRecord,
) -> None:
    answer = make_answer(
        answer=[
            _s("Revenue grew.", topic="revenue growth"),
            _s("   ", GROWTH),
            _s("Revenue grew. " * 60, GROWTH),
            _s("Revenue grew.", GROWTH),
        ]
    )
    failures = AnswerChecker(BOTH).check(answer, evidence).failures
    assert [(f.item_index, f.reason) for f in failures] == [
        (0, "no_valid_citation"),
        (1, "empty_text"),
        (2, "too_long"),
    ]


def test_at_most_three_suggestions_are_shown(evidence: EvidenceRecord) -> None:
    answer = make_answer(
        answer=[_s("Revenue grew 6.0%.", GROWTH)],
        suggestions=["Why 6%?", "What drove Services?", "What are the risks?", "A", "B"],
    )
    shown, removed = _build(answer, evidence)
    assert shown.suggestions == ["What drove Services?", "What are the risks?", "A"]
    assert [(item.text, item.reason) for item in removed] == [
        ("Why 6%?", "suggestion_with_claim"),
        ("B", "too_many_suggestions"),
    ]


def test_a_sentence_cites_at_most_six_items(evidence: EvidenceRecord) -> None:
    six = [GROWTH, REV23.figure_id, REV24.figure_id, REV25.figure_id, GROSS25.figure_id, P25]
    assert _reason("Revenue grew 6.0%.", six, evidence) is None
    assert _reason("Revenue grew 6.0%.", [*six, P24], evidence) == "too_many_citations"


LONG_ID = "AAPL-FY2025-ITEM1A-0000"
RISK = "The Company faces risk number one. "
LONG_TEXT = RISK * 30 + "Net sales were $414.5 billion."


def test_a_quote_and_a_quoted_figure_keep_their_length_limits(evidence: EvidenceRecord) -> None:
    evidence.add_passages([Passage(LONG_ID, "AAPL", 2025, "Item 1A", 0, LONG_TEXT, "u")])
    short_quote, long_quote = (RISK * 10).strip(), (RISK * 20).strip()
    quoted_figure = RISK * 6 + "Net sales were $414.5 billion."
    assert len(short_quote) <= 600 < len(long_quote) and len(quoted_figure) > 200
    answer = make_answer(
        answer=[_s("Revenue grew 6.0%.", GROWTH)],
        figures=[
            make_figure("Net sales", LONG_ID, "$414.5 billion"),
            make_figure("Net sales", LONG_ID, quoted_figure),
        ],
        quotes=[
            AgentQuote(text=short_quote, evidence_id=LONG_ID, topic="risks"),
            AgentQuote(text=long_quote, evidence_id=LONG_ID, topic="risks"),
        ],
    )
    failures = AnswerChecker(BOTH).check(answer, evidence).failures
    assert [(f.part, f.item_index, f.reason) for f in failures] == [
        ("figures", 1, "unsupported_figure"),
        ("quotes", 1, "too_long"),
    ]


def test_long_topics_and_aspects_are_cut_and_an_empty_label_gets_a_name(
    evidence: EvidenceRecord,
) -> None:
    long_name = "the change in revenue " * 10
    answer = make_answer(
        answer=[_s("Revenue grew 6.0%.", GROWTH, topic=long_name)],
        figures=[make_figure("  ", P25, "$104.2 billion")],
        quotes=[AgentQuote(text="Services net sales were", evidence_id=P25, topic=long_name)],
        comparison=[
            _row(
                "changed",
                _cell(2024, _s("Revenue was $391.0 billion.", REV24.figure_id)),
                _cell(2025, _s("Revenue was $414.5 billion.", REV25.figure_id)),
                aspect=name,
            )
            for name in (long_name, "  ")
        ],
    )
    shown, removed = _build(answer, evidence)
    assert removed == []
    cut = " ".join(long_name.split())[:120]
    assert len(cut) == 120
    assert shown.sentences[0].topic == cut
    assert shown.quotes[0].topic == cut
    assert [row.aspect for row in shown.comparison] == [cut, "Comparison"]
    assert shown.figures[0].label == "Quoted figure"


# --- 8. calculations that build on other calculations or on quoted figures -------------------


def test_a_sentence_may_state_an_input_of_a_calculation(evidence: EvidenceRecord) -> None:
    share = _calculate(evidence, "percent_of", RISE, REV24.figure_id)  # 23.5 bn of 391.0 bn
    assert _reason(
        "The increase of $23.5 billion was 6.0% of FY2024 revenue.", [share], evidence
    ) is (None)
    assert _reason("The decrease of $23.5 billion was 6.0% of revenue.", [share], evidence) == (
        "unsupported_number"
    )
    quoted = check_operands(["104.2 billion", "414530000000"], [P25, REV25.figure_id], evidence)
    evidence.add_calculation(
        compute(
            "percent_of",
            quoted.values,
            [P25, REV25.figure_id],
            calculation_id="CALC-050",
            based_on_quoted=True,
            unit=result_unit("percent_of", quoted.operands, evidence),
        )
    )
    text = "Services net sales of $104.2 billion were 25.1% of revenue."
    assert _reason(text, ["CALC-050"], evidence) is None
    assert _reason(text.replace("104.2", "14.2"), ["CALC-050"], evidence) == "unsupported_number"
    assert _reason(text.replace("billion", "million"), ["CALC-050"], evidence) == (
        "unsupported_number"
    )


def test_number_supported_reads_the_direction_from_the_sentence(evidence: EvidenceRecord) -> None:
    text = "R&D expense fell 2.5%."
    [number] = find_numbers(text)
    assert number_supported(number, [RND_CHANGE], evidence, text)
    assert not number_supported(number, [RND_CHANGE], evidence)
    assert not number_supported(number, [GROWTH], evidence, text)


def test_a_comparison_cell_may_cite_a_calculation_of_its_year_only(
    evidence: EvidenceRecord,
) -> None:
    earlier = _calculate(evidence, "percent_change", REV23.figure_id, REV24.figure_id)
    evidence.add_calculation(
        Calculation("CALC-060", "sum", [D(1), D(2)], [P24, P24], D(3), "f", True, 2024)
    )
    answer = make_answer(
        comparison=[
            _row(
                "changed",
                _cell(2024, _s("Revenue grew 2.0%.", earlier), _s("The total was 3.", "CALC-060")),
                _cell(2025, _s("Revenue grew 2.0%.", earlier), _s("The total was 3.", "CALC-060")),
            )
        ]
    )
    failures = AnswerChecker(BOTH).check(answer, evidence).failures
    assert [(f.item_index, f.reason) for f in failures] == [(2, "wrong_year"), (3, "wrong_year")]


def test_labels_of_calculations_on_other_calculations(evidence: EvidenceRecord) -> None:
    gross24 = filed("AAPL", "gross_profit", 2024, 2024, "180683000000")
    evidence.add_figures([gross24])
    margin24 = _calculate(evidence, "percent_of", gross24.figure_id, REV24.figure_id)
    change = _calculate(evidence, "difference", margin24, MARGIN)
    answer = make_answer(
        figures=[
            make_figure("Change in gross margin", change),
            make_figure("Gross margin", change),  # does not say that it is a change
        ]
    )
    shown, removed = _build(answer, evidence)
    assert [row.label for row in shown.figures] == [
        "Change in gross margin",
        f"{MARGIN} minus {margin24}",
    ]
    assert [row.display_value for row in shown.figures] == ["0.5%", "0.5%"]
    assert [item.reason for item in removed] == ["label_replaced"]
    # A record made before the rules for comparable inputs: the label still names its inputs.
    odd = Calculation(
        "CALC-070", "percent_change", [D(1), D(2)], [REV24.figure_id, NI25.figure_id], D(100), "f"
    )
    assert calculation_label(odd, evidence) == (
        "Percent change from FY2024 Revenue to FY2025 Net income"
    )
