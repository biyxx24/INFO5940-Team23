from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from reporttrace.agent.answer_schema import (
    AgentAnswer,
    AgentComparisonCell,
    AgentComparisonRow,
    AgentFigure,
    AgentGap,
    AgentQuote,
    AgentSentence,
)
from reporttrace.agent.checking import (
    FALLBACK_GAP,
    NOTE_LIMIT,
    NOTE_NO_ANSWER,
    NOTE_OUTSIDE,
    AnswerChecker,
    find_numbers,
    gap_line,
    normalise_quote,
    number_matches,
)
from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import Calculation, Figure, Passage, Selection

D = Decimal
P25 = "AAPL-FY2025-ITEM7-0000"
P24 = "AAPL-FY2024-ITEM7-0000"
REV25 = "AAPL-FIG-REV-FY2025-R2025"
REV24 = "AAPL-FIG-REV-FY2024-R2024"
TEXT25 = (
    "Total net sales increased 6% or $23.5 billion during 2025 compared to 2024, to "
    "\u201c$414.5 billion,\u201d driven by higher net sales of Services and iPhone."
)
TEXT24 = "Total net sales increased 2% during 2024, driven by Services."
BOTH = Selection("AAPL", [2024, 2025])


def _figure(figure_id: str, year: int, value: str) -> Figure:
    return Figure(
        figure_id,
        "AAPL",
        "revenue",
        "Net sales",
        year,
        date(year - 1, 10, 1),
        date(year, 9, 30),
        D(value),
        "USD",
        year,
        "u",
    )


@pytest.fixture
def evidence() -> EvidenceRecord:
    record = EvidenceRecord()
    record.add_passages(
        [
            Passage(P25, "AAPL", 2025, "Item 7", 0, TEXT25, "u"),
            Passage(P24, "AAPL", 2024, "Item 7", 0, TEXT24, "u"),
        ]
    )
    record.add_figures([_figure(REV25, 2025, "414530000000"), _figure(REV24, 2024, "391035000000")])
    record.add_calculation(
        Calculation(
            "CALC-001",
            "percent_change",
            [D("391035000000"), D("414530000000")],
            [REV24, REV25],
            D("6.008413569117853900545986932"),
            "percent_change = (b - a) / a x 100",
        )
    )
    record.add_calculation(
        Calculation(
            "CALC-002",
            "difference",
            [D("391035000000"), D("414530000000")],
            [REV24, REV25],
            D("23495000000"),
            "difference = b - a",
        )
    )
    return record


def _s(text: str, *citations: str, topic: str = "revenue growth") -> AgentSentence:
    return AgentSentence(text=text, citations=list(citations), topic=topic)


def _reasons(answer: AgentAnswer, evidence: EvidenceRecord, selection: Selection = BOTH) -> list:
    return [
        (f.part, f.item_index, f.reason)
        for f in AnswerChecker(selection).check(answer, evidence).failures
    ]


# --- normalise_quote and quotes -------------------------------------------------------------


def test_normalise_quote_ignores_spacing_and_quotation_mark_style() -> None:
    assert normalise_quote("  the \u201cCompany\u2019s\u201d\u00a0 net\n sales \u2014 grew ") == (
        'the "Company\'s" net sales - grew'
    )
    assert normalise_quote("Net Sales") != normalise_quote("net sales")


def test_a_quote_must_be_word_for_word(evidence: EvidenceRecord) -> None:
    good = AgentQuote(text="driven by higher net  sales of Services", evidence_id=P25, topic="t")
    changed = AgentQuote(text="driven by strong net sales of Services", evidence_id=P25, topic="t")
    short = AgentQuote(text="Services", evidence_id=P25, topic="t")
    cut = AgentQuote(text="Total net sales ... Services", evidence_id=P25, topic="t")
    wrong_id = AgentQuote(text="driven by higher net sales", evidence_id=REV25, topic="t")
    answer = AgentAnswer(scope="answered", quotes=[good, changed, short, cut, wrong_id])
    assert _reasons(answer, evidence) == [
        ("quotes", 1, "quote_not_found"),
        ("quotes", 2, "quote_not_found"),
        ("quotes", 3, "quote_not_found"),
        ("quotes", 4, "no_valid_citation"),
    ]


def test_curly_quotes_in_the_passage_match_straight_quotes(evidence: EvidenceRecord) -> None:
    quote = AgentQuote(text='to "$414.5 billion," driven by', evidence_id=P25, topic="t")
    assert _reasons(AgentAnswer(scope="answered", quotes=[quote]), evidence) == []


# --- numbers -------------------------------------------------------------------------------


