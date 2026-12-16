"""Reading tables and the table guard of change request UC-7 (UT-T1 to UT-T10)."""

from __future__ import annotations

import pytest

from reporttrace.agent.answer_schema import (
    AgentAnswer,
    AgentComparisonCell,
    AgentComparisonRow,
    AgentQuote,
)
from reporttrace.agent.checking import AnswerChecker
from reporttrace.agent.context import EvidenceRecord
from reporttrace.agent.tables import (
    TABLE_ROW,
    TABLE_SCALE,
    TABLE_YEAR,
    TableRow,
    cells_with,
    content_words,
    names,
    related_rows,
    table_failures,
    table_rows,
    with_table_failures,
)
from reporttrace.domain import CheckFailure, CheckResult, Selection
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.question_service import sentence
from tests.fakes.statements import (
    BALANCE_ID,
    BALANCE_SHEET_PART,
    COST_OF_SALES_2025,
    INCOME_ID,
    INCOME_STATEMENT,
    NET_SALES_2025,
    PRIOR_INCOME_ID,
    TICKER,
    TOTAL_REVENUES_2024,
    TOTAL_REVENUES_2025,
    statement_passage,
    statement_passages,
)

SCALE = "Amounts in millions, except per share data"
YEARS = (2025, 2024, 2023)


def _evidence() -> EvidenceRecord:
    evidence = EvidenceRecord()
    evidence.add_passages(statement_passages())
    return evidence


def _row(label: str, text: str = INCOME_STATEMENT) -> TableRow:
    (row,) = [row for row in table_rows(text) if row.label == label]
    return row


def _reasons(answer: AgentAnswer, evidence: EvidenceRecord | None = None) -> list[tuple[str, str]]:
    failures = table_failures(answer, evidence or _evidence(), set())
    return [(failure.part, failure.reason) for failure in failures]


def _total(number: str, quoted: str | None = None) -> AgentAnswer:
    """An answer that gives ``number`` as the total revenues of FY2025. ``quoted`` is the
    number as the passage writes it, when a sign stands before it there."""
    text = f"Acme's total revenues for FY2025 were {number}, in millions of dollars."
    return make_answer(
        answer=[sentence(text, INCOME_ID, topic="total revenues")],
        figures=[make_figure("Total revenues", INCOME_ID, quoted or number)],
    )


# UT-T1: the rows of a statement ----------------------------------------------------------


def test_rows_have_their_label_cells_years_and_scale() -> None:
    rows = table_rows(INCOME_STATEMENT)
    assert [row.label for row in rows] == [
        "Net sales",
        "Percentage change from comparable period",
        "Membership and other income",
        "Total revenues",
        "Cost of sales",
        "Restructuring charges",
        "Operating income",
        "Interest income",
        "Diluted net income per common share",
    ]
    assert all(row.years == YEARS and row.scale == SCALE for row in rows)
    net_sales = _row("Net sales")
    assert net_sales.cells == ("4,820", "4,510", "4,105") and not any(net_sales.percent)
    assert net_sales.line == "Net sales $ 4,820 $ 4,510 $ 4,105"


def test_special_rows_are_read_as_written() -> None:
    # the cells of a row can stand on the line after its label
    total = _row("Total revenues")
    assert total.cells == ("4,882", "4,565", "4,156")
    assert total.line == "Total revenues 4,882 4,565 4,156"
    # percentages, empty cells, amounts in parentheses, and a footnote mark
    assert _row("Percentage change from comparable period").percent == (True, True, True)
    assert _row("Restructuring charges").cells == ("", "", "37")
    assert _row("Interest income").cells == ("12", "9", "7")
    per_share = _row("Diluted net income per common share")
    assert per_share.cells == ("2.41", "2.10", "1.85")
    assert per_share.line.startswith("Diluted net income per common share(1) $ 2.41")
    # lines that are not rows: titles, group headings, and text
    labels = {row.label for row in table_rows(INCOME_STATEMENT)}
    assert not labels & {"Acme Corp.", "Revenues:", "See accompanying notes."}
    assert table_rows("Net sales grew in fiscal 2025 because of higher volume.") == ()


