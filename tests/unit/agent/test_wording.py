"""Plain wording for topics and suggestions, change request UC-7 (UT-W1 to UT-W3)."""

from __future__ import annotations

import pytest

from reporttrace.agent.answer_schema import (
    AgentComparisonCell,
    AgentComparisonRow,
    AgentGap,
    AgentQuote,
)
from reporttrace.agent.checking import FALLBACK_GAP, gap_line
from reporttrace.agent.wording import plain_text, plain_wording, year_words
from reporttrace.domain import Selection
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.question_service import sentence

ONE = Selection("ACME", (2025,))
THREE = Selection("ACME", (2023, 2024, 2025))


# UT-W1 ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "plain"),
    [
        ("total revenues in FY2025", "total revenues in the selected fiscal year"),
        ("total revenues in fiscal year 2025", "total revenues in the selected fiscal year"),
        ("the fiscal 2025 dividend", "the selected fiscal year dividend"),
        ("net income of 2024", "net income of the previous fiscal year"),
        ("the FY 2025 report", "the selected fiscal year report"),
        ("revenue in 2019", "revenue in another fiscal year"),
        ('the meaning of "net sales"', "the meaning of net sales"),
        ("the “services” segment", "the services segment"),
        ("risks in the 10-K", "risks in the annual report"),
        (
            "What does the Form 10-K say about FY2025?",
            "What does the annual report say about the selected fiscal year?",
        ),
        # nothing to change: the same text comes back
        ("total revenues", "total revenues"),
        ("the cause of the margin change", "the cause of the margin change"),
    ],
)
def test_a_year_and_quotation_marks_are_written_in_plain_words(text: str, plain: str) -> None:
    assert plain_text(text, ONE) == plain


def test_the_words_for_a_year_follow_the_selection() -> None:
    assert [year_words(year, THREE) for year in (2025, 2024, 2023, 2022, 2021)] == [
        "the latest selected fiscal year",
        "the middle selected fiscal year",
        "the earliest selected fiscal year",
        "the previous fiscal year",
        "another fiscal year",
    ]
    assert plain_text("the change from FY2023 to FY2025", THREE) == (
        "the change from the earliest selected fiscal year to the latest selected fiscal year"
    )


# UT-W2 ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "revenue of $5 billion",  # an amount is a claim: the answer check decides
        "the 2,025 stores",
        "growth of 7.5%",
        "Item 8, Note 12",
        "AAPL-FY2025-ITEM7-0003",  # an ID keeps its year
        "the range 2024-2025",
    ],
)
def test_other_numbers_are_left_to_the_answer_check(text: str) -> None:
    plain = plain_text(text, ONE)
    assert plain == text
    # the answer check of U2 still shows nothing of it
    assert gap_line(plain) == FALLBACK_GAP


def test_a_plain_topic_gives_a_gap_line_that_names_what_is_missing() -> None:
    assert gap_line("total revenues in FY2025") == FALLBACK_GAP
    assert gap_line(plain_text("total revenues in FY2025", ONE)) == (
        "No supported statement on total revenues in the selected fiscal year."
    )


# UT-W3 ---------------------------------------------------------------------------------


def test_only_topics_and_suggestions_of_an_answer_are_rewritten() -> None:
    stated = sentence("Revenue was $4.9 billion in FY2025.", "F-1", topic="revenue in FY2025")
    answer = make_answer(
        answer=[stated],
        figures=[make_figure("Revenue, FY2025", "F-1")],
        quotes=[AgentQuote(text="net sales rose in 2025", evidence_id="P-1", topic="sales 2025")],
        comparison=[
            AgentComparisonRow(
                aspect="revenue in 2025",
                status="changed",
                cells=[AgentComparisonCell(fiscal_year=2025, sentences=[stated])],
            )
        ],
        not_found=[AgentGap(topic='the "dividend" of FY2024')],
        suggestions=["How did revenue change in FY2025?", "What are the risks?"],
    )
    plain = plain_wording(answer, ONE)

    assert plain.answer[0].topic == "revenue in the selected fiscal year"
    assert plain.quotes[0].topic == "sales the selected fiscal year"
    assert plain.comparison[0].cells[0].sentences[0].topic == "revenue in the selected fiscal year"
    assert plain.not_found[0].topic == "the dividend of the previous fiscal year"
    assert plain.suggestions == [
        "How did revenue change in the selected fiscal year?",
        "What are the risks?",
    ]
    # what states something is not touched: sentences, figures, quotes, and the aspect
    assert plain.answer[0].text == stated.text and plain.answer[0].citations == ["F-1"]
    assert plain.figures == answer.figures
    assert plain.quotes[0].text == "net sales rose in 2025"
    assert plain.comparison[0].aspect == "revenue in 2025"
    assert plain.comparison[0].cells[0].sentences[0].text == stated.text
    # the answer of the model is not changed, and a plain answer comes back as it is
    assert answer.suggestions[0] == "How did revenue change in FY2025?"
    assert plain_wording(plain, ONE) is plain
