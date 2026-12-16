"""Where a quote and a quoted figure stand in a passage (U4): UT-A-12 to UT-A-37.

The data is built for the tests. No real company, number, or evidence ID is used.
"""

from __future__ import annotations

import random
from datetime import date
from decimal import Decimal

import pytest

from reporttrace.agent.checking import normalise_quote, quote_in_passage
from reporttrace.agent.tables import table_rows
from reporttrace.api.locating import (
    comparison_form,
    filed_figure_places,
    quote_span,
    quoted_figure_mark,
    row_spans,
)
from reporttrace.api.schemas import FigureMark, Span
from reporttrace.domain import Figure, Passage
from tests.fakes.fake_index import sample_passages


def _passage(text: str, fiscal_year: int = 2030, ticker: str = "ABC", number: int = 1) -> Passage:
    return Passage(
        evidence_id=f"{ticker}-FY{fiscal_year}-ITEM7-{number:04d}",
        ticker=ticker,
        fiscal_year=fiscal_year,
        section="Item 7",
        position=number,
        text=text,
        filing_url="https://www.sec.gov/x",
    )


def _cut(text: str, span: Span | None) -> str:
    assert span is not None
    return text[span.start : span.end]


# --- Quotes: UT-A-12 to UT-A-18 -------------------------------------------------------------

PLAIN = "Net sales rose because demand was strong in every region. Costs fell."


def test_ut_a_12_a_quote_that_stands_in_the_passage_is_found_at_its_exact_positions() -> None:
    """UT-A-12."""
    span = quote_span("demand was strong in every region", PLAIN)
    start = PLAIN.index("demand")
    assert span == Span(start=start, end=start + len("demand was strong in every region"))


def test_ut_a_13_marks_dashes_line_breaks_and_spaces_do_not_hide_a_quote() -> None:
    """UT-A-13: the positions cover the original characters of the passage."""
    stored = "Intro.\n\nThe “Plan” — our  long term\n   strategy — didn’t change.\tEnd."
    quote = 'The "Plan" - our long term strategy - didn\'t change.'

    span = quote_span(quote, stored)

    assert _cut(stored, span) == ("The “Plan” — our  long term\n   strategy — didn’t change.")
    assert normalise_quote(_cut(stored, span)) == normalise_quote(quote)
    # The other direction: curly marks in the quote, plain marks in the passage.
    plain = 'It said "growth - not size" matters.'
    assert _cut(plain, quote_span("“growth – not size” matters", plain)) == (
        '"growth - not size" matters'
    )


def test_ut_a_14_a_quote_in_another_case_is_not_found() -> None:
    """UT-A-14: the case is kept, as in the answer check."""
    assert quote_span("Demand Was Strong in every region", PLAIN) is None
    assert quote_span("DEMAND WAS STRONG", PLAIN) is None


def test_ut_a_15_words_that_are_not_in_the_passage_give_no_positions() -> None:
    """UT-A-15: nothing is guessed."""
    assert quote_span("demand was weak in every region", PLAIN) is None
    assert quote_span("", PLAIN) is None
    assert quote_span("   ", PLAIN) is None
    assert quote_span("demand was strong", "") is None


def test_ut_a_16_words_that_stand_twice_give_the_first_place() -> None:
    """UT-A-16."""
    text = "Margins improved this year. Later the report says margins improved this year again."
    span = quote_span("improved this year", text)
    assert span is not None and span.start == text.index("improved this year")
    assert text.count("improved this year") == 2


@pytest.mark.parametrize(
    "quote",
    [
        '"demand was strong in every region"',
        "'demand was strong in every region'",
        "“demand was strong in every region”",
        '  "demand was strong in every region"  ',
    ],
)
def test_ut_a_17_a_quote_inside_quotation_marks_is_found_without_them(quote: str) -> None:
    """UT-A-17: as the answer check of U2 reads a quote."""
    assert _cut(PLAIN, quote_span(quote, PLAIN)) == "demand was strong in every region"
    assert quote_in_passage(quote, PLAIN)


def test_ut_a_17_marks_that_belong_to_the_passage_are_kept() -> None:
    """A quotation mark at one end only is part of the words."""
    text = 'The board called it "a turning point" for the company.'
    assert _cut(text, quote_span('"a turning point" for the company', text)) == (
        '"a turning point" for the company'
    )


_ALPHABET = list("abc XYZ 019 .,;:()$%") + [
    "\n",
    "\t",
    "\r\n",
    " ",
    "“",
    "”",
    "‘",
    "’",
    "–",
    "—",
    "′",
    "″",
    "„",
    " ",
    "\x0b",
    "　",
    "é",
]