# UT-T2: the heading of a table -----------------------------------------------------------


@pytest.mark.parametrize(
    ("heading", "years"),
    [
        ("2025 2024 2023", (2025, 2024, 2023)),
        ("(In millions) 2024 2025", (2024, 2025)),
        ("Jan 26, 2025 Jan 28, 2024 Jan 29, 2023", (2025, 2024, 2023)),
        ("As of September 27, 2025 September 28, 2024", (2025, 2024)),
        ("Fiscal Years Ended January 31, 2025 2024", (2025, 2024)),
    ],
)
def test_a_heading_gives_the_years_of_the_columns(heading: str, years: tuple[int, ...]) -> None:
    # a row gets the years only when it has one cell for each of them
    (three,) = table_rows(f"{heading}\n\nNet sales 10 20 30")
    assert three.years == (years if len(years) == 3 else ())
    (two,) = table_rows(f"{heading}\n\nNet sales 10 20")
    assert two.years == (years if len(years) == 2 else ())


@pytest.mark.parametrize(
    "line",
    [
        "Sales rose in fiscal 2025 and fiscal 2024 for these reasons",  # text, not a heading
        "Fiscal year 2025",  # one year
        "2025 2025",  # the same year twice
        "2024 2026 2025",  # not in order
        "Notes due 2025 1,200",  # another number
    ],
)
def test_other_lines_are_not_a_heading(line: str) -> None:
    rows = table_rows(f"{line}\n\nNet sales 10 20\n\nCost of sales 5 6 7")
    assert rows and all(row.years == () for row in rows)


def test_a_passage_without_a_heading_gives_rows_without_years() -> None:
    rows = table_rows(BALANCE_SHEET_PART)
    assert [(row.label, row.cells, row.years, row.scale) for row in rows] == [
        ("Accounts payable", ("1,208", "1,115"), (), ""),
        ("Accrued liabilities", ("644", "590"), (), ""),
        ("Total current liabilities", ("1,852", "1,705"), (), ""),
    ]
    # a row with more or fewer cells than the heading has years gets no years
    rows = table_rows("2025 2024\n\nRevenue 130 60 114\n\nGross profit 97 44")
    assert [row.years for row in rows] == [(), (2025, 2024)]


# UT-T3: naming a row ---------------------------------------------------------------------


def test_a_row_is_named_by_every_word_of_its_label() -> None:
    total, sales = _row("Total revenues"), _row("Net sales")
    assert content_words("Total Revenues of the Year") == {"total", "revenue", "year"}
    assert names(total, content_words("Acme total revenue, FY2025"))
    assert not names(total, content_words("Revenue"))
    assert not names(sales, content_words("Total revenues"))
    assert names(_row("Cost of sales"), content_words("the cost of all sales"))
    assert content_words("losses and taxes of its activities") == {
        "loss",
        "tax",
        "its",
        "activity",
    }
    assert [
        (row.label, index) for row, index in cells_with("4,565", table_rows(INCOME_STATEMENT))
    ] == [("Total revenues", 1)]
    # a percentage is not an amount
    assert cells_with("6.9", table_rows(INCOME_STATEMENT)) == []


# UT-T4: the four cells of the acceptance cases, as figures and as sentences ---------------


def test_the_total_revenues_of_the_report_year_pass() -> None:
    assert _reasons(_total(TOTAL_REVENUES_2025)) == []


