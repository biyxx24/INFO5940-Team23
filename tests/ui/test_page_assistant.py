"""Page tests of the assistant: PT-10 to PT-25, PT-46, and PT-47.

A question goes from the real page to the real app and the real question service; only the
chat model is scripted. Where a test needs an answer that no script of the model gives (an
unknown status, a mark that was not found), the turn is put into the session state as the
page stores it from a final line, and its sources are still read from the real library.
"""

from __future__ import annotations

import html
import re
from typing import Any

import pytest

from reporttrace.agent.answer_schema import AgentComparisonCell, AgentComparisonRow, AgentGap
from reporttrace.api.schemas import AnswerEventSchema, ErrorEventSchema, StepEventSchema
from reporttrace.ui import state as transitions
from reporttrace.ui import texts, theme, views
from reporttrace.ui.client import BackendClient
from reporttrace.ui.state import DocumentRef, Note, Turn
from tests.fakes import page as p
from tests.fakes.answers import make_answer
from tests.fakes.question_service import REV24, REV25, SUPPORTED, lookup, read, sentence
from tests.fakes.recording_model import answer_message, tool_calls
from tests.ui.support import (
    CALCULATION,
    CITE_CALCULATION,
    CITE_PASSAGE,
    CITE_QUOTE,
    ITEM7_24,
    ITEM7_25,
    QUARTZ,
    REPORTS,
    REV_24_IN_25,
    Asked,
    Backends,
    answered_turn,
    area,
    ask,
    boxes,
    cells,
    cite_keys,
    click,
    expanders,
    keyed,
    keys,
    messages,
    nodes,
    page_on,
    parts,
    plain,
    revenue_script,
    rich_script,
    shown,
    state_of,
    table_rows,
    tick,
    untick,
    walk,
    with_class,
)

COMPANY = "Sample Company Inc."
BASED_ON_2025 = f"Based on {COMPANY} (AAPL), FY2025"
FIGURE_HEAD = [
    [texts.COL_FIGURE],
    [texts.COL_YEAR],
    [texts.COL_VALUE],
    [texts.COL_UNIT],
    [texts.COL_SOURCE],
    [texts.COL_NOTE],
]
FORMULA = "percent_of = FY2025 Net income 101050000000 / FY2025 Revenue 414530000000 x 100"
QUOTE = "The following discussion should be read"
GAP = "No supported statement on the dividend policy."
OUTSIDE_SCRIPT = answer_message(
    make_answer(
        "outside_reports",
        not_found=[AgentGap(topic="the share price")],
        suggestions=[
            "What drove revenue in this fiscal year?",
            "Which risks does the report name?",
        ],
    )
)
OTHER_COMPANY_SCRIPT = answer_message(
    make_answer(
        "other_company",
        suggestions=["To ask about another company, change the selection."],
    )
)


def _final(client: Any) -> Any:
    """The final line of the newest stream that the page read."""
    final = client.events[-1]
    assert isinstance(final, AnswerEventSchema | ErrorEventSchema)
    return final


def _step_lines(steps: Any) -> list[str]:
    return [f"{step.index}. {step.description}" for step in steps]


def _seeded(backends: Backends, turn: Turn, **seed: Any) -> tuple[Any, Any, Any]:
    """The page on the sample library with one stored turn and its selection ticked."""
    assert turn.selection is not None
    kit = backends.sample()
    at, client = page_on(
        kit,
        turns=(turn,),
        selected_ticker=turn.selection.ticker,
        selected_years=tuple(turn.selection.fiscal_years),
        **seed,
    )
    assert not at.exception
    return kit, at, client


# --- PT-10, PT-11 ---------------------------------------------------------------------------


def test_pt_10_an_answer_shows_the_four_parts_in_order_with_their_headings(
    backends: Backends,
) -> None:
    """PT-10 (BR-U4-73): "Answer", "Figures", "What the company says", "Not found in the
    reports", in this order, each with its content (state 6)."""
    turn = answered_turn(
        p.answer(
            sentences=[
                p.sentence("Revenue was $414.5 billion in FY2025.", REV25),
                p.sentence("Total net sales increased 6% in FY2025.", ITEM7_25),
            ],
            figures=[p.figure_row("Revenue", 2025, "$414.5 billion", REV25, source_report=2025)],
            quotes=[p.quote(QUOTE, ITEM7_25, 2025)],
            gaps=[GAP],
        ),
        p.sources(
            [p.figure_item(REV25), p.passage_item(ITEM7_25)],
            quote_marks=[p.quote_mark(0, len(QUOTE))],
            figure_marks=[p.figure_mark()],
        ),
        question="What was revenue?",
    )
    _kit, at, _client = _seeded(backends, turn)

    question, reply = messages(at)
    assert shown(question) == ["What was revenue?"]
    found = parts(reply)
    assert list(found) == [
        "",
        texts.PART_ANSWER,
        texts.PART_FIGURES,
        texts.PART_QUOTES,
        texts.PART_GAPS,
    ]
    assert list(found)[1:] == [
        "Answer",
        "Figures",
        "What the company says",
        "Not found in the reports",
    ]
    assert found[""] == [BASED_ON_2025, "1. Step number 1", "2. Step number 2"]
    assert found[texts.PART_ANSWER] == [
        "Revenue was $414.5 billion in FY2025.",
        "Total net sales increased 6% in FY2025.",
    ]
    assert found[texts.PART_FIGURES] == [
        *(name for (name,) in FIGURE_HEAD),
        "Revenue",
        "FY2025",
        "$414.5 billion",
        "USD",
    ]
    assert found[texts.PART_QUOTES] == [f'"{QUOTE}"']
    assert found[texts.PART_GAPS] == [GAP]
    assert with_class(reply, "rt-eyebrow") == list(found)[1:]
    assert at.session_state["page_state"] == transitions.STATE_ANSWER


