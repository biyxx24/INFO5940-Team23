"""Page tests of the citations and the Evidence Card: PT-26 to PT-40.

Each test clicks a citation of an answer and reads the card, the state of the viewer, and
the address that the frame was given. ``AppTest`` does not load a frame, so the test asks
the real backend for that address itself and reads the marks of the document page.
"""

from __future__ import annotations

import dataclasses
from html import escape
from typing import Any

import pytest

from reporttrace.ui import state as transitions
from reporttrace.ui import texts, theme
from reporttrace.ui.client import VIEWER_MODE_VARIABLE
from reporttrace.ui.state import CardRef, DocumentRef, Turn, ViewerTarget
from tests.fakes import page as p
from tests.fakes.answers import make_answer
from tests.fakes.question_service import NETINC25, REV25, read, sentence
from tests.fakes.recording_model import answer_message, tool_calls
from tests.fakes.u4 import ReportSpec
from tests.ui.support import (
    CALCULATION,
    CITE_CALCULATION,
    CITE_CALCULATION_ROW,
    CITE_FIGURE,
    CITE_PASSAGE,
    CITE_QUOTE,
    CITE_QUOTED_FIGURE,
    ITEM7_25,
    NOTE_IDS,
    NOTES,
    QUARTZ,
    QUARTZ_REVENUE,
    QUOTED_FIGURE,
    REPORTS,
    REV_24_IN_25,
    SECTIONS,
    STATEMENT,
    STATEMENT_ID,
    STATEMENT_REPORTS,
    Backends,
    address,
    answered_turn,
    area,
    ask,
    boxes,
    card_title,
    cite_keys,
    click,
    first_words,
    frames,
    has_area,
    links,
    page_on,
    parent_of,
    pieces,
    plain,
    revenue_script,
    rich_script,
    shown,
    state_of,
    statement_figures,
    statement_script,
    text_of,
    tick,
    untick,
    walk,
    with_class,
)

COMPANY = "Sample Company Inc."
FY2025 = "FY2025 (ended Sep 27, 2025)"
QUESTION = "How much of revenue was net income?"


def _rich(backends: Backends, *more: Any) -> tuple[Any, Any, Any]:
    """The page after the question of ``rich_script`` on the sample library, FY2025."""
    kit = backends.sample()
    kit.model.items.extend([*rich_script(kit), *more])
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, QUESTION)
    assert not at.exception and len(kit.model.calls) == 4
    return kit, at, client


def _statement(backends: Backends) -> tuple[Any, Any, Any]:
    """The page after the question of ``statement_script`` on the statement library."""
    kit = backends.written(STATEMENT_REPORTS, statement_figures(), statement_script())
    at, client = page_on(kit)
    tick(at, "QQQ", 2030)
    ask(at, "What were total revenues?")
    assert not at.exception and len(kit.model.calls) == 3
    return kit, at, client


def _card(at: Any) -> Any:
    return area(at, "card")


def _markup(at: Any) -> list[str]:
    return [item.body for item in _card(at).html]


def _passage_markup(at: Any) -> str:
    (markup,) = [body for body in _markup(at) if body.startswith('<div class="rt-passage">')]
    return markup


def _evidence(kit: Any, evidence_id: str) -> dict[str, Any]:
    answer = kit.client.get(f"/api/evidence/{evidence_id}")
    assert answer.status_code == 200
    return dict(answer.json())


def _document(kit: Any, at: Any) -> Any:
    """The answer of the real backend to the address that the frame was given."""
    (frame,) = frames(at)
    assert frame == at.session_state["viewer_url"]
    return kit.client.get(frame)


def _selection(at: Any) -> tuple[Any, ...]:
    state = state_of(at)
    return state.selected_ticker, state.selected_years, state.conversation_id, state.turns


# --- PT-26, PT-27, PT-28 --------------------------------------------------------------------


def test_pt_26_a_citation_of_a_quote_opens_the_report_and_the_card_with_the_quote_marked(
    backends: Backends,
) -> None:
    """PT-26 (BR-U4-44, BR-U4-52, BR-U4-53, BR-U4-76): one click opens the card, which is
    one open expander at the top of the viewer, with company, fiscal year, section,
    evidence ID, the passage with the quote marked, and the link to the filing; and it
    opens the report of the passage. The address of the frame has the anchor of the passage
    and the positions of the quote, and the real backend marks exactly the quoted words
    for it (state 7)."""
    kit, at, _client = _rich(backends)
    quote = first_words(kit)
    evidence = _evidence(kit, ITEM7_25)

    click(at, CITE_QUOTE)

    assert not at.exception
    state = state_of(at)
    assert state.active_document == DocumentRef("AAPL", 2025)
    assert state.card == CardRef("passage", ITEM7_25, 0, quote=0)
    assert at.session_state["page_state"] == transitions.STATE_EVIDENCE
    card = _card(at)
    assert card.type == "expander" and card.proto.expanded
    assert card_title(at) == "Evidence [3] - Passage"
    viewer = [node for node in walk(area(at, theme.KEY_VIEWER)) if node.type != "column"]
    assert viewer.index(card) < [node.type for node in viewer].index("iframe")
    assert len([node for node in viewer if node.type == "expander" and node.key == "card"]) == 1
    fields, passage = _markup(at)[0], _passage_markup(at)
    assert pieces(fields) == [
        texts.FIELD_COMPANY,
        COMPANY,
        texts.FIELD_YEAR,
        FY2025,
        texts.FIELD_SECTION,
        f"Item 7 - {evidence['section_title']}",
        texts.FIELD_ID,
        ITEM7_25,
    ]
    assert evidence["company_name"] == COMPANY and evidence["section"] == "Item 7"
    rest = evidence["text"][len(quote) :]
    assert passage == f'<div class="rt-passage"><mark>{escape(quote)}</mark>{escape(rest)}</div>'
    assert text_of(passage) == evidence["text"]
    assert texts.MARK_QUOTE in shown(card)
    assert links(at)["card-filing"] == evidence["filing_url"]
    assert evidence["filing_url"].startswith("https://www.sec.gov/")

    path, query, fragment = address(at.session_state["viewer_url"])
    assert path == "/api/reports/AAPL/2025/document"
    assert query == {"evidence_id": ITEM7_25, "mark": f"0-{len(quote)}", "n": "1"}
    assert fragment == f"p-{ITEM7_25}"
    assert evidence["text"][: len(quote)] == quote
    document = _document(kit, at)
    assert document.status_code == 200
    assert f'id="p-{ITEM7_25}"' in document.text
    assert f"<mark>{escape(quote)}</mark>" in document.text and document.text.count("<mark") == 1