def _generated_texts(count: int = 300) -> list[str]:
    source = random.Random(5940)
    return [
        "".join(source.choice(_ALPHABET) for _ in range(source.randint(0, 120)))
        for _ in range(count)
    ]


def test_ut_a_18_the_comparison_form_of_u4_equals_normalise_quote_of_u2() -> None:
    """UT-A-18, first half: for every passage of the test library and for generated text."""
    texts = [passage.text for passage in sample_passages()] + _generated_texts()
    assert len(texts) > 300
    for text in texts:
        form, origins = comparison_form(text)
        assert form == normalise_quote(text)
        assert len(origins) == len(form)
        assert origins == sorted(origins)
        assert all(0 <= place < len(text) for place in origins)


def test_ut_a_18_positions_agree_with_quote_in_passage() -> None:
    """UT-A-18, second half: whenever ``quote_in_passage`` is true for words cut from a
    passage, U4 returns positions whose characters compare equal to the quote."""
    source = random.Random(23)
    texts = [passage.text for passage in sample_passages()] + _generated_texts()
    checked = 0
    for text in texts:
        words = normalise_quote(text).split(" ")
        if len(words) < 4:
            continue
        for _ in range(4):
            first = source.randrange(0, len(words) - 2)
            quote = " ".join(words[first : first + source.randint(3, 12)])
            if not quote_in_passage(quote, text):
                continue
            span = quote_span(quote, text)
            assert span is not None, (quote, text)
            assert 0 <= span.start < span.end <= len(text)
            expected = normalise_quote(quote)
            if len(expected) >= 2 and expected[0] in "\"'" and expected[-1] == expected[0]:
                expected = expected[1:-1].strip()
            assert normalise_quote(text[span.start : span.end]) == expected
            checked += 1
    assert checked > 200


# --- Quoted figures: UT-A-19 to UT-A-30 -----------------------------------------------------

TABLE = (
    "Results of operations (in millions)\n"
    "2030 2029 2028\n"
    "Net sales 1,250 1,100 900\n"
    "Cost of sales 700 650 500\n"
    "Inventory 480 480 450\n"
    "Gross margin 44.0 % 40.9 % 44.4 %\n"
    "Management expects growth to continue."
)


def _mark(label: str, value: str, text: str = TABLE, year: int = 2030) -> FigureMark:
    return quoted_figure_mark(label, year, value, _passage(text, year))


def _unconfirmed(mark: FigureMark) -> None:
    """No claim about a row or a column."""
    assert mark.level in ("value", "passage")
    assert mark.row is None and mark.column_year is None


def test_ut_a_19_one_cell_in_the_named_row_under_the_year_of_the_figure() -> None:
    """UT-A-19: the positions of the row and of the cell, with the year of the column."""
    mark = _mark("Net sales", "1,250")

    assert mark.level == "cell" and mark.column_year == 2030
    assert _cut(TABLE, mark.row) == "Net sales 1,250 1,100 900"
    assert _cut(TABLE, mark.cell) == "1,250"
    assert mark.row is not None and mark.cell is not None
    assert mark.row.start <= mark.cell.start and mark.cell.end <= mark.row.end
    # A value written with its sign is read as the table guard of U3 reads it.
    assert _mark("Net sales", "$1,250").level == "cell"


def test_ut_a_20_two_cells_that_pass_the_checks_give_no_row_and_no_cell() -> None:
    """UT-A-20: nothing is marked only because a number looks the same."""
    text = (
        "By product\n2030 2029\nNet sales 1,250 1,100\n"
        "By region\n2030 2029\nNet sales 1,250 1,300\n"
    )
    mark = _mark("Net sales", "1,250", text)
    assert mark == FigureMark(level="passage")


def test_ut_a_21_a_table_without_a_heading_of_years_confirms_no_column() -> None:
    """UT-A-21."""
    mark = _mark("Net sales", "1,250", "Selected data\nNet sales 1,250 1,100 900\n")
    _unconfirmed(mark)


def test_ut_a_22_a_value_in_the_column_of_another_year_confirms_no_column() -> None:
    """UT-A-22: the value stands only under 2029; the figure row is of 2030."""
    mark = _mark("Net sales", "1,100")
    _unconfirmed(mark)


def test_ut_a_23_a_heading_whose_newest_year_is_not_the_year_of_the_report() -> None:
    """UT-A-23: the rule of the table guard of U3."""
    text = "Prior periods\n2029 2028\nNet sales 1,100 900\n"
    mark = _mark("Net sales", "1,100", text, year=2030)
    _unconfirmed(mark)
    # The same table in the report of 2029 confirms the column.
    assert _mark("Net sales", "1,100", text, year=2029).level == "cell"