@pytest.mark.parametrize(
    ("number", "quoted", "reason"),
    [
        # the right row, the column of another year
        (TOTAL_REVENUES_2024, TOTAL_REVENUES_2024, TABLE_YEAR),
        # the right column, another row
        (NET_SALES_2025, f"$ {NET_SALES_2025}", TABLE_ROW),
        (COST_OF_SALES_2025, COST_OF_SALES_2025, TABLE_ROW),
    ],
)
def test_another_cell_given_as_the_total_revenues_of_the_year_fails(
    number: str, quoted: str, reason: str
) -> None:
    answer = _total(number, quoted)
    assert _reasons(answer) == [("answer", reason), ("figures", reason)]
    # the answer check of U2 alone accepts it: the number stands in the cited passage
    evidence = _evidence()
    checked = AnswerChecker(Selection(TICKER, (2025,))).check(answer, evidence)
    assert checked.passed
    guarded = with_table_failures(checked, answer, evidence)
    assert not guarded.passed and {failure.reason for failure in guarded.failures} == {reason}


def test_each_cell_passes_under_its_own_row_and_year() -> None:
    answer = make_answer(
        answer=[
            sentence(
                f"Net sales were {NET_SALES_2025} and cost of sales was {COST_OF_SALES_2025}, "
                "in millions of dollars, in FY2025.",
                INCOME_ID,
            ),
            sentence(
                f"Total revenues were {TOTAL_REVENUES_2025} in FY2025, up from "
                f"{TOTAL_REVENUES_2024} in FY2024, in millions of dollars.",
                INCOME_ID,
            ),
            sentence(
                f"In fiscal 2024, total revenues were {TOTAL_REVENUES_2024}, in millions of "
                "dollars (FY2025 report).",
                INCOME_ID,
            ),
        ],
        figures=[
            make_figure("Net sales", INCOME_ID, f"$ {NET_SALES_2025}"),
            make_figure("Cost of sales, in millions of dollars", INCOME_ID, COST_OF_SALES_2025),
            make_figure("Diluted net income per common share", INCOME_ID, "$ 2.41"),
        ],
    )
    assert _reasons(answer) == []


# UT-T5: a figure quoted from a table -----------------------------------------------------


def test_a_quoted_figure_needs_the_label_of_its_row_and_the_column_of_its_report() -> None:
    def reasons(label: str, quoted: str, source: str = INCOME_ID) -> list[tuple[str, str]]:
        return _reasons(make_answer(figures=[make_figure(label, source, quoted)]))

    assert reasons("Revenue", TOTAL_REVENUES_2025) == [("figures", TABLE_ROW)]
    assert reasons("Total revenues, fiscal 2024", TOTAL_REVENUES_2024) == [("figures", TABLE_YEAR)]
    # the same number is the total revenues of the report year in the FY2024 report
    assert reasons("Total revenues", TOTAL_REVENUES_2024, PRIOR_INCOME_ID) == []
    assert reasons("Basic net income per common share", "2.41") == [("figures", TABLE_ROW)]
    # the guard says nothing where the passage does not say enough
    assert reasons("Total current liabilities", "1,852", BALANCE_ID) == []  # no heading
    assert reasons("Anything", "99,999") == []  # not a cell
    assert reasons("Growth of net sales", "6.9 %") == []  # a percentage
    assert reasons("Net sales", "$4.82 billion") == []  # not as the table writes it: U2 decides


def test_a_filed_figure_and_a_calculation_are_not_read_as_table_numbers() -> None:
    evidence = _evidence()
    answer = make_answer(figures=[make_figure("Total revenues", "ACME-FIG-REV-FY2025-R2025")])
    assert table_failures(answer, evidence, set()) == []


# UT-T6: a sentence with table numbers ----------------------------------------------------


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        # the year of the column is not the year the sentence names
        (f"In FY2025, total revenues were {TOTAL_REVENUES_2024}.", TABLE_YEAR),
        (f"Total revenues were {TOTAL_REVENUES_2024}, in millions of dollars.", TABLE_YEAR),
        (f"Net sales were {NET_SALES_2025} in fiscal 2024.", TABLE_YEAR),
        # the sentence names a row that holds none of its numbers
        (f"Total revenues were {NET_SALES_2025} in FY2025.", TABLE_ROW),
        (f"FY2025 total revenues were {NET_SALES_2025} and cost of sales was 3,610.", TABLE_ROW),
        (f"Operating income was {COST_OF_SALES_2025}, in millions, in FY2025.", TABLE_ROW),
    ],
)
def test_a_sentence_that_misreads_the_table_fails(text: str, reason: str) -> None:
    assert _reasons(make_answer(answer=[sentence(text, INCOME_ID)])) == [("answer", reason)]