def test_pt_27_a_citation_of_a_passage_without_a_quote_marks_no_words(
    backends: Backends,
) -> None:
    """PT-27 (BR-U4-44): the address has the anchor of the passage and no positions, the
    card shows the passage without a highlight and says that it is shown as a whole."""
    kit, at, _client = _rich(backends)
    evidence = _evidence(kit, ITEM7_25)

    click(at, CITE_PASSAGE)

    assert not at.exception
    assert state_of(at).card == CardRef("passage", ITEM7_25, 0)
    assert state_of(at).viewer_target == ViewerTarget(evidence_id=ITEM7_25)
    path, query, fragment = address(at.session_state["viewer_url"])
    assert path == "/api/reports/AAPL/2025/document"
    assert query == {"evidence_id": ITEM7_25, "n": "1"} and fragment == f"p-{ITEM7_25}"
    assert card_title(at) == "Evidence [3] - Passage"
    assert _passage_markup(at) == f'<div class="rt-passage">{escape(evidence["text"])}</div>'
    said = shown(_card(at))
    assert texts.MARK_WHOLE in said and texts.MARK_QUOTE not in said
    assert texts.MARK_WHOLE == (
        "The cited passage is shown as a whole. The answer names no exact words."
    )
    document = _document(kit, at)
    assert document.status_code == 200 and "<mark" not in document.text
    assert f'<div class="passage target" id="p-{ITEM7_25}">' in document.text


def test_pt_28_without_positions_for_a_quote_the_card_says_that_nothing_was_marked(
    backends: Backends,
) -> None:
    """PT-28 (BR-U4-43, BR-U4-53): the sources of the answer give no positions for the
    quote (the real backend never does this for a quote that it accepted, so the turn is
    put into the session). The page invents none: no mark in the card, none in the
    address, and the card says so in words."""
    kit = backends.sample()
    quote = first_words(kit)
    turn = answered_turn(
        p.answer(quotes=[p.quote(quote, ITEM7_25, 2025)]),
        p.sources([p.passage_item(ITEM7_25)], quote_marks=[p.quote_mark()]),
    )
    at, _client = page_on(kit, turns=(turn,), selected_ticker="AAPL", selected_years=(2025,))

    click(at, "cite-0-q0-0")

    assert not at.exception
    assert state_of(at).card == CardRef("passage", ITEM7_25, 0, quote=0)
    assert state_of(at).viewer_target == ViewerTarget(evidence_id=ITEM7_25)
    evidence = _evidence(kit, ITEM7_25)
    assert quote in evidence["text"]  # the words are there; only the positions are missing
    assert _passage_markup(at) == f'<div class="rt-passage">{escape(evidence["text"])}</div>'
    said = shown(_card(at))
    assert texts.MARK_QUOTE_MISSING in said
    assert texts.MARK_QUOTE not in said and texts.MARK_WHOLE not in said
    _path, query, fragment = address(at.session_state["viewer_url"])
    assert query == {"evidence_id": ITEM7_25, "n": "1"} and fragment == f"p-{ITEM7_25}"
    document = _document(kit, at)
    assert document.status_code == 200 and "<mark" not in document.text


# --- PT-29 ----------------------------------------------------------------------------------


def test_pt_29_a_quoted_figure_opens_a_passage_card_with_the_row_and_the_cell(
    backends: Backends,
) -> None:
    """PT-29 (BR-U4-48, BR-U4-57): the real backend confirms the row and the year column of
    a figure quoted from a statement. The citation opens a passage card with the label
    "Quoted from the report"; the address has the row and the cell; the card tints the row,
    marks the cell, and says what was confirmed."""
    kit, at, _client = _statement(backends)
    turn = state_of(at).turns[0]
    assert isinstance(turn, Turn) and turn.sources is not None
    mark = turn.sources.figure_marks[0]
    assert mark.level == "cell" and mark.row is not None and mark.cell is not None
    assert turn.sources.items[STATEMENT_ID].kind == "passage"
    assert plain(at.button(key="cite-0-f0-0").help) == "Quoted from the report, FY2030, Item 8"

    click(at, "cite-0-f0-0")

    assert not at.exception
    assert state_of(at).card == CardRef("passage", STATEMENT_ID, 0, figure_row=0)
    assert card_title(at) == "Evidence [1] - Quoted from the report"
    path, query, fragment = address(at.session_state["viewer_url"])
    assert path == "/api/reports/QQQ/2030/document" and fragment == f"p-{STATEMENT_ID}"
    assert query == {
        "evidence_id": STATEMENT_ID,
        "row": f"{mark.row.start}-{mark.row.end}",
        "cell": f"{mark.cell.start}-{mark.cell.end}",
        "n": "1",
    }
    assert STATEMENT[mark.row.start : mark.row.end] == "Total revenues 1,250 1,100"
    assert STATEMENT[mark.cell.start : mark.cell.end] == "1,250"
    passage = _passage_markup(at)
    assert '<span class="rt-row">Total revenues <mark>1,250</mark> 1,100</span>' in passage
    assert passage.count("<mark>") == 1 and text_of(passage) == STATEMENT
    assert "Other revenues 1,250 90" in passage  # the same number in another row: not marked
    assert texts.MARK_CELL in shown(_card(at))
    document = _document(kit, at)
    assert document.status_code == 200 and document.text.count("<mark>1,250</mark>") == 1
    assert document.text.count("<mark") == 1