def test_pt_10_an_answer_of_the_backend_is_drawn_in_the_same_order(backends: Backends) -> None:
    """PT-10 (BR-U4-73): the same four headings in the same order for an answer that the
    real question service checked, with the sentences and the quote of the answer line."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, "How much of revenue was net income?")

    assert not at.exception
    answer = _final(client).answer
    _question, reply = messages(at)
    found = parts(reply)
    assert list(found)[1:] == [
        texts.PART_ANSWER,
        texts.PART_FIGURES,
        texts.PART_QUOTES,
        texts.PART_GAPS,
    ]
    assert found[texts.PART_ANSWER] == [sentence.text for sentence in answer.sentences]
    assert len(answer.sentences) == 3 and len(answer.figures) == 3
    assert found[texts.PART_QUOTES] == [f'"{quote.text}"' for quote in answer.quotes]
    assert found[texts.PART_GAPS] == [texts.EMPTY_GAPS]
    assert len(kit.model.calls) == 4


def test_pt_11_a_part_without_content_is_still_shown_and_says_so(backends: Backends) -> None:
    """PT-11 (BR-U4-73): each of the four headings stands also over an empty part, with the
    sentence of that part; the last part says "Nothing is missing."."""
    _kit, at, _client = _seeded(backends, answered_turn(p.answer(), steps=0))

    _question, reply = messages(at)
    assert parts(reply) == {
        "": [BASED_ON_2025],
        texts.PART_ANSWER: [texts.EMPTY_ANSWER],
        texts.PART_FIGURES: [texts.EMPTY_FIGURES],
        texts.PART_QUOTES: [texts.EMPTY_QUOTES],
        texts.PART_GAPS: [texts.EMPTY_GAPS],
    }
    assert texts.EMPTY_GAPS == "Nothing is missing."
    assert expanders(reply, texts.STEPS_TITLE.format(count=0))
    assert not cite_keys(at) and not table_rows(reply, 6)


def test_pt_11_the_empty_parts_of_an_answer_of_the_backend_say_so(backends: Backends) -> None:
    """PT-11 (BR-U4-73): an answer with a sentence and a figure and nothing else: the two
    other parts are drawn and say that they are empty."""
    kit = backends.sample(revenue_script())
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, "What was revenue?")

    assert not at.exception
    answer = _final(client).answer
    assert not answer.quotes and not answer.gaps and answer.sentences and answer.figures
    found = parts(messages(at)[1])
    assert found[texts.PART_ANSWER] == ["Revenue was $414.5 billion in FY2025."]
    assert found[texts.PART_QUOTES] == [texts.EMPTY_QUOTES]
    assert found[texts.PART_GAPS] == [texts.EMPTY_GAPS]
    assert texts.EMPTY_FIGURES not in found[texts.PART_FIGURES]


# --- PT-12 ----------------------------------------------------------------------------------

FIGURE_ROWS = [
    (p.figure_row("Revenue", 2025, "$414.5 billion", REV25, source_report=2025), "FY2025", []),
    (
        p.figure_row("Revenue", 2024, "$391,035.00 million", REV_24_IN_25, source_report=2025),
        "FY2024",
        ["from the FY2025 report"],
    ),
    (
        p.figure_row("Net income share", 2025, "24.40%", CALCULATION, unit="%", formula=FORMULA),
        "FY2025",
        [FORMULA],
    ),
    (
        p.figure_row(
            "Net sales change",
            2025,
            "increased 6% or $23.5 billion",
            ITEM7_25,
            unit="",
            quoted=True,
            source_report=2025,
        ),
        "FY2025",
        ["quoted from the report"],
    ),
    (
        p.figure_row(
            "Share of the change",
            2025,
            " 007.5000 ",
            "CALC-002",
            unit="ratio",
            formula="ratio = 23.5 / 412.0",
            based_on_quoted=True,
        ),
        "FY2025",
        ["based on a quoted figure", "ratio = 23.5 / 412.0"],
    ),
]


def test_pt_12_the_figures_table_shows_each_value_as_sent_and_names_what_it_is(
    backends: Backends,
) -> None:
    """PT-12 (BR-U4-60, BR-U4-74): the columns Figure, Fiscal year, Value, Unit, Source,
    Note; each value is the ``display_value`` character for character; the note names the
    report that filed a value of another year, shows a formula, and marks a quoted figure
    and a result that is based on one."""
    rows = [row for row, _year, _notes in FIGURE_ROWS]
    turn = answered_turn(
        p.answer(figures=rows),
        p.sources(
            [
                p.figure_item(REV25),
                p.figure_item(REV_24_IN_25),
                p.calculation_item(CALCULATION),
                p.passage_item(ITEM7_25),
                p.calculation_item("CALC-002", label="ratio"),
            ],
            figure_marks=[p.figure_mark() for _row in rows],
        ),
    )
    _kit, at, _client = _seeded(backends, turn)

    reply = messages(at)[1]
    head, *drawn_rows = table_rows(reply, 6)
    assert cells(head) == FIGURE_HEAD
    assert (texts.COL_FIGURE, texts.COL_YEAR, texts.COL_VALUE) == ("Figure", "Fiscal year", "Value")
    assert (texts.COL_UNIT, texts.COL_SOURCE, texts.COL_NOTE) == ("Unit", "Source", "Note")
    assert len(drawn_rows) == len(FIGURE_ROWS)
    for number, (drawn_row, (row, year, notes)) in enumerate(
        zip(drawn_rows, FIGURE_ROWS, strict=True)
    ):
        label, fiscal_year, value, unit, source, note = drawn_row
        assert shown(label) == [row.label]
        assert shown(fiscal_year) == [year]
        # The value is the string of the answer, with every character and every space.
        (value_markup,) = (item.body for item in value.html)
        assert value_markup == f'<div class="rt-number">{html.escape(row.display_value)}</div>'
        assert shown(value) == [row.display_value]
        assert shown(unit) == [row.unit]
        assert [button.key for button in source.button] == [f"cite-0-f{number}-0"]
        assert shown(source) == []
        assert shown(note) == notes
    # No other number stands in the answer: nothing was computed from the values.
    assert with_class(reply, "rt-number") == [row.display_value for row in rows]
    assert (texts.NOTE_QUOTED, texts.NOTE_BASED_ON_QUOTED) == (
        "quoted from the report",
        "based on a quoted figure",
    )


def test_pt_12_the_values_of_an_answer_of_the_backend_are_shown_as_the_line_gave_them(
    backends: Backends,
) -> None:
    """PT-12 (BR-U4-60, BR-U4-74): for a filed figure, a calculation, and a quoted figure
    that the real backend checked, the page shows the label, the value, the unit, and the
    note of the answer line."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, "How much of revenue was net income?")

    assert not at.exception
    figures = _final(client).answer.figures
    _head, *drawn_rows = table_rows(messages(at)[1], 6)
    assert [cells(row)[0] for row in drawn_rows] == [[figure.label] for figure in figures]
    assert [cells(row)[2] for row in drawn_rows] == [[figure.display_value] for figure in figures]
    assert [figure.display_value for figure in figures] == [
        "$414.5 billion",
        "24.4%",
        "increased 6% or $23.5 billion",
    ]
    assert [cells(row)[3] for row in drawn_rows] == [["USD"], ["%"], [""]]
    calculated, quoted = figures[1], figures[2]
    assert calculated.formula and quoted.quoted
    assert [cells(row)[5] for row in drawn_rows] == [
        [],
        [calculated.formula],
        [texts.NOTE_QUOTED],
    ]


# --- PT-13 ----------------------------------------------------------------------------------