@pytest.mark.parametrize(
    "text",
    [
        # a number that is only compared with is not checked for its year
        f"Total revenues were {TOTAL_REVENUES_2025} in FY2025, up from {TOTAL_REVENUES_2024}.",
        f"Total revenues were {TOTAL_REVENUES_2025}, compared to {TOTAL_REVENUES_2024}.",
        # another name for the row, and no other row named: the guard cannot tell
        f"Revenue from sales was {NET_SALES_2025}, in millions of dollars, in FY2025.",
        # a number that is not a cell: each named row may belong to it
        f"Total revenues were $4.9 billion, with net sales of {NET_SALES_2025}, in FY2025.",
        # the row of the number is named; another row is named as well
        "Operating income was 498 in FY2025, on total revenues that grew.",
        # no number of the table at all
        "Total revenues grew because of higher membership income in FY2025.",
        "Net sales grew 6.9% in FY2025.",
    ],
)
def test_a_sentence_the_guard_cannot_judge_passes(text: str) -> None:
    assert _reasons(make_answer(answer=[sentence(text, INCOME_ID)])) == []


def test_sentences_without_a_cited_passage_and_comparison_cells() -> None:
    evidence = _evidence()
    no_passage = make_answer(answer=[sentence(f"Total revenues were {NET_SALES_2025}.", "X-1")])
    assert table_failures(no_passage, evidence, set()) == []

    def cell(year: int, text: str, source: str) -> AgentComparisonCell:
        return AgentComparisonCell(fiscal_year=year, sentences=[sentence(text, source)])

    comparison = make_answer(
        comparison=[
            AgentComparisonRow(
                aspect="total revenues",
                status="changed",
                cells=[
                    cell(2024, "Total revenues were 4,565, in millions.", PRIOR_INCOME_ID),
                    cell(2025, "Total revenues were 4,565, in millions.", INCOME_ID),
                    cell(2025, "Total revenues were 4,882, in millions.", INCOME_ID),
                ],
            )
        ]
    )
    # the cells are numbered as the answer check numbers them: only the second one fails
    failures = table_failures(comparison, evidence, set())
    assert [(f.part, f.item_index, f.reason) for f in failures] == [("comparison", 1, TABLE_YEAR)]
    assert table_failures(comparison, evidence, {("comparison", 1)}) == []


# UT-T7: years that the heading does not give for certain ----------------------------------


def test_the_year_is_not_checked_when_the_heading_is_not_about_the_report_year() -> None:
    # the newest year of the heading is not the fiscal year of the report: the dates may
    # belong to fiscal years with other numbers, so the column is not known
    text = "February 1, 2026 February 2, 2025\n\nNet sales 500 400"
    evidence = EvidenceRecord()
    evidence.add_passages([statement_passage("ACME-FY2025-ITEM8-0007", 2025, text)])
    answer = make_answer(
        answer=[sentence("Net sales were 400 in FY2025.", "ACME-FY2025-ITEM8-0007")],
        figures=[make_figure("Net sales", "ACME-FY2025-ITEM8-0007", "400")],
    )
    assert table_failures(answer, evidence, set()) == []
    # the row is still checked
    wrong = make_answer(figures=[make_figure("Gross profit", "ACME-FY2025-ITEM8-0007", "400")])
    assert _reasons(wrong, evidence) == [("figures", TABLE_ROW)]


# UT-T8: the guard only adds failures -----------------------------------------------------