def test_pt_29_a_quoted_figure_without_a_confirmed_row_marks_the_value_only(
    backends: Backends,
) -> None:
    """PT-29 (BR-U4-48, BR-U4-57): a figure quoted from running text has no row and no
    column. The real backend gives the characters of the value only; the address carries
    them as the mark, and the card says that the row and the column are not confirmed."""
    kit, at, _client = _rich(backends)
    turn = state_of(at).turns[0]
    assert isinstance(turn, Turn) and turn.sources is not None
    mark = turn.sources.figure_marks[2]
    assert mark.level == "value" and mark.row is None and mark.cell is not None

    click(at, CITE_QUOTED_FIGURE)

    assert not at.exception
    assert state_of(at).card == CardRef("passage", ITEM7_25, 0, figure_row=2)
    assert card_title(at) == "Evidence [3] - Quoted from the report"
    _path, query, fragment = address(at.session_state["viewer_url"])
    assert query == {
        "evidence_id": ITEM7_25,
        "mark": f"{mark.cell.start}-{mark.cell.end}",
        "n": "1",
    }
    assert fragment == f"p-{ITEM7_25}"
    evidence = _evidence(kit, ITEM7_25)
    assert evidence["text"][mark.cell.start : mark.cell.end] == QUOTED_FIGURE
    passage = _passage_markup(at)
    assert f"<mark>{escape(QUOTED_FIGURE)}</mark>" in passage and "rt-row" not in passage
    assert texts.MARK_VALUE in shown(_card(at))
    document = _document(kit, at)
    assert document.status_code == 200
    assert document.text.count(f"<mark>{escape(QUOTED_FIGURE)}</mark>") == 1


@pytest.mark.parametrize(
    ("level", "sentence_of_the_card", "tinted"),
    [
        ("row", texts.MARK_ROW, True),
        ("passage", texts.MARK_VALUE_MISSING, False),
        ("none", texts.MARK_VALUE_MISSING, False),
    ],
)
def test_pt_29_the_card_says_what_the_sources_confirmed_and_marks_no_more(
    backends: Backends, level: str, sentence_of_the_card: str, tinted: bool
) -> None:
    """PT-29 (BR-U4-43, BR-U4-48): with the lower levels of the sources (a row whose value
    stands twice, or nothing confirmed) the address has the row alone or no position, and
    the card never marks a cell. The level is put into the stored turn; everything else is
    the answer of the real backend."""
    kit, at, _client = _statement(backends)
    turn = state_of(at).turns[0]
    assert isinstance(turn, Turn) and turn.sources is not None
    row = turn.sources.figure_marks[0].row
    assert row is not None
    lower = p.figure_mark(level, row=(row.start, row.end) if tinted else None)
    marks = [lower, *turn.sources.figure_marks[1:]]
    found = turn.sources.model_copy(update={"figure_marks": marks})
    at.session_state["turns"] = (dataclasses.replace(turn, sources=found),)
    at.run()

    click(at, "cite-0-f0-0")

    assert not at.exception
    assert card_title(at) == "Evidence [1] - Quoted from the report"
    _path, query, _fragment = address(at.session_state["viewer_url"])
    expected = {"evidence_id": STATEMENT_ID, "n": "1"}
    if tinted:
        expected["row"] = f"{row.start}-{row.end}"
    assert query == expected
    passage = _passage_markup(at)
    assert "<mark>" not in passage and text_of(passage) == STATEMENT
    assert ('<span class="rt-row">Total revenues 1,250 1,100</span>' in passage) is tinted
    said = shown(_card(at))
    assert sentence_of_the_card in said and texts.MARK_CELL not in said
    document = _document(kit, at)
    assert document.status_code == 200 and "<mark" not in document.text


# --- PT-30 ----------------------------------------------------------------------------------


def test_pt_30_a_filed_figure_opens_the_figure_card_and_the_viewer_does_not_move(
    backends: Backends,
) -> None:
    """PT-30 (BR-U4-50, BR-U4-56, BR-U4-76): the card shows the filed label, the line item,
    the fiscal year, the value as filed with its unit, the period, the source report, and
    the link to that filing. The backend located no place for this figure, so the document
    and its place are the same as before, and the card says that the place was not
    located. (The address changes in its counter ``n`` only, as with every click.)"""
    kit, at, _client = _rich(backends)
    click(at, "open-AAPL-2024")
    at.selectbox(key="viewer-section").select(3).run()
    before = state_of(at)
    path_before, query_before, fragment_before = address(at.session_state["viewer_url"])
    assert (before.active_document, fragment_before) == (DocumentRef("AAPL", 2024), "s-3")
    figure = kit.client.get(f"/api/figures/{REV25}").json()
    assert kit.client.get(f"/api/figures/{REV25}/location").json()["located"] is False

    click(at, CITE_FIGURE)

    assert not at.exception
    state = state_of(at)
    assert state.card == CardRef("figure", REV25, 0)
    assert state.active_document == before.active_document
    assert state.viewer_target == before.viewer_target == ViewerTarget(section_index=3)
    path, query, fragment = address(at.session_state["viewer_url"])
    assert (path, fragment) == (path_before, fragment_before)
    assert {**query, "n": ""} == {**query_before, "n": ""}
    assert at.session_state["page_state"] == transitions.STATE_EVIDENCE
    assert card_title(at) == "Evidence [1] - Filed figure"
    assert pieces(_markup(at)[0]) == [
        texts.FIELD_COMPANY,
        COMPANY,
        texts.FIELD_LABEL,
        figure["filed_label"],
        texts.FIELD_LINE_ITEM,
        figure["line_item_label"],
        texts.FIELD_YEAR,
        FY2025,
        texts.FIELD_VALUE,
        "414,530,000,000 USD",
        texts.FIELD_PERIOD,
        "Sep 29, 2024 to Sep 27, 2025",
        texts.FIELD_SOURCE_REPORT,
        FY2025,
        texts.FIELD_ID,
        REV25,
    ]
    assert (figure["value_text"], figure["unit"]) == ("414,530,000,000", "USD")
    assert (figure["period_start"], figure["period_end"]) == ("2024-09-29", "2025-09-27")
    said = shown(_card(at))
    assert texts.FIGURE_NOT_LOCATED in said and texts.FIGURE_LOCATED not in said
    assert not any(text.startswith("Filed in the") for text in said)
    assert links(at)["card-filing"] == figure["filing_url"]
    assert at.button(key="card-source-report").label == texts.OPEN_SOURCE_REPORT