def _comparison_turn() -> Turn:
    """An answer for two years with every place that can hold a citation."""
    return answered_turn(
        p.answer(
            sentences=[
                p.sentence("Revenue rose between the two years.", REV24, REV25),
                p.sentence("Net sales increased in FY2025.", ITEM7_25),
            ],
            figures=[
                p.figure_row("Revenue", 2024, "$391.0 billion", REV24, source_report=2024),
                p.figure_row("Revenue", 2025, "$414.5 billion", REV25, source_report=2025),
                p.figure_row("Net income share", 2025, "24.4%", CALCULATION, unit="%"),
            ],
            quotes=[p.quote(QUOTE, ITEM7_24, 2024)],
            comparison=[
                p.comparison_row(
                    "Net sales",
                    "changed",
                    {
                        2024: [p.sentence("Net sales were lower in FY2024.", ITEM7_24)],
                        2025: [p.sentence("Net sales rose in FY2025.", ITEM7_25, REV25)],
                    },
                )
            ],
        ),
        p.sources(
            [
                p.figure_item(REV24),
                p.figure_item(REV25),
                p.passage_item(ITEM7_25),
                p.calculation_item(CALCULATION),
                p.passage_item(ITEM7_24),
            ],
            quote_marks=[p.quote_mark(0, len(QUOTE))],
            figure_marks=[p.figure_mark(), p.figure_mark(), p.figure_mark()],
        ),
        years=(2024, 2025),
    )


def test_pt_13_every_sentence_figure_row_quote_and_comparison_cell_has_its_citations(
    backends: Backends,
) -> None:
    """PT-13 (BR-U4-75): one control for each citation, in each of the four places; the
    citations of the turn are numbered by first appearance, one ID keeps one number, and
    the help text names the kind of the source and its fiscal year."""
    _kit, at, _client = _seeded(backends, _comparison_turn())

    labels = {key: at.button(key=key).label for key in cite_keys(at)}
    assert labels == {
        "cite-0-s0-0": "1 - FY2024",
        "cite-0-s0-1": "2 - FY2025",
        "cite-0-s1-0": "3 - FY2025",
        "cite-0-f0-0": "1 - FY2024",
        "cite-0-f1-0": "2 - FY2025",
        "cite-0-f2-0": "4",
        "cite-0-c0-2024-0-0": "5 - FY2024",
        "cite-0-c0-2025-0-0": "3 - FY2025",
        "cite-0-c0-2025-0-1": "2 - FY2025",
        "cite-0-q0-0": "5 - FY2024",
    }
    assert list(labels) == cite_keys(at)  # the order of the page: answer, figures, table, quotes
    helps = {key: plain(at.button(key=key).help) for key in labels}
    assert helps["cite-0-s0-0"] == "Filed figure, FY2024, Revenues"
    assert helps["cite-0-s0-1"] == "Filed figure, FY2025, Revenues"
    assert helps["cite-0-s1-0"] == "Passage, FY2025, Item 7"
    assert helps["cite-0-f2-0"] == "Calculation, percent_of"
    assert helps["cite-0-c0-2024-0-0"] == helps["cite-0-q0-0"] == "Passage, FY2024, Item 7"
    assert not any(at.button(key=key).disabled for key in labels)
    # Each control stands directly under its sentence, in its row, or under its quote.
    reply = messages(at)[1]
    order = [
        node.key if node.type == "button" else node.body
        for node in walk(reply)
        if node.type in ("button", "html")
    ]
    first = order.index('<div class="rt-text">Revenue rose between the two years.</div>')
    assert order[first + 1 : first + 3] == ["cite-0-s0-0", "cite-0-s0-1"]
    quote = order.index(f'<div class="rt-text">FY2024: &quot;{QUOTE}&quot;</div>')
    assert order[quote + 1] == "cite-0-q0-0"
    assert len(reply.button) == len(labels)