def test_the_guard_adds_failures_and_removes_none() -> None:
    evidence = _evidence()
    answer = _total(NET_SALES_2025)
    earlier = CheckFailure("answer", 0, "unsupported_number", "text", "topic")
    result = with_table_failures(CheckResult([earlier]), answer, evidence)
    # the sentence that the answer check refused keeps its reason; the figure is added
    assert [(f.part, f.reason) for f in result.failures] == [
        ("answer", "unsupported_number"),
        ("figures", TABLE_ROW),
    ]
    passed = CheckResult([])
    assert with_table_failures(passed, _total(TOTAL_REVENUES_2025), evidence) is passed
    outside = _total(NET_SALES_2025).model_copy(update={"scope": "outside_reports"})
    assert with_table_failures(passed, outside, evidence) is passed


# UT-T9: the rows for the retry message ---------------------------------------------------

TOTAL_ROW = f"[{INCOME_ID}] Total revenues 4,882 4,565 4,156 (columns: 2025, 2024, 2023; {SCALE})"
SALES_ROW = f"[{INCOME_ID}] Net sales $ 4,820 $ 4,510 $ 4,105 (columns: 2025, 2024, 2023; {SCALE})"


def test_the_rows_of_a_failed_number_are_found_in_any_form() -> None:
    evidence = _evidence()

    def rows(text: str, reason: str = "unsupported_number", cited: str = INCOME_ID) -> list[str]:
        answer = make_answer(answer=[sentence(text, cited)])
        failure = CheckFailure("answer", 0, reason, text, "total revenues")
        return related_rows(failure, answer, evidence)

    # another scale, a rounded value, and no thousands separator all lead to the row
    assert rows("Total revenues were $4.882 billion in FY2025.") == [TOTAL_ROW]
    assert rows("Total revenues were $4.9 billion in FY2025.") == [TOTAL_ROW]
    assert rows("Revenue was 4882 in FY2025.") == [TOTAL_ROW]
    # the row of the number and the row that the sentence names
    assert rows(f"Total revenues were {NET_SALES_2025}.", TABLE_ROW) == [SALES_ROW, TOTAL_ROW]
    # nothing in the cited item: the other passages are read, the most recent first
    found = rows("Revenue was $4.565 billion.", cited="ACME-FIG-REV-FY2024-R2024")
    assert found == [
        f"[{PRIOR_INCOME_ID}] Total revenues 4,565 4,156 3,988 "
        f"(columns: 2024, 2023, 2022; {SCALE})",
        TOTAL_ROW,
    ]
    # only for a number, and never more than three rows
    assert rows("Total revenues grew.", "no_valid_citation", cited="X-1") == []
    assert len(rows("Sales were 4,820, 4,510, 4,105, 4,882, and 3,610.")) == 3


def test_rows_for_a_figure_a_comparison_cell_a_quote_and_an_unknown_item() -> None:
    evidence = _evidence()
    answer = make_answer(
        figures=[make_figure("Total revenues", INCOME_ID, "$4.882 billion")],
        quotes=[AgentQuote(text="Total revenues 4,882", evidence_id=INCOME_ID, topic="t")],
        comparison=[
            AgentComparisonRow(
                aspect="liabilities",
                status="changed",
                cells=[
                    AgentComparisonCell(
                        fiscal_year=2025,
                        sentences=[sentence("Accounts payable were 1,208.", BALANCE_ID)],
                    )
                ],
            )
        ],
    )
    figure = CheckFailure("figures", 0, "unsupported_figure", "$4.882 billion", "Total revenues")
    assert related_rows(figure, answer, evidence) == [TOTAL_ROW]
    cell = CheckFailure("comparison", 0, "wrong_year", "text", "topic")
    assert related_rows(cell, answer, evidence) == [
        f"[{BALANCE_ID}] Accounts payable 1,208 1,115 "
        "(the passage does not give the years of the columns)"
    ]
    quote = CheckFailure("quotes", 0, "quote_not_found", "Total revenues 4,882", "t")
    assert related_rows(quote, answer, evidence) == []
    # without the answer, the text of the failure itself is read
    alone = CheckFailure("answer", 5, "unsupported_number", "It was $4.882 billion.", "topic")
    assert related_rows(alone, None, evidence) == [TOTAL_ROW]
    assert related_rows(alone, make_answer(), evidence) == [TOTAL_ROW]