def test_pt_30_a_figure_that_a_later_report_filed_names_that_report_as_its_source(
    backends: Backends,
) -> None:
    """PT-30 (BR-U4-56): the revenue of FY2024 as the FY2025 report filed it: the card
    names the FY2025 report as the source, links to its filing, and opens it on request."""
    turn = answered_turn(
        p.answer(
            figures=[
                p.figure_row("Revenue", 2024, "$391.0 billion", REV_24_IN_25, source_report=2025)
            ]
        ),
        p.sources([p.figure_item(REV_24_IN_25)], figure_marks=[p.figure_mark()]),
    )
    kit = backends.sample()
    at, _client = page_on(
        kit,
        turns=(turn,),
        selected_ticker="AAPL",
        selected_years=(2025,),
        active_document=DocumentRef("AAPL", 2024),
    )
    figure = kit.client.get(f"/api/figures/{REV_24_IN_25}").json()
    assert (figure["fiscal_year"], figure["source_fiscal_year"]) == (2024, 2025)

    click(at, "cite-0-f0-0")

    assert not at.exception
    fields = pieces(_markup(at)[0])
    assert fields[fields.index(texts.FIELD_YEAR) + 1] == "FY2024 (ended Sep 28, 2024)"
    assert fields[fields.index(texts.FIELD_SOURCE_REPORT) + 1] == FY2025
    assert fields[fields.index(texts.FIELD_VALUE) + 1] == "391,035,000,000 USD"
    assert fields[fields.index(texts.FIELD_PERIOD) + 1] == "Oct 1, 2023 to Sep 28, 2024"
    assert texts.FIGURE_FILED_IN.format(label=FY2025) in shown(_card(at))
    assert links(at)["card-filing"] == figure["filing_url"]
    assert links(at)["card-filing"] == kit.client.get("/api/reports/AAPL/2025").json()["filing_url"]
    assert state_of(at).active_document == DocumentRef("AAPL", 2024)

    click(at, "card-source-report")

    assert state_of(at).active_document == DocumentRef("AAPL", 2025)
    assert state_of(at).selected_years == (2025,) and state_of(at).card is not None


def test_pt_30_a_figure_that_the_backend_located_is_shown_at_its_row(backends: Backends) -> None:
    """PT-30 (BR-U4-49, BR-U4-76; the part of priority 2): when the backend locates the
    row of a filed figure, the same click also opens the report at that row, and the card
    says that the row matches. The page takes the place from the backend and finds nothing
    itself."""
    kit, at, client = _statement(backends)
    place = kit.client.get(f"/api/figures/{QUARTZ_REVENUE}/location").json()
    assert place["located"] is True and place["evidence_id"] == STATEMENT_ID
    row, cell = place["row"], place["cell"]

    click(at, "cite-0-f1-0")

    assert not at.exception
    assert state_of(at).card == CardRef("figure", QUARTZ_REVENUE, 0, figure_row=1)
    assert card_title(at) == "Evidence [2] - Filed figure"
    path, query, fragment = address(at.session_state["viewer_url"])
    assert path == "/api/reports/QQQ/2030/document" and fragment == f"p-{STATEMENT_ID}"
    assert query == {
        "evidence_id": STATEMENT_ID,
        "row": f"{row['start']}-{row['end']}",
        "cell": f"{cell['start']}-{cell['end']}",
        "n": "1",
    }
    said = shown(_card(at))
    assert texts.FIGURE_LOCATED in said and texts.FIGURE_NOT_LOCATED not in said
    assert f"/api/figures/{QUARTZ_REVENUE}/location" in client.sent("GET")
    document = _document(kit, at)
    assert document.status_code == 200 and document.text.count("<mark>1,250</mark>") == 1


# --- PT-31 ----------------------------------------------------------------------------------


def test_pt_31_a_calculation_opens_its_card_and_an_operand_opens_its_own_card(
    backends: Backends,
) -> None:
    """PT-31 (BR-U4-58, BR-U4-76): the card shows the formula as U2 wrote it, the result as
    the answer shows it, and each operand with its value as recorded, its label, and its
    fiscal year. The viewer does not move. A click on an operand opens the card of that
    source."""
    kit, at, client = _rich(backends)
    turn = state_of(at).turns[0]
    assert isinstance(turn, Turn) and turn.sources is not None and turn.answer is not None
    recorded = turn.sources.calculations[CALCULATION]
    row = turn.answer.figures[1]
    assert (row.source_id, row.display_value, row.unit) == (CALCULATION, "24.4%", "%")
    url_before = at.session_state["viewer_url"]

    click(at, CITE_CALCULATION_ROW)

    assert not at.exception
    assert state_of(at).card == CardRef("calculation", CALCULATION, 0, figure_row=1)
    assert card_title(at) == "Evidence [2] - Calculation"
    assert pieces(_markup(at)[0]) == [
        texts.FIELD_ID,
        CALCULATION,
        texts.CALC_FORMULA,
        recorded.formula,
        texts.CALC_RESULT,
        row.display_value,
        texts.COL_UNIT,
        row.unit,
    ]
    assert recorded.formula == row.formula and "101050000000 / " in recorded.formula
    said = shown(_card(at))
    assert texts.CALC_SAYS in said and texts.CALC_INPUTS in said
    assert texts.CALC_NO_INPUTS not in said and texts.CALC_BASED_ON_QUOTED not in said
    assert with_class(_card(at), "rt-number") == ["101,050,000,000", "414,530,000,000"]
    assert [operand.value_text for operand in recorded.operands] == [
        "101,050,000,000",
        "414,530,000,000",
    ]
    labels = [turn.sources.items[operand.source_id].label for operand in recorded.operands]
    assert [text for text in said if text.endswith(", FY2025")] == [
        f"{label}, FY2025" for label in labels
    ]
    # The number of the citation where the answer cites the operand, and words where not.
    assert at.button(key="operand-0").label == texts.CALC_OPEN_INPUT
    assert at.button(key="operand-1").label == "1" == at.button(key=CITE_FIGURE).label
    # The document does not move for a calculation.
    assert state_of(at).active_document == DocumentRef("AAPL", 2025)
    assert address(at.session_state["viewer_url"])[0] == address(url_before)[0]
    assert address(at.session_state["viewer_url"])[2] == address(url_before)[2] == ""
    # Nothing was computed or asked for: the details came with the answer line.
    assert not [path for path in client.sent("GET") if "CALC" in path]

    click(at, "operand-0")

    assert not at.exception
    assert state_of(at).card == CardRef("figure", NETINC25, 0)
    assert card_title(at) == "Evidence - Filed figure"
    fields = pieces(_markup(at)[0])
    assert fields[fields.index(texts.FIELD_VALUE) + 1] == "101,050,000,000 USD"
    assert fields[fields.index(texts.FIELD_ID) + 1] == NETINC25

    click(at, "viewer-back")
    click(at, "operand-1")

    assert state_of(at).card == CardRef("figure", REV25, 0)
    assert card_title(at) == "Evidence [1] - Filed figure"