def test_ut_a_24_a_row_that_the_label_does_not_name_is_not_used() -> None:
    """UT-A-24."""
    mark = _mark("Operating income", "1,250")
    _unconfirmed(mark)
    assert _mark("Cost of sales", "1,250").row is None


def test_ut_a_25_a_percentage_cell_is_never_matched() -> None:
    """UT-A-25."""
    for value in ("44.0", "44.0%", "44.0 %"):
        mark = _mark("Gross margin", value)
        assert mark.level in ("value", "passage")
        assert mark.row is None and mark.column_year is None


def test_ut_a_26_a_value_in_two_columns_of_one_row_gives_the_row_and_no_cell() -> None:
    """UT-A-26: the row with the confirmed year, and no positions of a cell."""
    mark = _mark("Inventory", "480")

    assert mark.level == "row" and mark.column_year == 2030
    assert _cut(TABLE, mark.row) == "Inventory 480 480 450"
    assert mark.cell is None


def test_ut_a_27_the_positions_cover_exactly_the_stored_characters() -> None:
    """UT-A-27: also when the label of the row stands on the line before."""
    text = (
        "Summary\n"
        "\t2030   2029\n"
        "   Total net revenue\n"
        "\n"
        "     $  2,500    $  2,000  \n"
        "   Net income   $ 300   $ 250\n"
    )
    mark = _mark("Total net revenue", "2,500", text)

    assert mark.level == "cell" and mark.column_year == 2030
    assert _cut(text, mark.row) == "Total net revenue\n\n     $  2,500    $  2,000"
    assert _cut(text, mark.cell) == "2,500"

    same_line = _mark("Net income", "300", text)
    assert _cut(text, same_line.row) == "Net income   $ 300   $ 250"
    assert _cut(text, same_line.cell) == "300"


def test_ut_a_28_a_row_whose_line_stands_twice_is_not_marked() -> None:
    """UT-A-28: one cell passes the checks, and its line stands a second time in the text."""
    text = (
        "Current table\n2030 2029\nNet sales 1,250 1,100\n"
        "Earlier table\n2028 2027\nNet sales 1,250 1,100\n"
    )
    rows = table_rows(text)
    assert [row.years for row in rows] == [(2030, 2029), (2028, 2027)]
    assert len(row_spans(rows[0], text)) == 2

    mark = _mark("Net sales", "1,250", text)
    assert mark == FigureMark(level="passage")


def test_ut_a_29_a_value_that_stands_once_is_marked_without_a_claim_about_its_place() -> None:
    """UT-A-29: only the characters of the value."""
    text = "Selected data\nNet sales 1,250 1,100 900\nThe company opened 12 stores."
    mark = _mark("Net sales", "1,250", text)

    assert mark.level == "value"
    assert _cut(text, mark.cell) == "1,250"
    assert mark.row is None and mark.column_year is None

    # A value in a sentence, with its scale word, is marked in the same way.
    sentence = "Revenue grew to $41.5 billion, driven by services."
    in_sentence = _mark("Revenue", "$41.5 billion", sentence)
    assert in_sentence.level == "value"
    assert _cut(sentence, in_sentence.cell) == "$41.5 billion"


def test_ut_a_29_a_value_that_is_only_part_of_a_number_is_not_marked() -> None:
    """BR-U4-48: the value must stand as a whole number."""
    text = "Selected data\nNet sales 11,250 1,100 900\n"
    assert _mark("Net sales", "1,250", text) == FigureMark(level="passage")
    assert _mark("Net sales", "7,777") == FigureMark(level="passage")


def test_ut_a_30_every_row_of_the_test_library_is_found_again_in_the_stored_text() -> None:
    """UT-A-30: the lines of the stored text give back every row that ``table_rows`` reads."""
    rows = 0
    for passage in sample_passages():
        for row in table_rows(passage.text):
            spans = row_spans(row, passage.text)
            assert spans, (passage.evidence_id, row.line)
            for span in spans:
                assert " ".join(passage.text[span.start : span.end].split()) == row.line
            rows += 1
    assert rows > 0


# --- Filed figures (priority 2): UT-A-31 to UT-A-37 -----------------------------------------

STATEMENT = (
    "Consolidated statements (in millions, except per share amounts)\n"
    "2030 2029\n"
    "Total revenues 1,250 1,100\n"
    "Other revenues 1,250 90\n"
    "Net income 300 250\n"
    "Payments for dividends (500) (450)\n"
    "Diluted earnings per share 2.50 2.10\n"
)