# More forms of lines and words --------------------------------------------------------------


def test_a_scale_without_parentheses_a_minus_sign_and_text_that_is_not_a_heading() -> None:
    rows = table_rows("In thousands\n\n2025 2024\n\nOther income -12 -9\n\nNet sales 10 20")
    assert [(row.label, row.cells, row.scale) for row in rows] == [
        ("Other income", ("12", "9"), "In thousands"),
        ("Net sales", ("10", "20"), "In thousands"),
    ]
    # a sentence that gives amounts in millions for a year is not the heading of a table
    text = "Sales in millions of dollars rose in fiscal 2025 for these reasons.\n\nNet sales 1 2"
    assert [row.scale for row in table_rows(text)] == [""]


def test_a_number_at_the_start_and_a_number_after_filler_words() -> None:
    def reasons(text: str) -> list[tuple[str, str]]:
        return _reasons(make_answer(answer=[sentence(text, INCOME_ID)]))

    assert reasons(f"{TOTAL_REVENUES_2024} were the total revenues of FY2025.") == [
        ("answer", TABLE_YEAR)
    ]
    assert reasons(f"Total revenues of FY2025 rose from about {TOTAL_REVENUES_2024}.") == []
    assert reasons(f"Total revenues of FY2025 rose to {TOTAL_REVENUES_2024}.") == [
        ("answer", TABLE_YEAR)
    ]


def test_a_quoted_text_whose_source_is_not_a_passage_is_left_to_the_answer_check() -> None:
    answer = make_answer(figures=[make_figure("Total revenues", "CALC-001", NET_SALES_2025)])
    assert table_failures(answer, _evidence(), set()) == []


def test_a_number_that_cannot_be_compared_gives_no_row(monkeypatch: pytest.MonkeyPatch) -> None:
    from reporttrace.agent import tables

    def broken(shown: str, exact: object) -> bool:
        raise ValueError(shown)

    monkeypatch.setattr(tables, "number_matches", broken)
    text = "Total revenues were $4.9 billion in FY2025."
    failure = CheckFailure("answer", 0, "unsupported_number", text, "total revenues")
    answer = make_answer(answer=[sentence(text, BALANCE_ID)])
    assert related_rows(failure, answer, _evidence()) == []


# UT-T10: the scale of a table number (BR-U3-110) -----------------------------------------

SHARES_TABLE = """(In millions, except number of shares, which are reflected in thousands) 2025 2024

Net income 1,204 1,010

Shares outstanding 8,024 8,051"""

TWO_TABLES = """(Amounts in thousands) 2025 2024

Franchise fees 9,120 8,640

Stores at the end of the year

2025 2024

Stores opened 1,410 1,320"""

LABELLED_SCALE = """(Amounts in millions) 2025 2024

Net income 1,204 1,010

Weighted-average shares (in thousands) 8,024 8,051"""


def _one(text: str, passage: str, evidence_id: str = "ACME-FY2025-ITEM8-0007") -> list[str]:
    evidence = EvidenceRecord()
    evidence.add_passages([statement_passage(evidence_id, 2025, passage)])
    answer = make_answer(answer=[sentence(text, evidence_id)])
    return [failure.reason for failure in table_failures(answer, evidence, set())]


@pytest.mark.parametrize("words", ["in thousands of dollars", "in billions of dollars"])
def test_a_table_number_in_another_scale_than_its_heading_fails(words: str) -> None:
    text = f"Acme's total revenues for FY2025 were {TOTAL_REVENUES_2025}, {words}."
    assert _reasons(make_answer(answer=[sentence(text, INCOME_ID)])) == [("answer", TABLE_SCALE)]