def test_pt_31_a_calculation_cited_in_a_sentence_shows_the_result_as_the_answer_shows_it(
    backends: Backends,
) -> None:
    """PT-31 (BR-U4-58, BR-U4-60): opened from a sentence, the card shows the same formula
    and the result that the figure row of the answer shows for this calculation, not
    another form of the number."""
    _kit, at, _client = _rich(backends)
    turn = state_of(at).turns[0]
    assert isinstance(turn, Turn) and turn.sources is not None
    recorded = turn.sources.calculations[CALCULATION]

    click(at, CITE_CALCULATION)

    assert not at.exception
    assert state_of(at).card == CardRef("calculation", CALCULATION, 0)
    assert pieces(_markup(at)[0]) == [
        texts.FIELD_ID,
        CALCULATION,
        texts.CALC_FORMULA,
        recorded.formula,
        texts.CALC_RESULT,
        "24.4%",
        texts.COL_UNIT,
        "%",
    ]
    assert recorded.result not in "".join(shown(_card(at)))
    assert [button.key for button in _card(at).button] == ["operand-0", "operand-1", "card-close"]


def test_pt_31_without_the_details_the_card_shows_the_formula_of_the_row_and_says_so(
    backends: Backends,
) -> None:
    """PT-31 (BR-U4-58): when the sources hold no details of the calculation, the card
    shows the formula of the figure row and says that the inputs cannot be listed."""
    formula = "percent_of = FY2025 Net income / FY2025 Revenue x 100"
    turn = answered_turn(
        p.answer(
            figures=[
                p.figure_row(
                    "Net income share", 2025, "24.4%", CALCULATION, unit="%", formula=formula
                )
            ]
        ),
        p.sources(
            [p.calculation_item(CALCULATION)], figure_marks=[p.figure_mark()], complete=False
        ),
    )
    kit = backends.sample()
    at, _client = page_on(kit, turns=(turn,), selected_ticker="AAPL", selected_years=(2025,))
    assert texts.SOURCES_INCOMPLETE in shown(at.main)

    click(at, "cite-0-f0-0")

    assert not at.exception
    assert pieces(_markup(at)[0]) == [
        texts.FIELD_ID,
        CALCULATION,
        texts.CALC_FORMULA,
        formula,
        texts.CALC_RESULT,
        "24.4%",
        texts.COL_UNIT,
        "%",
    ]
    said = shown(_card(at))
    assert texts.CALC_NO_INPUTS in said and texts.CALC_SAYS not in said
    assert [button.key for button in _card(at).button] == ["card-close"]


# --- PT-32 ----------------------------------------------------------------------------------


def test_pt_32_no_click_on_a_citation_or_on_a_report_changes_the_selection_or_the_conversation(
    backends: Backends,
) -> None:
    """PT-32 (BR-U4-68): after each click on a citation, an operand, a report name, a year
    of the viewer, a section, Previous, Next, Back, and Close, the selection, the
    conversation ID, and the turns are the same; no question and no ``DELETE`` was sent;
    and the next question continues the same conversation at the backend."""
    kit, at, client = _rich(backends, *revenue_script())
    before = _selection(at)
    conversation = state_of(at).conversation_id
    assert before[:2] == ("AAPL", (2025,)) and conversation is not None

    actions = [
        lambda: click(at, CITE_QUOTE),
        lambda: click(at, CITE_FIGURE),
        lambda: click(at, CITE_CALCULATION),
        lambda: click(at, "operand-0"),
        lambda: click(at, "open-AAPL-2024"),
        lambda: at.radio(key="viewer-year").set_value(2025).run(),
        lambda: at.selectbox(key="viewer-section").select(5).run(),
        lambda: click(at, "viewer-next"),
        lambda: click(at, "viewer-previous"),
        lambda: click(at, CITE_PASSAGE),
        lambda: click(at, "viewer-back"),
        lambda: click(at, "viewer-back"),
        lambda: click(at, CITE_QUOTED_FIGURE),
        lambda: click(at, "card-close"),
    ]
    places = []
    for number, action in enumerate(actions):
        action()
        assert not at.exception, number
        assert _selection(at) == before, number
        assert at.checkbox(key="tick-AAPL-2025").value is True, number
        assert at.checkbox(key="tick-AAPL-2024").value is False, number
        places.append(repr((state_of(at).active_document, state_of(at).viewer_target)))
    assert len(set(places)) > 5  # the viewer did move
    assert client.sent("POST") == ["/api/questions"] and client.sent("DELETE") == []
    assert len(kit.model.calls) == 4
    assert kit.runtime.registry is not None and kit.runtime.registry.get(conversation) is not None

    ask(at, "What was revenue?")

    assert client.asked[1].conversation_id == conversation
    assert client.asked[1].fiscal_years == (2025,)
    assert state_of(at).conversation_id == conversation


# --- PT-33, PT-34 ---------------------------------------------------------------------------