def test_find_numbers_reads_currency_scale_and_percent() -> None:
    found = find_numbers("Sales rose 6.0% to $414.5 billion, or 23,495 million, EPS $6.75.")
    assert [(n.raw, n.decimals, n.is_percent, n.is_currency) for n in found] == [
        ("6.0", 1, True, False),
        ("414.5", 1, False, True),
        ("23,495", 0, False, False),
        ("6.75", 2, False, True),
    ]
    assert found[1].value == D("414500000000")


def test_find_numbers_skips_years_labels_ids_and_form_names() -> None:
    text = (
        "In FY2025 and fiscal 2024, Item 7 and Note 12 of the Form 10-K, see "
        "AAPL-FY2025-I8N12-0004 and AAPL-FIG-REV-FY2024-R2025 and CALC-001."
    )
    assert find_numbers(text) == []


@pytest.mark.parametrize(
    ("shown", "exact", "ok"),
    [
        ("$391.0 billion", "391035000000", True),
        ("$391 billion", "391035000000", True),
        ("$391.1 billion", "391035000000", False),
        ("6.0%", "6.0084", True),
        ("6.01%", "6.0084", True),
        ("6.1%", "6.0084", False),
        ("$6.75", "6.75", True),
        ("2.5%", "-2.46", True),
        ("391,035 million", "391035000000", True),
    ],
)
def test_number_matches_uses_the_precision_shown(shown: str, exact: str, ok: bool) -> None:
    assert number_matches(shown, D(exact)) is ok


def test_number_matches_needs_exactly_one_number() -> None:
    assert not number_matches("no number", D(1))
    assert not number_matches("1 and 2", D(1))


# --- sentences ------------------------------------------------------------------------------


def test_supported_sentences_pass(evidence: EvidenceRecord) -> None:
    answer = AgentAnswer(
        scope="answered",
        answer=[
            _s("Revenue grew 6.0% from FY2024 to FY2025.", "CALC-001"),
            _s("Revenue reached $414.5 billion in FY2025.", REV25),
            _s("The increase was $23.5 billion.", "CALC-002"),
            _s("The company credits higher Services and iPhone sales.", P25),
            _s('The company says growth was "driven by higher net sales".', P25),
        ],
    )
    assert _reasons(answer, evidence) == []
    short = AgentAnswer(
        scope="answered", answer=[_s("Sales grew 6% according to the report.", P25)]
    )
    assert _reasons(short, evidence) == []


def test_sentence_failures_have_one_reason_each(evidence: EvidenceRecord) -> None:
    answer = AgentAnswer(
        scope="answered",
        answer=[
            _s("Revenue grew strongly.", "AAPL-FY2025-ITEM1-0009"),
            _s("Revenue grew 6.5%.", "CALC-001"),
            _s("Revenue reached $420.0 billion.", REV25),
            _s('Growth was "driven by strong demand".', P25),
            _s("Revenue grew 6.0%.", REV25),
        ],
    )
    assert _reasons(answer, evidence) == [
        ("answer", 0, "no_valid_citation"),
        ("answer", 1, "unsupported_number"),
        ("answer", 2, "unsupported_number"),
        ("answer", 3, "quote_not_found"),
        ("answer", 4, "unsupported_number"),
    ]


def test_one_unknown_citation_fails_the_sentence(evidence: EvidenceRecord) -> None:
    answer = AgentAnswer(scope="answered", answer=[_s("Revenue grew.", REV25, "CALC-099")])
    assert _reasons(answer, evidence) == [("answer", 0, "no_valid_citation")]


# --- figures --------------------------------------------------------------------------------


def test_figure_rows_need_evidence(evidence: EvidenceRecord) -> None:
    answer = AgentAnswer(
        scope="answered",
        figures=[
            AgentFigure(label="Revenue", source_id=REV25),
            AgentFigure(label="Growth", source_id="CALC-001"),
            AgentFigure(label="Sales", source_id=P25, quoted_text="$23.5 billion"),
            AgentFigure(label="Made up", source_id="AAPL-FIG-REV-FY2023-R2024"),
            AgentFigure(label="Not in text", source_id=P25, quoted_text="$99.9 billion"),
            AgentFigure(label="No number", source_id=P25, quoted_text="Services"),
            AgentFigure(label="No text", source_id=P25),
        ],
    )
    assert _reasons(answer, evidence) == [
        ("figures", 3, "unsupported_figure"),
        ("figures", 4, "unsupported_figure"),
        ("figures", 5, "unsupported_figure"),
        ("figures", 6, "unsupported_figure"),
    ]