@pytest.mark.parametrize(
    "text",
    [
        f"Acme's total revenues for FY2025 were {TOTAL_REVENUES_2025}, in millions of dollars.",
        f"Acme's total revenues for FY2025 were {TOTAL_REVENUES_2025} (in millions).",
        # no scale is named: the answer check and the prompt decide, not the guard
        f"Acme's total revenues for FY2025 were {TOTAL_REVENUES_2025}.",
        # a scale that does not stand right after the number is not read as its scale
        f"Total revenues of {TOTAL_REVENUES_2025} for FY2025 came mostly from net sales, and "
        "Acme invested in billions of units of stock.",
    ],
)
def test_the_scale_of_the_heading_and_a_scale_elsewhere_pass(text: str) -> None:
    assert _reasons(make_answer(answer=[sentence(text, INCOME_ID)])) == []


def test_the_scale_after_the_last_of_two_numbers_is_checked() -> None:
    text = (
        f"For FY2025, net sales were {NET_SALES_2025} and cost of sales was "
        f"{COST_OF_SALES_2025}, in thousands of dollars."
    )
    assert _reasons(make_answer(answer=[sentence(text, INCOME_ID)])) == [("answer", TABLE_SCALE)]


def test_every_scale_that_the_heading_names_is_accepted() -> None:
    assert _one("Shares outstanding were 8,024, in thousands, in FY2025.", SHARES_TABLE) == []
    assert _one("Net income was 1,204, in millions of dollars, in FY2025.", SHARES_TABLE) == []
    assert _one("Net income was 1,204, in billions of dollars, in FY2025.", SHARES_TABLE) == [
        TABLE_SCALE
    ]


def test_a_scale_in_the_label_of_the_row_is_accepted() -> None:
    text = "Weighted-average shares were 8,024, in thousands, in FY2025."
    assert _one(text, LABELLED_SCALE) == []
    assert _one("Net income was 1,204, in thousands of dollars, in FY2025.", LABELLED_SCALE) == [
        TABLE_SCALE
    ]


def test_a_table_without_a_note_on_the_scale_is_not_judged() -> None:
    # the second part of a balance sheet has no heading at all
    evidence = _evidence()
    text = "Accounts payable were 1,208, in thousands of dollars."
    assert _reasons(make_answer(answer=[sentence(text, BALANCE_ID)]), evidence) == []


def test_a_later_table_does_not_take_over_the_note_of_the_table_before() -> None:
    first, second = table_rows(TWO_TABLES)
    assert (first.label, first.scale) == ("Franchise fees", "Amounts in thousands")
    assert (second.label, second.scale, second.years) == ("Stores opened", "", (2025, 2024))
    assert "Amounts in thousands" not in second.described("ACME-FY2025-ITEM8-0007")
    # so a count of stores is not refused for a scale that only the first table has
    assert _one("Acme opened 1,410 stores in FY2025.", TWO_TABLES) == []
    assert _one("Stores opened were 1,410, in millions, in FY2025.", TWO_TABLES) == []
    assert _one("Franchise fees were 9,120, in millions of dollars, in FY2025.", TWO_TABLES) == [
        TABLE_SCALE
    ]


def test_the_row_of_a_wrong_scale_is_given_with_the_note_of_its_heading() -> None:
    text = f"Acme's total revenues for FY2025 were {TOTAL_REVENUES_2025}, in thousands of dollars."
    answer = make_answer(answer=[sentence(text, INCOME_ID)])
    (failure,) = table_failures(answer, _evidence(), set())
    assert failure.reason == TABLE_SCALE
    assert related_rows(failure, answer, _evidence()) == [
        f"[{INCOME_ID}] Total revenues 4,882 4,565 4,156 (columns: 2025, 2024, 2023; {SCALE})"
    ]