def test_pt_33_in_a_comparison_a_citation_of_the_other_year_opens_the_report_of_that_year(
    backends: Backends,
) -> None:
    """PT-33 (BR-U4-89): the viewer shows the FY2029 report; the citation of the FY2031
    passage opens the FY2031 report at that passage, and the library marks it as read."""
    kit = backends.written(REPORTS)
    first, second = "QQQ-FY2029-ITEM7-0000", "QQQ-FY2031-ITEM7-0000"
    kit.model.items.extend(
        [
            tool_calls(read("Item 7", 2029), read("Item 7", 2031)),
            answer_message(
                make_answer(answer=[sentence("Sales rose in the year.", first, second)])
            ),
        ]
    )
    at, _client = page_on(kit)
    tick(at, "QQQ", 2029, 2031)
    ask(at, "How did sales change?")
    assert state_of(at).active_document == DocumentRef("QQQ", 2029)
    assert [at.button(key=key).label for key in cite_keys(at)] == ["1 - FY2029", "2 - FY2031"]

    click(at, "cite-0-s0-1")

    assert not at.exception
    assert state_of(at).active_document == DocumentRef("QQQ", 2031)
    path, query, fragment = address(at.session_state["viewer_url"])
    assert path == "/api/reports/QQQ/2031/document"
    assert (query["evidence_id"], fragment) == (second, f"p-{second}")
    document = _document(kit, at)
    assert document.status_code == 200 and f'id="p-{second}"' in document.text
    assert at.radio(key="viewer-year").value == 2031
    assert with_class(parent_of(at, at.button(key="open-QQQ-2031")), "rt-reading") == ["reading"]
    assert with_class(at.sidebar, "rt-reading") == ["reading"]
    assert f"{QUARTZ} - Form 10-K - FY2031 (ended Jan 31, 2031)" in shown(at.main)
    assert state_of(at).selected_years == (2029, 2031)

    click(at, "cite-0-s0-0")

    assert state_of(at).active_document == DocumentRef("QQQ", 2029)
    assert address(at.session_state["viewer_url"])[0] == "/api/reports/QQQ/2029/document"


def test_pt_34_a_citation_of_a_turn_for_another_selection_still_opens_its_source(
    backends: Backends,
) -> None:
    """PT-34 (BR-U4-90): the turn was answered for FY2025; the selection is FY2024 now and
    the backend has cleared the conversation. The passage and the filed figure are still
    read from the library by their ID, and the details of the calculation are kept with
    the turn. The selection stays as it is."""
    kit, at, client = _rich(backends)
    conversation = state_of(at).conversation_id
    assert conversation is not None
    tick(at, "AAPL", 2024)
    untick(at, "AAPL", 2025)
    click(at, "open-AAPL-2024")
    assert state_of(at).selected_years == (2024,)
    assert client.sent("DELETE") == [f"/api/conversations/{conversation}"]
    assert kit.runtime.registry is not None and kit.runtime.registry.get(conversation) is None
    quote = first_words(kit)

    click(at, CITE_QUOTE)

    assert not at.exception
    assert state_of(at).active_document == DocumentRef("AAPL", 2025)
    assert card_title(at) == "Evidence [3] - Passage"
    assert f"<mark>{escape(quote)}</mark>" in _passage_markup(at)
    document = _document(kit, at)
    assert document.status_code == 200 and f"<mark>{escape(quote)}</mark>" in document.text

    click(at, CITE_FIGURE)

    assert card_title(at) == "Evidence [1] - Filed figure"
    assert "414,530,000,000 USD" in pieces(_markup(at)[0])

    click(at, CITE_CALCULATION_ROW)

    assert not at.exception
    assert card_title(at) == "Evidence [2] - Calculation"
    assert with_class(_card(at), "rt-number") == ["101,050,000,000", "414,530,000,000"]
    assert texts.CALC_SAYS in shown(_card(at))
    state = state_of(at)
    assert (state.selected_ticker, state.selected_years) == ("AAPL", (2024,))
    assert state.conversation_id is None and len(client.asked) == 1
    assert f"Using: {COMPANY} (AAPL) - FY2024 - Single-Year" in shown(at.main)


# --- PT-35 ----------------------------------------------------------------------------------


def test_pt_35_back_restores_the_document_and_the_place_before_the_click(
    backends: Backends,
) -> None:
    """PT-35 (BR-U4-70): the FY2024 report is open at its third section; a citation moves
    the viewer to the FY2025 report; Back returns it to the FY2024 report at that section,
    and closes the card that the click opened. A second Back goes to the place before."""
    kit, at, _client = _rich(backends)
    assert at.button(key="viewer-back").disabled and state_of(at).viewer_history == ()
    click(at, "open-AAPL-2024")
    at.selectbox(key="viewer-section").select(3).run()
    before = state_of(at)
    assert before.active_document == DocumentRef("AAPL", 2024)
    assert before.viewer_target == ViewerTarget(section_index=3) and before.card is None
    address_before = address(at.session_state["viewer_url"])
    assert address_before[0] == "/api/reports/AAPL/2024/document" and address_before[2] == "s-3"

    click(at, CITE_QUOTE)

    assert state_of(at).active_document == DocumentRef("AAPL", 2025)
    assert state_of(at).card is not None and not at.button(key="viewer-back").disabled
    assert at.button(key="viewer-back").label == texts.BACK

    click(at, "viewer-back")

    assert not at.exception
    state = state_of(at)
    assert state.active_document == before.active_document
    assert state.viewer_target == before.viewer_target
    assert state.card is None and not has_area(at, "card")
    path, query, fragment = address(at.session_state["viewer_url"])
    assert (path, fragment) == (address_before[0], address_before[2])
    assert "evidence_id" not in query and "mark" not in query
    assert at.selectbox(key="viewer-section").value == 3
    assert at.radio(key="viewer-year").value == 2024
    assert _document(kit, at).status_code == 200
    assert (state.selected_years, state.conversation_id) == (
        before.selected_years,
        before.conversation_id,
    )

    click(at, "viewer-back")

    assert state_of(at).active_document == DocumentRef("AAPL", 2025)
    assert state_of(at).viewer_target is None
    assert at.button(key="viewer-back").disabled and state_of(at).viewer_history == ()


def test_pt_35_back_returns_to_the_evidence_before(backends: Backends) -> None:
    """PT-35 (BR-U4-70): after two citations Back shows the card and the place of the
    first one again."""
    _kit, at, _client = _rich(backends)
    click(at, CITE_QUOTE)
    first = state_of(at)
    first_card = shown(_card(at))

    click(at, CITE_FIGURE)
    assert state_of(at).card == CardRef("figure", REV25, 0)

    click(at, "viewer-back")

    assert not at.exception
    state = state_of(at)
    assert state.card == first.card == CardRef("passage", ITEM7_25, 0, quote=0)
    assert (state.active_document, state.viewer_target) == (
        first.active_document,
        first.viewer_target,
    )
    assert shown(_card(at)) == first_card
    path, query, fragment = address(at.session_state["viewer_url"])
    assert {**query, "n": ""} == {**address(first.viewer_url or "")[1], "n": ""}
    assert fragment == f"p-{ITEM7_25}"