def _figure(
    value: str,
    *,
    label: str = "Total revenues",
    year: int = 2030,
    source: int = 2030,
    unit: str = "USD",
    ticker: str = "ABC",
) -> Figure:
    return Figure(
        figure_id=f"{ticker}-FIG-REV-FY{year}-R{source}",
        ticker=ticker,
        line_item="revenue",
        filed_label=label,
        fiscal_year=year,
        period_start=date(year, 1, 1),
        period_end=date(year, 12, 31),
        value=Decimal(value),
        unit=unit,
        source_fiscal_year=source,
        filing_url="https://www.sec.gov/x",
    )


def _places(figure: Figure, text: str = STATEMENT, name: str = "Revenue") -> list[str]:
    passage = _passage(text, figure.source_fiscal_year, figure.ticker)
    return [
        f"{passage.text[place.row.start : place.row.end]}|"
        f"{passage.text[place.cell.start : place.cell.end] if place.cell else ''}"
        for place in filed_figure_places(figure, name, [passage])
    ]


def test_ut_a_31_a_figure_that_passes_every_check_is_located() -> None:
    """UT-A-31: the evidence ID, the row, and the cell."""
    figure = _figure("1250000000")
    passage = _passage(STATEMENT)

    places = filed_figure_places(figure, "Revenue", [passage])

    assert len(places) == 1
    assert places[0].passage.evidence_id == passage.evidence_id
    assert _places(figure) == ["Total revenues 1,250 1,100|1,250"]
    # A figure of the earlier year that the same report filed is found in its column.
    assert _places(_figure("1100000000", year=2029)) == ["Total revenues 1,250 1,100|1,100"]


def test_ut_a_32_the_same_amount_under_another_label_is_not_located() -> None:
    """UT-A-32: amount, year, and scale agree, the label does not."""
    assert _places(_figure("1250000000", label="Operating income"), name="Operating income") == []
    # "Other revenues" writes 1,250 too; the label "Total revenues" does not name it.
    assert _places(_figure("1250000000")) == ["Total revenues 1,250 1,100|1,250"]


def test_ut_a_33_an_amount_in_the_column_of_another_year_is_not_located() -> None:
    """UT-A-33."""
    assert _places(_figure("1100000000", year=2030)) == []
    assert _places(_figure("1250000000", year=2029)) == []


@pytest.mark.parametrize(
    "heading",
    [
        "Consolidated statements",
        "Consolidated statements (in millions; share data in thousands)",
        "Consolidated statements (in hundreds)",
    ],
)
def test_ut_a_34_without_exactly_one_known_scale_nothing_is_located(heading: str) -> None:
    """UT-A-34: no scale note, two scale words, or a word that is not one of the three."""
    text = STATEMENT.replace(
        "Consolidated statements (in millions, except per share amounts)", heading
    )
    assert _places(_figure("1250000000"), text) == []


def test_ut_a_34_a_per_share_figure_needs_no_scale() -> None:
    """UT-A-34."""
    figure = _figure("2.50", label="Diluted earnings per share", unit="USD/shares")
    text = STATEMENT.replace(" (in millions, except per share amounts)", "")
    expected = ["Diluted earnings per share 2.50 2.10|2.50"]
    assert _places(figure, text, name="Diluted EPS") == expected
    assert _places(figure, STATEMENT, name="Diluted EPS") == expected


def test_ut_a_35_another_amount_is_not_located_and_brackets_match_the_filed_value() -> None:
    """UT-A-35."""
    assert _places(_figure("1250000001")) == []
    assert _places(_figure("1250")) == []
    for value in ("500000000", "-500000000"):
        figure = _figure(value, label="Payments for dividends")
        assert _places(figure, name="Dividends paid") == ["Payments for dividends (500) (450)|500"]


def test_ut_a_36_a_report_of_another_company_or_source_year_is_never_read() -> None:
    """UT-A-36."""
    figure = _figure("1250000000", source=2030)
    other_company = _passage(STATEMENT, 2030, ticker="XYZ")
    other_year = _passage(STATEMENT.replace("2030 2029", "2031 2030"), 2031)

    assert filed_figure_places(figure, "Revenue", [other_company, other_year]) == []
    own = _passage(STATEMENT, 2030)
    assert len(filed_figure_places(figure, "Revenue", [other_company, own, other_year])) == 1


def test_ut_a_37_two_rows_that_pass_are_counted_and_the_first_comes_first() -> None:
    """UT-A-37."""
    figure = _figure("1250000000")
    first = _passage(STATEMENT, number=1)
    second = _passage(
        "Segment note (in millions)\n2030 2029\nTotal revenues 1,250 1,099\n", number=2
    )

    places = filed_figure_places(figure, "Revenue", [first, second])

    assert [place.passage.evidence_id for place in places] == [
        first.evidence_id,
        second.evidence_id,
    ]