def test_pt_13_the_citations_of_an_answer_of_the_backend_are_all_drawn(
    backends: Backends,
) -> None:
    """PT-13 (BR-U4-75): as many controls as the answer line has citations; in a
    single-year answer the control shows the number alone."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, "How much of revenue was net income?")

    assert not at.exception
    answer = _final(client).answer
    expected = (
        sum(len(sentence.citations) for sentence in answer.sentences)
        + len(answer.figures)
        + len(answer.quotes)
    )
    assert expected == 7
    assert [at.button(key=key).label for key in cite_keys(at)] == [
        "1",
        "2",
        "3",
        "1",
        "2",
        "3",
        "3",
    ]
    assert cite_keys(at) == [
        "cite-0-s0-0",
        "cite-0-s1-0",
        "cite-0-s2-0",
        "cite-0-f0-0",
        "cite-0-f1-0",
        "cite-0-f2-0",
        "cite-0-q0-0",
    ]
    assert plain(at.button(key="cite-0-f2-0").help) == "Quoted from the report, FY2025, Item 7"
    assert plain(at.button(key="cite-0-s2-0").help) == "Passage, FY2025, Item 7"
    assert plain(at.button(key="cite-0-s1-0").help).startswith("Calculation, ")
    assert plain(at.button(key="cite-0-s0-0").help).startswith("Filed figure, FY2025, ")


# --- PT-14 ----------------------------------------------------------------------------------


def test_pt_14_notes_gaps_and_the_note_of_the_limit_are_shown_in_full(
    backends: Backends,
) -> None:
    """PT-14 (BR-U4-77): with a limit of one tool call the real service ends the search and
    writes its note; the page shows that note and the gap lines in the words of the answer
    line, and marks the step of the limit."""
    gaps = [AgentGap(topic="the drivers of gross margin"), AgentGap(topic="segment results")]
    kit = backends.sample_service(
        [
            tool_calls(lookup("revenue", 2025)),
            tool_calls(lookup("net_income", 2025)),
            answer_message(make_answer(answer=[SUPPORTED], not_found=gaps)),
        ],
        tool_call_limit=1,
    )
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, "What was revenue and net income?")

    assert not at.exception
    final = _final(client)
    assert isinstance(final, AnswerEventSchema) and final.limit_reached
    (limit_note,) = final.answer.notes
    assert "limit" in limit_note
    reply = messages(at)[1]
    assert with_class(reply, "rt-note") == [limit_note]
    found = parts(reply)
    assert found[texts.PART_GAPS] == [gap.text for gap in final.answer.gaps]
    assert found[texts.PART_GAPS] == [
        "No supported statement on the drivers of gross margin.",
        "No supported statement on segment results.",
    ]
    assert (
        f"{len(final.steps) - 1}. {final.steps[-2].description} [{texts.STEP_LIMIT}]" in found[""]
    )
    (turn,) = state_of(at).turns
    assert isinstance(turn, Turn) and turn.limit_reached


def test_pt_14_a_long_note_and_a_long_gap_are_not_cut(backends: Backends) -> None:
    """PT-14 (BR-U4-77): every character of a note and of a gap line, also of long ones
    with a line break, reaches the page."""
    note = "The figures of FY2024 were restated in the FY2025 report. " * 12 + "\nSee Note 3."
    gap = "No supported statement on " + ", ".join(f"topic number {n}" for n in range(60)) + "."
    second = "FY2025 has 53 weeks; FY2024 has 52."
    turn = answered_turn(p.answer(notes=[note, second], gaps=[gap, GAP]))
    _kit, at, _client = _seeded(backends, turn)

    reply = messages(at)[1]
    assert len(note) > 600 and len(gap) > 900
    assert with_class(reply, "rt-note") == [note, second]
    assert parts(reply)[texts.PART_GAPS] == [gap, GAP]


# --- PT-15, PT-16 ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("script", "scope", "label"),
    [
        (OUTSIDE_SCRIPT, "outside_reports", texts.SCOPE_OUTSIDE),
        (OTHER_COMPANY_SCRIPT, "other_company", texts.SCOPE_OTHER_COMPANY),
    ],
    ids=["outside the reports", "another company"],
)
def test_pt_15_state_8_shows_the_note_the_gaps_and_the_suggestions_and_nothing_else(
    backends: Backends, script: Any, scope: str, label: str
) -> None:
    """PT-15 (BR-U4-78): for an answer whose scope is outside the reports the page shows
    the small label of the scope, the note, the gap list, and the suggestions of the answer
    line. The four headings are drawn and say that their parts are empty. Nothing else
    stands in the turn: the page writes no explanation of its own."""
    kit = backends.sample([script])
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, "Should I buy this stock now?")

    assert not at.exception
    final = _final(client)
    answer = final.answer
    assert answer.scope == scope and answer.notes and answer.suggestions
    assert not (answer.sentences or answer.figures or answer.quotes)
    assert at.session_state["page_state"] == transitions.STATE_NO_EVIDENCE
    _question, reply = messages(at)
    gaps = [gap.text for gap in answer.gaps]
    assert shown(reply) == [
        BASED_ON_2025,
        *_step_lines(final.steps),
        label,
        *answer.notes,
        texts.PART_ANSWER,
        texts.EMPTY_ANSWER,
        texts.PART_FIGURES,
        texts.EMPTY_FIGURES,
        texts.PART_QUOTES,
        texts.EMPTY_QUOTES,
        texts.PART_GAPS,
        *(gaps or [texts.EMPTY_GAPS]),
        texts.SUGGESTIONS,
    ]
    assert with_class(reply, "rt-label") == [label]
    assert [plain(button.label) for button in reply.button] == answer.suggestions
    assert [button.key for button in reply.button] == [
        f"suggest-0-{number}" for number in range(len(answer.suggestions))
    ]
    assert not cite_keys(at) and not at.error and not at.warning
    assert not at.chat_input(key="question").disabled


def test_pt_16_a_click_on_a_suggested_question_sends_it_as_the_next_question(
    backends: Backends,
) -> None:
    """PT-16 (BR-U4-78): the suggestion is the next question, in the same conversation,
    and its answer is drawn as a second turn."""
    kit = backends.sample([OUTSIDE_SCRIPT, *revenue_script()])
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "Should I buy this stock now?")
    first = _final(client)
    suggestion = first.answer.suggestions[0]
    assert plain(at.button(key="suggest-0-0").label) == suggestion
    assert len(kit.model.calls) == 1

    click(at, "suggest-0-0")

    assert not at.exception
    assert [asked.question for asked in client.asked] == [
        "Should I buy this stock now?",
        suggestion,
    ]
    assert client.asked[1].conversation_id == first.conversation_id
    assert client.asked[1].fiscal_years == (2025,)
    assert len(kit.model.calls) == 3
    state = state_of(at)
    assert [turn.question for turn in state.turns if isinstance(turn, Turn)] == [
        "Should I buy this stock now?",
        suggestion,
    ]
    assert not state.busy and state.conversation_id == first.conversation_id
    _q1, _a1, second_question, second_reply = messages(at)
    assert shown(second_question) == [suggestion]
    assert parts(second_reply)[texts.PART_ANSWER] == ["Revenue was $414.5 billion in FY2025."]
    assert at.session_state["page_state"] == transitions.STATE_ANSWER


# --- PT-17, PT-18 ---------------------------------------------------------------------------


def test_pt_17_the_steps_stay_with_their_answer_after_a_second_question(
    backends: Backends,
) -> None:
    """PT-17 (BR-U4-82): the steps of each turn, in order, with its answer, in an area that
    is closed after the answer; they are still there when a second question was answered."""
    kit = backends.sample()
    kit.model.items.extend([*rich_script(kit), *revenue_script()])
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, "How much of revenue was net income?")
    first = _final(client)
    first_lines = _step_lines(first.steps)
    assert [step.kind for step in first.steps] == [
        "read_section",
        "figure_lookup",
        "figure_lookup",
        "calculation",
        "answer_check",
    ]
    (steps,) = expanders(messages(at)[1], texts.STEPS_TITLE.format(count=5))
    assert shown(steps) == first_lines and not steps.proto.expanded

    ask(at, "What was revenue?")

    assert not at.exception
    second = _final(client)
    _q1, first_reply, _q2, second_reply = messages(at)
    (kept,) = expanders(first_reply, "Research steps (5)")
    assert shown(kept) == first_lines
    (newer,) = expanders(second_reply, "Research steps (2)")
    assert shown(newer) == _step_lines(second.steps)
    assert [step.index for step in second.steps] == [1, 2]
    assert not kept.proto.expanded and not newer.proto.expanded
    # The steps stand in the same message as the answer that they led to.
    assert parts(first_reply)[texts.PART_ANSWER][0] == "Revenue was $414.5 billion in FY2025."
    assert [len(turn.steps) for turn in state_of(at).turns if isinstance(turn, Turn)] == [5, 2]


def test_pt_18_a_turn_drawn_from_the_final_line_alone_shows_all_its_steps(
    backends: Backends,
) -> None:
    """PT-18 (BR-U4-22, BR-U4-83): the step lines of a real stream are held back, and only
    its final line reaches the page; the turn still shows every step, because the final
    line carries them."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    stream = list(
        BackendClient(http=kit.client).ask("How much of revenue was net income?", "AAPL", (2025,))
    )
    *step_lines, final = stream
    assert len(step_lines) == 5 and isinstance(final, AnswerEventSchema)
    assert [line.step for line in step_lines] == final.steps
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    client.prepared = [final]

    ask(at, "How much of revenue was net income?")

    assert not at.exception
    assert client.events == [final] and client.trace == ["final line"]
    (turn,) = state_of(at).turns
    assert isinstance(turn, Turn) and list(turn.steps) == final.steps
    (steps,) = expanders(messages(at)[1], "Research steps (5)")
    assert shown(steps) == _step_lines(line.step for line in step_lines)
    assert len(kit.model.calls) == 4  # the one question that produced the stream