def test_figure_rows_are_built_from_the_evidence(evidence: EvidenceRecord) -> None:
    answer = AgentAnswer(
        scope="answered",
        answer=[_s("Revenue reached $414.5 billion.", REV25)],
        figures=[
            AgentFigure(label="Revenue", source_id=REV25),
            AgentFigure(label="Revenue growth", source_id="CALC-001"),
            AgentFigure(label="Increase", source_id="CALC-002"),
            AgentFigure(label="Increase as quoted", source_id=P25, quoted_text="$23.5 billion"),
        ],
    )
    checker = AnswerChecker(BOTH)
    shown, removed = checker.build_checked_answer(
        answer, checker.check(answer, evidence), evidence, limit_reached=False
    )
    assert removed == []
    rows = [(r.label, r.fiscal_year, r.display_value, r.unit, r.quoted) for r in shown.figures]
    assert rows == [
        ("Revenue", 2025, "$414.5 billion", "USD", False),
        ("Revenue growth", 2025, "6.0%", "%", False),
        ("Increase", 2025, "$23.5 billion", "USD", False),
        ("Increase as quoted", 2025, "$23.5 billion", "", True),
    ]
    assert shown.figures[1].formula == "percent_change = (b - a) / a x 100"


def test_a_calculation_on_a_quoted_figure_is_labelled(evidence: EvidenceRecord) -> None:
    evidence.add_calculation(
        Calculation("CALC-003", "sum", [D("23.5"), D(1)], [P25, P25], D("24.5"), "f", True, 2025)
    )
    answer = AgentAnswer(scope="answered", figures=[AgentFigure(label="x", source_id="CALC-003")])
    checker = AnswerChecker(BOTH)
    shown, _ = checker.build_checked_answer(
        answer, checker.check(answer, evidence), evidence, False
    )
    assert shown.figures[0].based_on_quoted
    assert shown.figures[0].display_value == "24.50"


# --- comparison -----------------------------------------------------------------------------


def _row(*cells: AgentComparisonCell, aspect: str = "sales drivers") -> AgentComparisonRow:
    return AgentComparisonRow(aspect=aspect, status="changed", cells=list(cells))


def test_a_comparison_cell_may_only_cite_its_own_year(evidence: EvidenceRecord) -> None:
    row = _row(
        AgentComparisonCell(fiscal_year=2024, sentences=[_s("Growth came from Services.", P24)]),
        AgentComparisonCell(fiscal_year=2025, sentences=[_s("Growth came from iPhone.", P24)]),
        AgentComparisonCell(fiscal_year=2023, sentences=[_s("Older year.", P24)]),
    )
    answer = AgentAnswer(scope="answered", comparison=[row])
    assert _reasons(answer, evidence) == [
        ("comparison", 1, "wrong_year"),
        ("comparison", 2, "wrong_year"),
    ]


def test_a_multi_year_calculation_may_be_cited_in_any_cell(evidence: EvidenceRecord) -> None:
    row = _row(AgentComparisonCell(fiscal_year=2025, sentences=[_s("Up 6.0%.", "CALC-001")]))
    assert _reasons(AgentAnswer(scope="answered", comparison=[row]), evidence) == []


def test_empty_cells_get_a_gap_line_and_empty_rows_are_dropped(evidence: EvidenceRecord) -> None:
    kept = _row(
        AgentComparisonCell(fiscal_year=2025, sentences=[_s("Growth came from iPhone.", P25)]),
    )
    lost = _row(
        AgentComparisonCell(fiscal_year=2024, sentences=[_s("Made up.", "CALC-099")]),
        aspect="supply chain risk",
    )
    answer = AgentAnswer(
        scope="answered", answer=[_s("Sales grew 6%.", P25)], comparison=[kept, lost]
    )
    checker = AnswerChecker(BOTH)
    shown, removed = checker.build_checked_answer(
        answer, checker.check(answer, evidence), evidence, False
    )
    assert len(shown.comparison) == 1
    assert shown.comparison[0].cells[2024] == []
    assert [s.text for s in shown.comparison[0].cells[2025]] == ["Growth came from iPhone."]
    assert [g.text for g in shown.gaps] == [
        "No supported statement on sales drivers for FY2024.",
        "No supported statement on revenue growth.",
        "No supported statement on supply chain risk.",
    ]
    assert [r.text for r in removed] == ["Made up."]


def test_comparison_rows_are_dropped_for_a_single_year(evidence: EvidenceRecord) -> None:
    row = _row(
        AgentComparisonCell(fiscal_year=2025, sentences=[_s("Growth came from iPhone.", P25)])
    )
    answer = AgentAnswer(scope="answered", answer=[_s("Sales grew 6%.", P25)], comparison=[row])
    checker = AnswerChecker(Selection("AAPL", [2025]))
    shown, removed = checker.build_checked_answer(
        answer, checker.check(answer, evidence), evidence, False
    )
    assert shown.comparison == []
    assert [r.reason for r in removed] == ["not_a_comparison"]
    assert shown.gaps == []