# --- PT-36 ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("missing", "item", "kind"),
    [
        (
            "AAPL-FY2025-ITEM7-0099",
            p.passage_item("AAPL-FY2025-ITEM7-0099", found=False),
            "Passage",
        ),
        (
            "AAPL-FIG-REV-FY1999-R1999",
            p.figure_item("AAPL-FIG-REV-FY1999-R1999", found=False),
            "Filed figure",
        ),
    ],
    ids=["EVIDENCE_NOT_FOUND", "FIGURE_NOT_FOUND"],
)
def test_pt_36_a_source_that_the_library_does_not_hold_gives_the_missing_card(
    backends: Backends, missing: str, item: Any, kind: str
) -> None:
    """PT-36 (BR-U4-55, BR-U4-94): the real backend answers "not found" for the cited ID.
    The card says "Evidence not found" with the ID and nothing else, the document does not
    move, no exception is shown (state 8), and the rest of the page goes on working."""
    kit = backends.sample(revenue_script())
    turn = answered_turn(
        p.answer(sentences=[p.sentence("A statement with two sources.", missing, ITEM7_25)]),
        p.sources([item, p.passage_item(ITEM7_25)]),
    )
    at, client = page_on(
        kit,
        turns=(turn,),
        selected_ticker="AAPL",
        selected_years=(2025,),
        active_document=DocumentRef("AAPL", 2024),
    )
    url_before = at.session_state["viewer_url"]
    folder = "evidence" if kind == "Passage" else "figures"
    answer = kit.client.get(f"/api/{folder}/{missing}")
    assert answer.status_code == 404 and answer.json()["error"]["code"].endswith("_NOT_FOUND")

    click(at, "cite-0-s0-0")

    assert not at.exception and not at.error
    assert f"/api/{folder}/{missing}" in client.sent("GET")
    assert card_title(at) == f"Evidence [1] - {kind}"
    assert shown(_card(at)) == [texts.EVIDENCE_NOT_FOUND, missing, texts.EVIDENCE_GONE]
    assert texts.EVIDENCE_NOT_FOUND == "Evidence not found"
    assert [button.key for button in _card(at).button] == ["card-close"]
    assert not _card(at).toggle and "card-filing" not in links(at) and not _card(at).get("code")
    assert at.session_state["page_state"] == transitions.STATE_NO_EVIDENCE
    assert state_of(at).active_document == DocumentRef("AAPL", 2024)
    assert address(at.session_state["viewer_url"])[0] == address(url_before)[0]
    assert address(at.session_state["viewer_url"])[2] == ""

    # The page goes on working: another citation opens, and a question is answered.
    click(at, "cite-0-s0-1")
    assert card_title(at) == "Evidence [2] - Passage"
    assert at.session_state["page_state"] == transitions.STATE_EVIDENCE
    ask(at, "What was revenue?")
    assert not at.exception and len(state_of(at).turns) == 2 and len(kit.model.calls) == 2


# --- PT-37, PT-38 ---------------------------------------------------------------------------


def _notes_page(backends: Backends, cited: str) -> tuple[Any, Any, Any]:
    """The statement library with a turn that cites one of its three notes."""
    kit = backends.written(STATEMENT_REPORTS, statement_figures())
    turn = answered_turn(
        p.answer(sentences=[p.sentence("The note says so.", cited)]),
        p.sources([p.passage_item(cited, section="Item 8, Note 1", title="Notes")]),
        ticker="QQQ",
        years=(2030,),
    )
    at, client = page_on(kit, turns=(turn,), selected_ticker="QQQ", selected_years=(2030,))
    click(at, "cite-0-s0-0")
    assert not at.exception
    return kit, at, client


@pytest.mark.parametrize(
    ("position", "expected"),
    [
        (1, [texts.CONTEXT_BEFORE, NOTES[0], texts.CONTEXT_AFTER, NOTES[2]]),
        (0, [texts.CONTEXT_FIRST, texts.CONTEXT_AFTER, NOTES[1]]),
        (2, [texts.CONTEXT_BEFORE, NOTES[1], texts.CONTEXT_LAST]),
    ],
    ids=["a passage in the middle", "the first passage", "the last passage"],
)
def test_pt_37_on_request_the_card_shows_the_passage_before_and_the_passage_after(
    backends: Backends, position: int, expected: list[str]
) -> None:
    """PT-37 (BR-U4-54): the neighbours of the cited passage in its section are asked for
    and shown only on request; a neighbour that does not exist is not shown, and the card
    says that the passage is the first or the last of its section."""
    cited = NOTE_IDS[position]
    kit, at, client = _notes_page(backends, cited)
    context_path = f"/api/evidence/{cited}/context"
    toggle = at.toggle(key="card-context")
    assert toggle.label == texts.SHOW_CONTEXT and toggle.value is False
    before = shown(_card(at))
    assert NOTES[position] in before and not set(expected) & set(before)
    assert context_path not in client.sent("GET")

    at.toggle(key="card-context").set_value(True).run()

    assert not at.exception
    assert state_of(at).card_context is True and context_path in client.sent("GET")
    said = shown(_card(at))
    start = said.index(texts.MARK_WHOLE) + 1
    assert said[start : start + len(expected)] == expected
    neighbours = kit.client.get(context_path).json()
    assert (neighbours["before"] or {}).get("text") == (NOTES[position - 1] if position else None)
    assert (neighbours["after"] or {}).get("text") == (
        NOTES[position + 1] if position < 2 else None
    )
    # The neighbours are plain text, and only the cited passage carries the teal line.
    assert len(with_class(_card(at), "rt-plain")) == len(set(expected) & set(NOTES))
    assert text_of(_passage_markup_first(at)) == NOTES[position]

    at.toggle(key="card-context").set_value(False).run()

    assert shown(_card(at)) == before and state_of(at).card_context is False


def _passage_markup_first(at: Any) -> str:
    return next(body for body in _markup(at) if body.startswith('<div class="rt-passage">'))