# --- PT-19, PT-20 ---------------------------------------------------------------------------


def test_pt_19_three_kinds_of_step_have_a_marker_and_an_unknown_kind_is_a_normal_step(
    backends: Backends,
) -> None:
    """PT-19 (BR-U4-84): a tool error, a second attempt, and a reached limit each carry
    their own marker; a kind that the page does not know is drawn as a normal step, with
    the description that U3 wrote."""
    event = p.answer_event(ticker="AAPL", years=(2025,), steps=0)
    event.steps = [
        p.step(1, "Searching the FY2025 annual report for net sales.", "search", 2025),
        p.step(2, "A tool call failed; the agent tries another way.", "tool_error"),
        p.step(3, "Checking the answer again after a correction.", "second_attempt"),
        p.step(4, "The search limit was reached.", "limit_reached"),
        p.step(5, "A step of a kind that this page has never seen.", "brand_new_kind"),
    ]
    turn = transitions.finish_turn(transitions.PageState(), "What changed?", event, None).turns[0]
    assert isinstance(turn, Turn)
    _kit, at, _client = _seeded(backends, turn)

    (steps,) = expanders(messages(at)[1], "Research steps (5)")
    assert shown(steps) == [
        "1. Searching the FY2025 annual report for net sales.",
        "2. A tool call failed; the agent tries another way. [Tool error]",
        "3. Checking the answer again after a correction. [Second attempt]",
        "4. The search limit was reached. [Search limit reached]",
        "5. A step of a kind that this page has never seen.",
    ]
    assert with_class(steps, "rt-step-error") == [shown(steps)[1]]
    assert with_class(steps, "rt-step-flag") == shown(steps)[2:4]
    assert (texts.STEP_TOOL_ERROR, texts.STEP_SECOND_ATTEMPT, texts.STEP_LIMIT) == (
        "Tool error",
        "Second attempt",
        "Search limit reached",
    )
    assert "brand_new_kind" not in "\n".join(shown(at.main))