# --- gap lines and building the answer ------------------------------------------------------


@pytest.mark.parametrize(
    ("topic", "line"),
    [
        (
            "the cause of the margin change.",
            "No supported statement on the cause of the margin change.",
        ),
        ("  revenue   growth ", "No supported statement on revenue growth."),
        ("growth of 6%", FALLBACK_GAP),
        ('the "record" quarter', FALLBACK_GAP),
        ("", FALLBACK_GAP),
    ],
)
def test_gap_lines_are_neutral(topic: str, line: str) -> None:
    assert gap_line(topic) == line


def test_long_topics_are_cut_at_a_word_end() -> None:
    line = gap_line("word " * 40)
    assert len(line) <= len("No supported statement on .") + 80
    assert line.endswith("word.")


def test_removed_text_never_reaches_the_shown_answer(evidence: EvidenceRecord) -> None:
    answer = AgentAnswer(
        scope="answered",
        answer=[
            _s("Revenue grew 6.0%.", "CALC-001"),
            _s("Revenue will double next year.", "CALC-099", topic="the revenue outlook"),
        ],
        quotes=[AgentQuote(text="invented words here", evidence_id=P25, topic="management's view")],
        figures=[AgentFigure(label="Profit", source_id="CALC-050")],
        not_found=[AgentGap(topic="the revenue outlook")],
        suggestions=["What drove Services growth?", "Why 6%?"],
    )
    checker = AnswerChecker(BOTH)
    result = checker.check(answer, evidence)
    shown, removed = checker.build_checked_answer(answer, result, evidence, False, attempt=2)
    assert [s.text for s in shown.sentences] == ["Revenue grew 6.0%."]
    assert shown.quotes == [] and shown.figures == []
    assert [g.text for g in shown.gaps] == [
        "No supported statement on the revenue outlook.",
        "No supported statement on Profit.",
        "No supported statement on management's view.",
    ]
    assert shown.suggestions == ["What drove Services growth?"]
    assert {r.attempt for r in removed} == {2}
    assert "Revenue will double next year." in [r.text for r in removed]
    assert "double" not in repr(shown)
    assert shown.notes == []


def test_an_answer_that_loses_every_sentence_says_so(evidence: EvidenceRecord) -> None:
    answer = AgentAnswer(scope="answered", answer=[_s("Made up.", "CALC-099")])
    checker = AnswerChecker(BOTH)
    shown, _ = checker.build_checked_answer(answer, checker.check(answer, evidence), evidence, True)
    assert shown.sentences == []
    assert shown.notes == [NOTE_NO_ANSWER, NOTE_LIMIT]


@pytest.mark.parametrize(
    ("scope", "note"),
    [("outside_reports", NOTE_OUTSIDE), ("other_company", "The selection covers AAPL only.")],
)
def test_out_of_scope_answers_keep_only_gaps_and_suggestions(
    evidence: EvidenceRecord, scope: str, note: str
) -> None:
    answer = AgentAnswer(
        scope=scope,  # type: ignore[arg-type]
        answer=[_s("Buy the stock, it will reach $300.", REV25)],
        figures=[AgentFigure(label="Revenue", source_id=REV25)],
        not_found=[AgentGap(topic="a price target")],
        suggestions=["What risks does the company list?"],
    )
    checker = AnswerChecker(BOTH)
    result = checker.check(answer, evidence)
    assert result.passed
    shown, removed = checker.build_checked_answer(answer, result, evidence, False)
    assert shown.sentences == [] and shown.figures == []
    assert shown.scope == scope
    assert shown.notes == [note]
    assert [g.text for g in shown.gaps] == ["No supported statement on a price target."]
    assert {r.reason for r in removed} == {"outside_scope"}


def test_quotes_keep_the_year_of_their_passage(evidence: EvidenceRecord) -> None:
    answer = AgentAnswer(
        scope="answered",
        answer=[_s("Sales grew 2% in FY2024.", P24)],
        quotes=[AgentQuote(text='"driven by Services."', evidence_id=P24, topic="t")],
    )
    checker = AnswerChecker(BOTH)
    shown, _ = checker.build_checked_answer(
        answer, checker.check(answer, evidence), evidence, False
    )
    assert [(q.text, q.fiscal_year) for q in shown.quotes] == [("driven by Services.", 2024)]