def test_pt_38_the_passage_card_offers_one_plain_line_with_the_source_details(
    backends: Backends,
) -> None:
    """PT-38 (BR-U4-59): company, form, fiscal year with end date, section, evidence ID,
    and filing URL in one line of a code block, which Streamlit shows with a copy control;
    and the link to the filing beside it."""
    kit, at, _client = _rich(backends)
    evidence = _evidence(kit, ITEM7_25)

    click(at, CITE_QUOTE)

    (line,) = _card(at).get("code")
    assert line.value == (
        f"{COMPANY} | Form 10-K | {FY2025} | Item 7 - {evidence['section_title']} | "
        f"{ITEM7_25} | {evidence['filing_url']}"
    )
    assert "\n" not in line.value and line.value.count(" | ") == 5
    assert line.proto.language in ("", "plaintext", "text")
    assert texts.SOURCE_LINE in shown(_card(at))
    assert links(at)["card-filing"] == evidence["filing_url"]
    assert line.value.endswith(links(at)["card-filing"])


def test_pt_38_the_source_line_of_a_written_library_adds_the_end_date_to_the_label(
    backends: Backends,
) -> None:
    """PT-38 (BR-U4-59): a label of the library without a date gets the end date of the
    report in English, so the line always names the fiscal year with its end date."""
    kit, at, _client = _notes_page(backends, NOTE_IDS[1])

    (line,) = _card(at).get("code")
    assert line.value == (
        f"{QUARTZ} | Form 10-K | FY2030 (ended Dec 31, 2030) | Item 8, Note 1 - Notes | "
        f"{NOTE_IDS[1]} | https://www.sec.gov/Archives/QQQ/2030"
    )
    assert kit.client.get("/api/reports/QQQ/2030").json()["fiscal_year_label"] == "FY2030"


def test_pt_38_the_figure_card_offers_the_line_with_the_filed_label(backends: Backends) -> None:
    """PT-38 (BR-U4-59): for a filed figure the line holds the filed label in the place of
    the section, the figure ID, and the URL of the filing that filed the value."""
    kit, at, _client = _rich(backends)
    figure = kit.client.get(f"/api/figures/{REV25}").json()

    click(at, CITE_FIGURE)

    (line,) = _card(at).get("code")
    assert line.value == (
        f"{COMPANY} | Form 10-K | {FY2025} | {figure['filed_label']} | {REV25} | "
        f"{figure['filing_url']}"
    )
    assert "\n" not in line.value
    assert links(at)["card-filing"] == figure["filing_url"]


# --- PT-39 ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "is_link"),
    [
        ("https://www.sec.gov/Archives/edgar/data/1/q-2031.htm", True),
        ("https://example.test/filings/q-2031.htm", False),
        ("http://www.sec.gov/Archives/edgar/data/1/q-2031.htm", False),
        ("https://www.sec.gov.example.test/q-2031.htm", False),
        ("javascript:alert(1)//https://www.sec.gov/", False),
    ],
    ids=["sec.gov", "another site", "not https", "a host that only starts alike", "a script"],
)
def test_pt_39_the_card_and_the_toolbar_link_to_the_stored_filing_url_only_on_sec_gov(
    backends: Backends, url: str, is_link: bool
) -> None:
    """PT-39 (BR-U4-41): the link is the filing URL that the library stores, in the toolbar
    of the viewer and in the card. A value that does not start with
    ``https://www.sec.gov/`` is shown as text and never as a link."""
    reports = [ReportSpec("QQQ", QUARTZ, 2031, SECTIONS, filing_url=url)]
    kit = backends.written(reports)
    cited = kit.library.id_of("QQQ", 2031, "Item 7")
    turn = answered_turn(
        p.answer(sentences=[p.sentence("Sales rose in the year.", cited)]),
        p.sources([p.passage_item(cited)]),
        ticker="QQQ",
        years=(2031,),
    )
    at, _client = page_on(kit, turns=(turn,), selected_ticker="QQQ", selected_years=(2031,))

    click(at, "cite-0-s0-0")

    assert not at.exception
    assert kit.client.get("/api/reports/QQQ/2031").json()["filing_url"] == url
    assert _evidence(kit, cited)["filing_url"] == url
    as_text = texts.FILING_ADDRESS.format(url=url)
    viewer = area(at, theme.KEY_VIEWER)
    if is_link:
        assert links(at) == {"viewer-filing": url, "card-filing": url}
        assert [item.proto.label for item in at.get("link_button")] == [texts.OPEN_SEC] * 2
        assert as_text not in shown(viewer)
    else:
        assert links(at) == {} and not at.get("link_button")
        assert shown(viewer).count(as_text) == 2 and as_text in shown(_card(at))
        # The value is text of the page and nothing that a browser follows.
        bodies_with_url = [item.body for item in viewer.html if escape(url) in item.body]
        assert len(bodies_with_url) == 2
        assert not any("href" in body or "<a" in body for body in bodies_with_url)
    assert texts.OPEN_SEC == "Open the original filing on sec.gov"


# --- PT-40 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["frame", "text"])
def test_pt_40_the_card_shows_the_passage_with_its_highlight_by_itself(
    backends: Backends, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """PT-40 (BR-U4-52, BR-U4-98): the card is built of Streamlit elements and holds the
    text of the passage with the quote marked. It is the same with the frame and with the
    frame switched off, where the page draws no frame at all."""
    monkeypatch.setenv(VIEWER_MODE_VARIABLE, mode)
    kit, at, _client = _rich(backends)
    quote = first_words(kit)
    evidence = _evidence(kit, ITEM7_25)

    click(at, CITE_QUOTE)

    assert not at.exception
    card = _card(at)
    assert card.type == "expander" and card.proto.expanded
    assert _passage_markup(at) == (
        f'<div class="rt-passage"><mark>{escape(quote)}</mark>'
        f"{escape(evidence['text'][len(quote) :])}</div>"
    )
    assert texts.MARK_QUOTE in shown(card)
    assert card_title(at) == "Evidence [3] - Passage"
    assert boxes(at, "error") == []
    if mode == "text":
        assert frames(at) == [] and at.session_state["viewer_url"] is None
        assert texts.TEXT_MODE in shown(area(at, theme.KEY_VIEWER))
    else:
        assert len(frames(at)) == 1 and texts.TEXT_MODE not in shown(at.main)
    # No element of the card is a frame or needs one.
    assert {node.type for node in walk(card)} <= {
        "html",
        "toggle",
        "code",
        "link_button",
        "button",
    }