def test_pt_20_each_step_is_drawn_when_its_line_arrives_and_no_other(
    backends: Backends, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PT-20 (BR-U4-21, BR-U4-81, BR-U4-84): while the stream is read, the page draws one
    step after each step line and before it reads the next line; with the final line it
    draws the stored turn, which has exactly as many steps as step lines arrived. No
    percentage and no progress bar is drawn. That a person sees the steps one by one is a
    manual check (MV-3)."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    draw = views.step_line

    def traced(step: Any) -> None:
        client.trace.append(f"drawn {step.index}")
        draw(step)

    monkeypatch.setattr(views, "step_line", traced)

    ask(at, "How much of revenue was net income?")

    assert not at.exception
    lines = [event for event in client.events if isinstance(event, StepEventSchema)]
    count = len(lines)
    assert count == 5 and len(client.events) == count + 1
    final_at = client.trace.index("final line")
    assert client.trace[:final_at] == [
        entry for number in range(1, count + 1) for entry in ("step line", f"drawn {number}")
    ]
    assert client.trace[final_at + 1 :] == [f"drawn {number}" for number in range(1, count + 1)]
    reply = messages(at)[1]
    (steps,) = expanders(reply, texts.STEPS_TITLE.format(count=count))
    assert shown(steps) == _step_lines(line.step for line in lines)
    assert not at.get("progress")
    assert "%" not in "".join(shown(steps)) and "%" not in plain(steps.label)


def test_pt_20_a_stream_that_is_still_read_shows_the_steps_that_arrived_so_far(
    backends: Backends,
) -> None:
    """PT-20 (BR-U4-21, BR-U4-81, BR-U4-84): the run of the page is ended after two step
    lines, as Streamlit ends it when a control is used. What is drawn then is the question
    and, under "Working ...", exactly these two steps: no step that did not arrive, no
    percentage, no estimate of time."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    client.interrupt_after = 2

    ask(at, "How much of revenue was net income?")

    assert not at.exception
    assert len(client.events) == 2 and client.trace == ["step line", "step line"]
    (status,) = at.get("status")
    assert status.label == texts.WORKING == "Working ..."
    arrived = [event.step for event in client.events if isinstance(event, StepEventSchema)]
    assert shown(status) == _step_lines(arrived) and len(arrived) == 2
    question, working = messages(at)
    assert shown(question) == ["How much of revenue was net income?"]
    assert shown(working) == shown(status)
    assert not at.get("progress")
    assert not re.search(r"%|\bseconds?\b|\bminutes?\b|\bof 5\b", "".join(shown(working)))
    assert at.session_state["page_state"] == transitions.STATE_PROCESSING


# --- PT-21, PT-22 ---------------------------------------------------------------------------


def test_pt_21_an_error_line_gives_an_error_box_with_the_steps_and_no_part_of_an_answer(
    backends: Backends,
) -> None:
    """PT-21 (BR-U4-3, BR-U4-26, BR-U4-95): the model fails after one tool call. The page
    shows the message of the backend in an error box and the step that was done, none of
    the four parts, and no word of the failure itself; the next question can be sent
    (state 10)."""
    kit = backends.sample(
        [
            tool_calls(lookup("revenue", 2025)),
            RuntimeError("the gateway is down"),
            *revenue_script(),
        ]
    )
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, "What was revenue?")

    assert not at.exception
    final = _final(client)
    assert isinstance(final, ErrorEventSchema) and final.code == "MODEL_ERROR"
    assert len(final.steps) == 1
    assert boxes(at, "error") == [f"{texts.ERROR_TITLE} {final.message}"]
    _question, reply = messages(at)
    assert shown(reply) == [texts.ERROR_STEPS, *_step_lines(final.steps)]
    for heading in (texts.PART_ANSWER, texts.PART_FIGURES, texts.PART_QUOTES, texts.PART_GAPS):
        assert heading not in shown(reply)
    assert not cite_keys(at) and not reply.button and not reply.expander
    assert "gateway" not in "\n".join([*shown(at.main), *boxes(at, "error")])
    assert at.session_state["page_state"] == transitions.STATE_ERROR
    (turn,) = state_of(at).turns
    assert isinstance(turn, Turn) and turn.answer is None and turn.error is not None
    assert (turn.error.code, turn.error.message) == (final.code, final.message)
    assert not state_of(at).busy and not at.chat_input(key="question").disabled

    ask(at, "What was revenue?")

    assert not at.exception and len(state_of(at).turns) == 2
    assert at.session_state["page_state"] == transitions.STATE_ANSWER
    assert parts(messages(at)[3])[texts.PART_ANSWER] == ["Revenue was $414.5 billion in FY2025."]
    assert boxes(at, "error") == [f"{texts.ERROR_TITLE} {final.message}"]  # the turn stays


@pytest.mark.parametrize(
    ("question", "reason"),
    [
        ("   ", texts.QUESTION_EMPTY),
        (" \n\t ", texts.QUESTION_EMPTY),
        ("x" * 1001, texts.QUESTION_TOO_LONG),
        ("How " + "long " * 250, texts.QUESTION_TOO_LONG),
    ],
    ids=["spaces", "white space", "1,001 characters", "many words"],
)
def test_pt_22_a_question_that_is_empty_or_too_long_is_not_sent_and_the_reason_is_shown(
    backends: Backends, question: str, reason: str
) -> None:
    """PT-22 (BR-U4-72): nothing is sent to the backend, no turn is added, the page stays
    unlocked, and the reason stands under the input until the next action."""
    kit = backends.sample(revenue_script())
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)

    ask(at, question)

    assert not at.exception
    assert client.asked == [] and not client.sent("POST") and kit.model.calls == []
    state = state_of(at)
    assert state.turns == () and not state.busy and state.pending_question is None
    assert boxes(at, "warning") == [reason]
    assert reason in ("Type a question first.", "A question can have at most 1,000 characters.")
    assert not at.chat_input(key="question").disabled

    at.run()

    assert boxes(at, "warning") == []  # shown once


def test_pt_22_a_question_of_exactly_1000_characters_is_sent(backends: Backends) -> None:
    """PT-22 (BR-U4-72): the longest question that is allowed reaches the backend, without
    the white space around it."""
    kit = backends.sample(revenue_script())
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    question = "What was revenue? " + "y" * 982

    ask(at, f"  {question}\n")

    assert not at.exception and len(question) == 1000
    assert [asked.question for asked in client.asked] == [question]
    assert boxes(at, "warning") == [] and len(state_of(at).turns) == 1
    assert len(kit.model.calls) == 2


# --- PT-23 ----------------------------------------------------------------------------------

ALWAYS = {
    "question",
    "clear",
    "library-toggle",
    "library-search",
    "tick-AAPL-2025",
    "tick-AAPL-2024",
    "open-AAPL-2025",
    "open-AAPL-2024",
    "cite-0-s0-0",
    "cite-0-s1-0",
    "cite-0-s2-0",
    "cite-0-f0-0",
    "cite-0-f1-0",
    "cite-0-f2-0",
    "cite-0-q0-0",
    "viewer-year",
    "viewer-section",
    "viewer-previous",
    "viewer-next",
    "viewer-back",
    "viewer-find-text",
    "viewer-zoom",
    "viewer-fit",
    "viewer-enlarge",
    "card-close",
}


def _controls(at: Any) -> dict[str, bool]:
    """Whether each control of the page is drawn disabled. A link to the filing is left
    out: it opens another tab and never starts a run of the page."""
    return {
        node.key: bool(node.disabled)
        for node in nodes(at)
        if hasattr(node, "disabled") and getattr(node, "key", None) and node.type != "link_button"
    }


@pytest.mark.parametrize(
    ("citation", "of_the_card"),
    [(CITE_QUOTE, {"card-context"}), (CITE_CALCULATION, {"operand-0", "operand-1"})],
    ids=["a passage card is open", "a calculation card is open"],
)
def test_pt_23_while_the_busy_flag_is_set_every_control_is_drawn_disabled(
    backends: Backends, citation: str, of_the_card: set[str]
) -> None:
    """PT-23 (BR-U4-32, BR-U4-85): with ``busy`` set, the input, the tick boxes, the report
    names, the citations, the Clear control, and every other control are drawn disabled,
    and the input says that ReportTrace is working (state 5). Without the flag they work."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "How much of revenue was net income?")
    click(at, citation)
    free = _controls(at)
    assert set(free) == ALWAYS | of_the_card
    enabled = {key for key, disabled in free.items() if not disabled}
    assert {"question", "clear", "tick-AAPL-2024", "open-AAPL-2024", CITE_PASSAGE} <= enabled
    assert of_the_card <= enabled
    requests = len(client.requests)

    at.session_state["busy"] = True
    at.run()

    assert not at.exception
    locked = _controls(at)
    assert set(locked) == set(free)
    assert all(locked.values()), [key for key, disabled in locked.items() if not disabled]
    question = at.chat_input(key="question")
    assert question.placeholder == texts.INPUT_BUSY == "ReportTrace is working on your question."
    assert at.session_state["page_state"] == transitions.STATE_PROCESSING
    assert state_of(at).busy and client.asked[1:] == [] and len(kit.model.calls) == 4
    assert len(client.requests) > requests  # the page was drawn again, from the backend

    at.session_state["busy"] = False
    at.run()

    assert _controls(at) == free


def test_pt_23_while_a_stream_is_read_only_stop_can_be_used(backends: Backends) -> None:
    """PT-23 (BR-U4-32, BR-U4-85): the page as it stands while a real question runs (its
    run is ended after the first step line): every control is disabled, with the one
    exception of Stop, and the input says why."""
    kit = backends.sample()
    kit.model.items.extend([*rich_script(kit), *revenue_script()])
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "How much of revenue was net income?")
    click(at, CITE_QUOTE)
    client.interrupt_after = 1

    ask(at, "What was revenue?")

    assert not at.exception
    state = state_of(at)
    assert state.busy and state.in_flight == "What was revenue?" and len(state.turns) == 1
    running = _controls(at)
    assert set(running) == ALWAYS | {"card-context", "stop"}
    assert [key for key, disabled in running.items() if not disabled] == ["stop"]
    assert at.chat_input(key="question").placeholder == texts.INPUT_BUSY
    assert at.session_state["page_state"] == transitions.STATE_PROCESSING
    assert len(client.asked) == 2


# --- PT-24, PT-25 ---------------------------------------------------------------------------


def test_pt_24_clear_conversation_calls_delete_and_empties_the_chat(backends: Backends) -> None:
    """PT-24 (BR-U4-30): one ``DELETE`` for the conversation of the page, which the backend
    then no longer holds; the chat is empty; the selection, the open document, and the open
    card stay; the next question starts a new conversation."""
    kit = backends.sample()
    kit.model.items.extend([*rich_script(kit), *revenue_script()])
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "How much of revenue was net income?")
    click(at, CITE_QUOTE)
    before = state_of(at)
    conversation = before.conversation_id
    assert conversation is not None and before.card is not None
    assert kit.runtime.registry is not None and kit.runtime.registry.get(conversation) is not None
    assert client.sent("DELETE") == []
    assert at.button(key="clear").label == texts.CLEAR == "Clear Conversation"
    card_before = shown(area(at, "card"))

    click(at, "clear")

    assert not at.exception
    assert client.sent("DELETE") == [f"/api/conversations/{conversation}"]
    assert kit.runtime.registry.get(conversation) is None
    after = state_of(at)
    assert after.turns == () and after.conversation_id is None
    assert (after.selected_ticker, after.selected_years) == ("AAPL", (2025,))
    assert after.active_document == before.active_document == DocumentRef("AAPL", 2025)
    assert after.viewer_target == before.viewer_target and after.card == before.card
    assert at.session_state["viewer_url"] == before.viewer_url
    assert messages(at) == [] and not cite_keys(at)
    assert texts.WELCOME_CHAT in shown(area(at, theme.KEY_TURNS))
    assert at.button(key="clear").disabled
    assert shown(area(at, "card")) == card_before
    assert at.checkbox(key="tick-AAPL-2025").value is True

    ask(at, "What was revenue?")

    assert not at.exception
    assert client.asked[1].conversation_id is None
    renewed = state_of(at).conversation_id
    assert renewed is not None and renewed != conversation
    assert client.sent("DELETE") == [f"/api/conversations/{conversation}"]
    assert [shown(message)[0] for message in messages(at)][0] == "What was revenue?"


def test_pt_25_after_a_change_of_the_selection_the_turns_keep_their_label_and_a_note_marks_it(
    backends: Backends,
) -> None:
    """PT-25 (BR-U4-67): the earlier turn stays with the label of the selection that it was
    answered for; one note stands between it and the next turn; the next question starts a
    new conversation, and the old one is cleared at the backend (BR-U4-29)."""
    kit = backends.sample([*revenue_script(2025), *revenue_script(2024)])
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "What was revenue?")
    first_conversation = state_of(at).conversation_id
    assert first_conversation is not None

    tick(at, "AAPL", 2024)

    both = texts.NOTE_SELECTION_CHANGED.format(
        company=COMPANY, ticker="AAPL", years="FY2024, FY2025"
    )
    assert state_of(at).turns[1] == Note("selection_changed", both)
    assert client.sent("DELETE") == [f"/api/conversations/{first_conversation}"]

    untick(at, "AAPL", 2025)
    ask(at, "And what was revenue in this year?")

    assert not at.exception
    state = state_of(at)
    first, note, second = state.turns
    assert isinstance(first, Turn) and isinstance(note, Note) and isinstance(second, Turn)
    assert note.text == (
        "The selection changed to Sample Company Inc. (AAPL), FY2024. The next answer starts "
        "a new conversation and does not use the earlier turns."
    )
    assert client.asked[1] == Asked("And what was revenue in this year?", "AAPL", (2024,), None)
    assert second.conversation_id not in (None, first_conversation)
    said = shown(area(at, theme.KEY_TURNS))
    earlier = said.index(BASED_ON_2025)
    marked = said.index(note.text)
    later = said.index(f"Based on {COMPANY} (AAPL), FY2024")
    assert earlier < said.index("Revenue was $414.5 billion in FY2025.") < marked < later
    assert said.index("Revenue was $391.0 billion in FY2024.") > later
    assert with_class(area(at, theme.KEY_TURNS), "rt-note") == [note.text]
    assert said.count(BASED_ON_2025) == 1
    assert len(messages(at)) == 4 and len(kit.model.calls) == 4


# --- PT-46, PT-47 ---------------------------------------------------------------------------

Q29, Q30, Q31 = (f"QQQ-FY{year}-ITEM7-0000" for year in (2029, 2030, 2031))
THREE_YEARS = (2029, 2030, 2031)
YEAR_LABELS = ["FY2029", "Fiscal 2030", "FY2031"]


def _quartz_page(backends: Backends, turn: Turn) -> Any:
    """The page on the written library with three years ticked and one stored turn."""
    kit = backends.written(REPORTS)
    at, _client = page_on(kit, turns=(turn,), selected_ticker="QQQ", selected_years=THREE_YEARS)
    assert not at.exception
    return at


def test_pt_46_the_comparison_has_a_column_for_each_year_and_the_status_in_words(
    backends: Backends,
) -> None:
    """PT-46 (BR-U4-86, BR-U4-87): one column for each ticked year in ascending order, with
    the label of the company; the status of each row in words (an unknown status as it
    is); "Nothing found for this year." in an empty cell; and the fiscal year of its source
    on every citation."""
    rows = [
        p.comparison_row(
            "Sales",
            "changed",
            {
                2031: [p.sentence("Sales rose again in the last year.", Q31)],
                2029: [p.sentence("Sales rose in the first year.", Q29)],
            },
        ),
        p.comparison_row(
            "Costs",
            "same",
            {
                2029: [p.sentence("Costs were flat.", Q29)],
                2030: [p.sentence("Costs were flat.", Q30)],
                2031: [p.sentence("Costs were flat.", Q31), p.sentence("So were wages.", Q31, Q30)],
            },
        ),
        p.comparison_row("Staff", "only_some_years", {2030: [p.sentence("Staff grew.", Q30)]}),
        p.comparison_row("Plans", "incomplete", {2029: [], 2030: [], 2031: []}),
        p.comparison_row("Leases", "restated", {2029: [p.sentence("Leases ended.", Q29)]}),
    ]
    turn = answered_turn(
        p.answer(sentences=[p.sentence("Sales rose in each year.", Q29, Q31)], comparison=rows),
        p.sources([p.passage_item(Q29), p.passage_item(Q30), p.passage_item(Q31)]),
        ticker="QQQ",
        years=THREE_YEARS,
    )
    at = _quartz_page(backends, turn)

    reply = messages(at)[1]
    assert list(parts(reply))[1:] == [
        texts.PART_ANSWER,
        texts.PART_FIGURES,
        texts.COMPARISON_TITLE,
        texts.PART_QUOTES,
        texts.PART_GAPS,
    ]
    nothing = [texts.CELL_NOTHING]
    assert nothing == ["Nothing found for this year."]
    head, *drawn_rows = table_rows(reply, 5)
    assert cells(head) == [[texts.COL_ASPECT], *([label] for label in YEAR_LABELS), ["Status"]]
    assert [cells(row) for row in drawn_rows] == [
        [
            ["Sales"],
            ["Sales rose in the first year."],
            nothing,
            ["Sales rose again in the last year."],
            ["Changed"],
        ],
        [
            ["Costs"],
            ["Costs were flat."],
            ["Costs were flat."],
            ["Costs were flat.", "So were wages."],
            ["Same"],
        ],
        [["Staff"], nothing, ["Staff grew."], nothing, ["Only in some years"]],
        [["Plans"], nothing, nothing, nothing, ["Incomplete"]],
        [["Leases"], ["Leases ended."], nothing, nothing, ["restated"]],
    ]
    assert (texts.STATUS_CHANGED, texts.STATUS_SAME) == ("Changed", "Same")
    assert (texts.STATUS_SOME, texts.STATUS_INCOMPLETE) == ("Only in some years", "Incomplete")
    # Every citation of the turn, in the table and above it, names the year of its source.
    year_of = {"QQQ-FY2029": "FY2029", "QQQ-FY2030": "Fiscal 2030", "QQQ-FY2031": "FY2031"}
    numbers = {Q29: 1, Q31: 2, Q30: 3}
    cited = {
        "cite-0-s0-0": Q29,
        "cite-0-s0-1": Q31,
        "cite-0-c0-2029-0-0": Q29,
        "cite-0-c0-2031-0-0": Q31,
        "cite-0-c1-2029-0-0": Q29,
        "cite-0-c1-2030-0-0": Q30,
        "cite-0-c1-2031-0-0": Q31,
        "cite-0-c1-2031-1-0": Q31,
        "cite-0-c1-2031-1-1": Q30,
        "cite-0-c2-2030-0-0": Q30,
        "cite-0-c4-2029-0-0": Q29,
    }
    assert cite_keys(at) == list(cited)
    for key, source in cited.items():
        assert at.button(key=key).label == f"{numbers[source]} - {year_of[source[:10]]}", key
    # The controls of a cell stand in the column of their year.
    wages = drawn_rows[1][3]
    assert [button.key for button in wages.button] == [
        "cite-0-c1-2031-0-0",
        "cite-0-c1-2031-1-0",
        "cite-0-c1-2031-1-1",
    ]


def test_pt_46_a_comparison_of_the_backend_is_drawn_with_the_years_of_its_selection(
    backends: Backends,
) -> None:
    """PT-46 (BR-U4-86, BR-U4-87): a comparison that the real service checked for FY2029
    and FY2031: two year columns, the status in words, and the year on each citation."""
    kit = backends.written(REPORTS)
    kit.model.items.extend(
        [
            tool_calls(read("Item 7", 2029), read("Item 7", 2031)),
            answer_message(
                make_answer(
                    answer=[sentence("Sales rose in the year.", Q29, Q31, topic="sales")],
                    comparison=[
                        AgentComparisonRow(
                            aspect="Sales",
                            status="same",
                            cells=[
                                AgentComparisonCell(
                                    fiscal_year=year,
                                    sentences=[sentence("Sales rose in the year.", source)],
                                )
                                for year, source in ((2029, Q29), (2031, Q31))
                            ],
                        )
                    ],
                )
            ),
        ]
    )
    at, client = page_on(kit)
    tick(at, "QQQ", 2029, 2031)

    ask(at, "How did sales change?")

    assert not at.exception
    final = _final(client)
    (row,) = final.answer.comparison
    assert row.status == "same" and sorted(row.cells) == [2029, 2031]
    head, drawn_row = table_rows(messages(at)[1], 4)
    assert cells(head) == [[texts.COL_ASPECT], ["FY2029"], ["FY2031"], [texts.COL_STATUS]]
    assert cells(drawn_row) == [
        ["Sales"],
        ["Sales rose in the year."],
        ["Sales rose in the year."],
        [texts.STATUS_SAME],
    ]
    assert [at.button(key=key).label for key in cite_keys(at)] == [
        "1 - FY2029",
        "2 - FY2031",
        "1 - FY2029",
        "2 - FY2031",
    ]
    assert f"Using: {QUARTZ} (QQQ) - FY2029, FY2031 - Comparison" in shown(at.main)


def test_pt_47_figure_rows_with_the_same_label_share_a_row_with_a_column_for_each_year(
    backends: Backends,
) -> None:
    """PT-47 (BR-U4-60, BR-U4-88): in comparison mode the rows with the same label and unit
    share one row, each value in the column of its year; rows with another label or another
    unit stay apart; an empty cell says so; every value is the string that the backend
    sent, and nothing is computed between the columns."""
    revenue = [f"QQQ-FIG-REV-FY{year}-R{year}" for year in (2029, 2031)]
    income, growth = "QQQ-FIG-NETINC-FY2030-R2030", "CALC-001"
    figures = [
        p.figure_row("Revenue", 2031, "$1,250.50 million", revenue[1], source_report=2031),
        p.figure_row("Revenue", 2029, "$1,000.0 million", revenue[0], source_report=2029),
        p.figure_row("Net income", 2030, "0050", income, source_report=2030),
        p.figure_row("Revenue", 2030, "12.5", growth, unit="%", formula="growth = a / b"),
    ]
    turn = answered_turn(
        p.answer(figures=figures),
        p.sources(
            [
                p.figure_item(revenue[1]),
                p.figure_item(revenue[0]),
                p.figure_item(income, label="Net income"),
                p.calculation_item(growth),
            ],
            figure_marks=[p.figure_mark() for _row in figures],
        ),
        ticker="QQQ",
        years=THREE_YEARS,
    )
    at = _quartz_page(backends, turn)

    reply = messages(at)[1]
    head, *drawn_rows = table_rows(reply, 5)
    assert cells(head) == [[texts.COL_FIGURE], *([label] for label in YEAR_LABELS), ["Unit"]]
    missing = [texts.CELL_NOT_IN_ANSWER]
    assert missing == ["Not in this answer"]
    assert [cells(row) for row in drawn_rows] == [
        [["Revenue"], ["$1,000.0 million"], missing, ["$1,250.50 million"], ["USD"]],
        [["Net income"], missing, ["0050"], missing, ["USD"]],
        [["Revenue"], missing, ["12.5", "growth = a / b"], missing, ["%"]],
    ]
    # Each value has its citation in its own cell, with the year of its source.
    first = drawn_rows[0]
    assert [button.key for button in first[1].button] == ["cite-0-f1-0"]
    assert [button.key for button in first[3].button] == ["cite-0-f0-0"]
    assert at.button(key="cite-0-f1-0").label == "2 - FY2029"
    assert at.button(key="cite-0-f0-0").label == "1 - FY2031"
    # The numbers on the page are the four strings of the answer: no difference, no rate.
    assert sorted(with_class(reply, "rt-number")) == sorted(row.display_value for row in figures)
    assert keyed(at, "cite-0-f3-0").label == "4" and len(keys(at)) == len(set(keys(at)))
