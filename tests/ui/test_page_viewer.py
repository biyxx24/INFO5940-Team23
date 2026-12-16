"""Page tests of the Document Viewer: PT-41 to PT-45 and PT-55 to PT-57.

``AppTest`` draws no frame. The address that the page gives to the frame is read from the
page and is then requested from the real backend by the test, so the anchors and the marks
that a browser would show are checked on the real document page.
"""

from __future__ import annotations

import dataclasses
import re
from html import escape
from typing import Any

import pytest

from reporttrace.api.schemas import Span
from reporttrace.ui import state as transitions
from reporttrace.ui import texts, theme
from reporttrace.ui.client import VIEWER_MODE_VARIABLE
from reporttrace.ui.state import DocumentRef, ViewerTarget
from tests.fakes import page as p
from tests.ui.support import (
    CITE_QUOTE,
    ITEM7_25,
    NOTE_IDS,
    NOTES,
    QUARTZ,
    RAIL,
    REPORTS,
    STATEMENT,
    STATEMENT_ID,
    STATEMENT_REPORTS,
    Backends,
    address,
    answered_turn,
    area,
    ask,
    boxes,
    click,
    first_words,
    frames,
    links,
    main_areas,
    nodes,
    page_on,
    parent_of,
    plain,
    rich_script,
    shown,
    state_of,
    statement_figures,
    text_of,
    tick,
    with_class,
)

COMPANY = "Sample Company Inc."


def _viewer(at: Any) -> Any:
    return area(at, theme.KEY_VIEWER)


def _document(kit: Any, at: Any) -> Any:
    (frame,) = frames(at)
    assert frame == at.session_state["viewer_url"]
    return kit.client.get(frame)


def _reading(at: Any) -> list[str]:
    """The keys of the report names that carry the mark "reading"."""
    return [
        button.key
        for button in at.sidebar.button
        if with_class(parent_of(at, button), "rt-reading") == [texts.REPORT_READING]
    ]


def _without_style(document: str) -> str:
    return re.sub(r"<style>.*?</style>", "", document, flags=re.DOTALL)


# --- PT-41 ----------------------------------------------------------------------------------


def test_pt_41_the_text_mode_shows_the_cited_passage_and_its_neighbours_and_no_frame(
    backends: Backends, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PT-41 (BR-U4-98): with ``REPORTTRACE_VIEWER_MODE=text`` the viewer shows the cited
    passage between the passage before and the passage after, as Streamlit elements, with
    the section list above them. The page draws no frame and keeps no address for one."""
    monkeypatch.setenv(VIEWER_MODE_VARIABLE, "text")
    kit = backends.written(STATEMENT_REPORTS, statement_figures())
    turn = answered_turn(
        p.answer(sentences=[p.sentence("The note says so.", NOTE_IDS[1])]),
        p.sources([p.passage_item(NOTE_IDS[1], section="Item 8, Note 1", title="Notes")]),
        ticker="QQQ",
        years=(2030,),
    )
    at, client = page_on(kit, turns=(turn,), selected_ticker="QQQ", selected_years=(2030,))

    click(at, "cite-0-s0-0")

    assert not at.exception and boxes(at, "error") == []
    assert state_of(at).active_document == DocumentRef("QQQ", 2030)
    assert frames(at) == [] and at.session_state["viewer_url"] is None
    assert "iframe" not in {node.type for node in nodes(at)}
    assert shown(_viewer(at))[-7:] == [
        texts.TEXT_MODE,
        texts.CONTEXT_BEFORE,
        NOTES[0],
        texts.TEXT_MODE_TARGET,
        NOTES[1],
        texts.CONTEXT_AFTER,
        NOTES[2],
    ]
    assert f"/api/evidence/{NOTE_IDS[1]}/context" in client.sent("GET")
    assert not [path for path in client.sent("GET") if path.endswith("/document")]
    sections = at.selectbox(key="viewer-section")
    assert sections.options == [
        "Item 7 - Discussion",
        "Item 8 - Financial Statements",
        "Item 8, Note 1 - Notes",
    ]
    assert sections.value == 3

    # The section list works without a frame too: the first passage of the section is shown.
    at.selectbox(key="viewer-section").select(2).run()

    assert not at.exception and frames(at) == []
    assert state_of(at).viewer_target == ViewerTarget(section_index=2)
    assert shown(_viewer(at))[-2:] == [texts.TEXT_MODE, STATEMENT]
    assert f"/api/evidence/{STATEMENT_ID}" in client.sent("GET")


def test_pt_41_the_text_mode_marks_the_quoted_words_of_the_cited_passage(
    backends: Backends, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PT-41 (BR-U4-98): the passage that the text mode shows carries the same validated
    mark as the frame would: exactly the words of the quote."""
    monkeypatch.setenv(VIEWER_MODE_VARIABLE, " TEXT ")
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, _client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "How much of revenue was net income?")
    quote = first_words(kit)
    stored = kit.client.get(f"/api/evidence/{ITEM7_25}").json()["text"]

    click(at, CITE_QUOTE)

    assert not at.exception and frames(at) == []
    *_before, label, passage = [item.body for item in _viewer(at).html]
    assert text_of(label) == texts.TEXT_MODE_TARGET
    assert passage == (
        f'<div class="rt-passage"><mark>{escape(quote)}</mark>{escape(stored[len(quote) :])}</div>'
    )
    assert text_of(passage) == stored


# --- PT-42 ----------------------------------------------------------------------------------


def test_pt_42_a_click_on_the_name_of_a_report_opens_it_and_changes_no_selection(
    backends: Backends,
) -> None:
    """PT-42 (BR-U4-68): the report opens in the viewer, also a report of another company
    that is not ticked; the library marks it as being read; what the AI may search, and
    the ticks, are the same; no request but reading requests is sent."""
    kit = backends.written(REPORTS)
    at, client = page_on(kit)
    tick(at, "QQQ", 2031)
    assert state_of(at).active_document == DocumentRef("QQQ", 2031)
    assert _reading(at) == ["open-QQQ-2031"]
    ticks = [box.value for box in at.checkbox]

    click(at, "open-RRR-2030")

    assert not at.exception
    state = state_of(at)
    assert state.active_document == DocumentRef("RRR", 2030) and state.viewer_target is None
    assert (state.selected_ticker, state.selected_years) == ("QQQ", (2031,))
    assert [box.value for box in at.checkbox] == ticks == [True, False, False, False]
    assert _reading(at) == ["open-RRR-2030"]
    assert with_class(at.sidebar, "rt-reading") == ["reading"]
    assert f"{RAIL} - Form 10-K - FY2030 (ended Dec 31, 2030)" in shown(_viewer(at))
    assert f"Using: {QUARTZ} (QQQ) - FY2031 - Single-Year" in shown(at.main)
    path, query, fragment = address(at.session_state["viewer_url"])
    assert (path, query, fragment) == ("/api/reports/RRR/2030/document", {"n": "0"}, "")
    document = _document(kit, at)
    assert document.status_code == 200 and escape(RAIL) in document.text
    assert "/api/reports/RRR/2030" in client.sent("GET")
    assert {verb for verb, _path in client.requests} == {"GET"}
    assert not at.chat_input(key="question").disabled

    click(at, "open-QQQ-2029")

    assert state_of(at).active_document == DocumentRef("QQQ", 2029)
    assert _reading(at) == ["open-QQQ-2029"] and state_of(at).selected_years == (2031,)


def test_pt_42_a_report_can_be_read_while_nothing_is_ticked(backends: Backends) -> None:
    """PT-42 (BR-U4-68): reading needs no selection: the report opens, nothing is ticked,
    and the input stays locked with the hint (state 2)."""
    kit = backends.sample()
    at, _client = page_on(kit)

    click(at, "open-AAPL-2024")

    assert not at.exception
    assert state_of(at).active_document == DocumentRef("AAPL", 2024)
    assert state_of(at).selected_years == () and [box.value for box in at.checkbox] == [False] * 2
    assert at.session_state["page_state"] == transitions.STATE_NO_REPORT
    assert at.chat_input(key="question").disabled
    assert _reading(at) == ["open-AAPL-2024"]
    assert _document(kit, at).status_code == 200


# --- PT-43 ----------------------------------------------------------------------------------


def test_pt_43_the_section_list_and_previous_and_next_set_the_anchor_of_the_section(
    backends: Backends,
) -> None:
    """PT-43 (BR-U4-42): the list holds the sections of the report in order, each with its
    title; a choice, Previous, and Next give the frame the anchor of that section, which
    the document page of the backend holds at the heading of the section."""
    kit = backends.sample()
    at, _client = page_on(kit)
    click(at, "open-AAPL-2025")
    report = kit.client.get("/api/reports/AAPL/2025").json()
    titles = [f"{section['section']} - {section['title']}" for section in report["sections"]]
    assert len(titles) == 9 and titles[1] == "Item 1 - Business"

    sections = at.selectbox(key="viewer-section")
    assert sections.label == texts.SECTION and sections.options == titles
    assert sections.value == 1
    assert at.button(key="viewer-previous").disabled and not at.button(key="viewer-next").disabled
    assert address(at.session_state["viewer_url"])[2] == ""

    at.selectbox(key="viewer-section").select(4).run()

    assert not at.exception
    assert state_of(at).viewer_target == ViewerTarget(section_index=4)
    path, query, fragment = address(at.session_state["viewer_url"])
    assert (path, fragment) == ("/api/reports/AAPL/2025/document", "s-4")
    assert "evidence_id" not in query
    document = _document(kit, at)
    assert document.status_code == 200
    assert f'<h2 id="s-4">{escape(titles[3], quote=True)}</h2>' in document.text
    assert "<mark" not in document.text

    click(at, "viewer-next")
    assert address(at.session_state["viewer_url"])[2] == "s-5"
    assert at.selectbox(key="viewer-section").value == 5

    click(at, "viewer-previous")
    click(at, "viewer-previous")
    assert address(at.session_state["viewer_url"])[2] == "s-3"
    assert at.selectbox(key="viewer-section").value == 3
    assert (at.button(key="viewer-previous").label, at.button(key="viewer-next").label) == (
        texts.PREVIOUS,
        texts.NEXT,
    )

    at.selectbox(key="viewer-section").select(9).run()
    assert address(at.session_state["viewer_url"])[2] == "s-9"
    assert at.button(key="viewer-next").disabled and not at.button(key="viewer-previous").disabled
    assert '<h2 id="s-9">' in _document(kit, at).text
    assert state_of(at).active_document == DocumentRef("AAPL", 2025)


# --- PT-44 ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("year", "title"),
    [
        (2030, f"{QUARTZ} - Form 10-K - Fiscal 2030 (ended Jun 29, 2030)"),
        (2031, f"{QUARTZ} - Form 10-K - FY2031 (ended Jan 31, 2031)"),
    ],
    ids=["a label of the company", "a general label"],
)
def test_pt_44_the_viewer_names_the_report_and_says_that_the_text_is_shown_as_stored(
    backends: Backends, year: int, title: str
) -> None:
    """PT-44 (BR-U4-41, BR-U4-42): the company, the form, and the fiscal year with its end
    date in English; the sentence that the text is shown as stored in the library; and the
    link to the filing URL that the library stores."""
    kit = backends.written(REPORTS)
    at, _client = page_on(kit)

    click(at, f"open-QQQ-{year}")

    assert not at.exception
    said = shown(_viewer(at))
    assert said[0] == texts.VIEWER_TITLE and title in said and texts.VIEWER_STORED in said
    assert texts.VIEWER_STORED == (
        "Text as stored in the ReportTrace library. The layout of the original filing is not shown."
    )
    assert texts.FORM_NAME == "Form 10-K"
    report = kit.client.get(f"/api/reports/QQQ/{year}").json()
    assert (report["company_name"], report["form"]) == (QUARTZ, "10-K")
    assert links(at) == {"viewer-filing": report["filing_url"]}
    assert report["filing_url"] == f"https://www.sec.gov/Archives/QQQ/{year}"
    # The document page of the backend names the same report.
    assert escape(QUARTZ) in _document(kit, at).text


def test_pt_44_a_label_that_holds_the_end_date_is_not_given_a_second_one(
    backends: Backends,
) -> None:
    """PT-44 (BR-U4-42): the label of the sample library already ends with its date."""
    at, _client = page_on(backends.sample())

    click(at, "open-AAPL-2024")

    assert not at.exception
    assert f"{COMPANY} - Form 10-K - FY2024 (ended Sep 28, 2024)" in shown(_viewer(at))
    assert not [text for text in shown(_viewer(at)) if text.count("ended Sep 28, 2024") > 1]


# --- PT-45 ----------------------------------------------------------------------------------


def test_pt_45_the_year_tabs_are_those_of_the_open_company_and_a_switch_changes_only_the_document(
    backends: Backends,
) -> None:
    """PT-45 (BR-U4-42, BR-U4-68): one tab for each fiscal year of the company of the open
    document, newest first, with the label of the company; the open year is the chosen
    one. A switch opens the other report and changes neither the selection nor a tick."""
    kit = backends.written(REPORTS)
    at, client = page_on(kit)
    tick(at, "QQQ", 2031)

    tabs = at.radio(key="viewer-year")
    assert tabs.label == texts.VIEWER_YEARS
    assert [plain(option) for option in tabs.options] == ["FY2031", "Fiscal 2030", "FY2029"]
    assert tabs.value == 2031
    ticks = [box.value for box in at.checkbox]

    at.radio(key="viewer-year").set_value(2029).run()

    assert not at.exception
    state = state_of(at)
    assert state.active_document == DocumentRef("QQQ", 2029)
    assert (state.selected_ticker, state.selected_years) == ("QQQ", (2031,))
    assert [box.value for box in at.checkbox] == ticks
    assert at.radio(key="viewer-year").value == 2029
    assert address(at.session_state["viewer_url"])[0] == "/api/reports/QQQ/2029/document"
    assert _document(kit, at).status_code == 200
    assert f"{QUARTZ} - Form 10-K - FY2029 (ended Jun 30, 2029)" in shown(_viewer(at))
    assert f"Using: {QUARTZ} (QQQ) - FY2031 - Single-Year" in shown(at.main)
    assert {verb for verb, _path in client.requests} == {"GET"}

    # The tabs follow the company of the open document, not the selected company.
    click(at, "open-RRR-2030")

    tabs = at.radio(key="viewer-year")
    assert [plain(option) for option in tabs.options] == ["FY2030"] and tabs.value == 2030
    assert state_of(at).selected_ticker == "QQQ"


# --- PT-55 (priority 2) ---------------------------------------------------------------------


def test_pt_55_a_search_lists_the_hits_of_the_open_report_and_a_click_opens_the_hit(
    backends: Backends,
) -> None:
    """PT-55 (BR-U4-120): the hits of the backend for the open report, each with its
    section and its words; a click opens the passage of the hit with the words marked, and
    the document page of the backend marks them."""
    kit = backends.written(STATEMENT_REPORTS, statement_figures())
    at, client = page_on(kit)
    click(at, "open-QQQ-2030")
    find = at.text_input(key="viewer-find-text")
    assert (find.label, find.help) == (texts.FIND, texts.FIND_HELP)

    at.text_input(key="viewer-find-text").set_value("NOTE").run()

    assert not at.exception
    found = kit.client.get("/api/reports/QQQ/2030/search", params={"q": "NOTE"}).json()
    assert [hit["evidence_id"] for hit in found["hits"]] == list(NOTE_IDS)
    assert "/api/reports/QQQ/2030/search" in client.sent("GET")
    hits = [button for button in at.button if button.key.startswith("hit-")]
    assert [plain(button.label) for button in hits] == [f"Item 8, Note 1: {note}" for note in NOTES]
    assert texts.FIND_COUNT.format(count=3) in shown(_viewer(at))
    assert texts.FIND_TRUNCATED.format(count=3) not in shown(_viewer(at))
    second = found["hits"][1]
    selection = (state_of(at).selected_ticker, state_of(at).selected_years)

    click(at, "hit-1")

    assert not at.exception
    state = state_of(at)
    assert state.viewer_target == ViewerTarget(
        evidence_id=NOTE_IDS[1], mark=Span.model_validate(second["span"])
    )
    assert state.viewer_find == "NOTE" and state.active_document == DocumentRef("QQQ", 2030)
    assert (state.selected_ticker, state.selected_years) == selection == (None, ())
    path, query, fragment = address(at.session_state["viewer_url"])
    assert path == "/api/reports/QQQ/2030/document" and fragment == f"p-{NOTE_IDS[1]}"
    assert query == {
        "evidence_id": NOTE_IDS[1],
        "mark": f"{second['span']['start']}-{second['span']['end']}",
        "n": "1",
        "find": "NOTE",
    }
    assert NOTES[1][second["span"]["start"] : second["span"]["end"]] == "note"
    document = _document(kit, at)
    assert document.status_code == 200 and "Second <mark>note</mark> about taxes." in document.text
    assert not at.button(key="viewer-back").disabled


@pytest.mark.parametrize(
    ("typed", "said", "asked"),
    [
        ("n", texts.FIND_LENGTH, False),
        ("x" * 101, texts.FIND_LENGTH, False),
        ("zebra", texts.FIND_NONE, True),
        ("older", texts.FIND_NONE, True),
    ],
    ids=["one character", "101 characters", "words of no report", "words of another report"],
)
def test_pt_55_a_search_that_is_too_short_or_finds_nothing_says_so(
    backends: Backends, typed: str, said: str, asked: bool
) -> None:
    """PT-55 (BR-U4-120): a text outside 2 to 100 characters is not sent; a text that the
    open report does not hold gives no hit, also when another report of the company holds
    it."""
    kit = backends.written(STATEMENT_REPORTS, statement_figures())
    at, client = page_on(kit)
    click(at, "open-QQQ-2030")

    at.text_input(key="viewer-find-text").set_value(typed).run()

    assert not at.exception and boxes(at, "error") == []
    assert said in shown(_viewer(at))
    assert not [button for button in at.button if button.key.startswith("hit-")]
    assert ("/api/reports/QQQ/2030/search" in client.sent("GET")) is asked
    if typed == "older":
        other = kit.client.get("/api/reports/QQQ/2029/search", params={"q": typed}).json()
        assert len(other["hits"]) == 1


# --- PT-56, PT-57 (priority 2) --------------------------------------------------------------


def test_pt_56_zoom_and_fit_change_the_address_of_the_frame_and_nothing_else(
    backends: Backends,
) -> None:
    """PT-56 (BR-U4-121): the size of the text and the fit to the width add one parameter
    each to the address of the frame. The document, the place, the marks, the card, and
    the rest of the state are the same, and the document page of the backend differs in
    its style only, never in its text."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, _client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "How much of revenue was net income?")
    click(at, CITE_QUOTE)
    before = state_of(at)
    assert before.viewer_url is not None
    path, query, fragment = address(before.viewer_url)
    plain_document = _document(kit, at).text
    card = shown(area(at, "card"))
    chat = shown(area(at, theme.KEY_ASSISTANT))
    zoom = at.selectbox(key="viewer-zoom")
    assert zoom.label == texts.ZOOM and zoom.options == ["90%", "100%", "110%", "125%", "150%"]
    assert zoom.value == 100 and at.toggle(key="viewer-fit").label == texts.FIT

    at.selectbox(key="viewer-zoom").select(125).run()

    assert not at.exception
    zoomed = state_of(at)
    assert address(zoomed.viewer_url or "") == (path, {**query, "zoom": "125"}, fragment)
    assert zoomed == dataclasses.replace(before, viewer_zoom=125, viewer_url=zoomed.viewer_url)

    at.toggle(key="viewer-fit").set_value(True).run()

    assert not at.exception
    fitted = state_of(at)
    assert address(fitted.viewer_url or "") == (
        path,
        {**query, "zoom": "125", "width": "fit"},
        fragment,
    )
    assert fitted == dataclasses.replace(
        before, viewer_zoom=125, viewer_fit=True, viewer_url=fitted.viewer_url
    )
    assert shown(area(at, "card")) == card and shown(area(at, theme.KEY_ASSISTANT)) == chat
    document = _document(kit, at)
    assert document.status_code == 200 and document.text != plain_document
    assert _without_style(document.text) == _without_style(plain_document)
    assert "font-size: 125%" in document.text and "font-size: 100%" in plain_document

    at.selectbox(key="viewer-zoom").select(100).run()
    at.toggle(key="viewer-fit").set_value(False).run()

    assert state_of(at) == before
    assert _document(kit, at).text == plain_document


def test_pt_57_enlarge_changes_the_proportion_of_the_two_areas_and_back(
    backends: Backends,
) -> None:
    """PT-57 (BR-U4-122 as revised by DD-2): the two areas change from 55 to 45 to 35 to 65
    and back; the control then offers the other direction; nothing else changes."""
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "How much of revenue was net income?")
    click(at, CITE_QUOTE)
    before = state_of(at)
    left, right = main_areas(at)
    assert (left.weight, right.weight) == (pytest.approx(0.55), pytest.approx(0.45))
    assert at.button(key="viewer-enlarge").label == texts.ENLARGE
    chat = shown(area(at, theme.KEY_ASSISTANT))
    card = shown(area(at, "card"))

    click(at, "viewer-enlarge")

    assert not at.exception
    left, right = main_areas(at)
    assert (left.weight, right.weight) == (pytest.approx(0.35), pytest.approx(0.65))
    assert at.button(key="viewer-enlarge").label == texts.RESTORE
    assert state_of(at) == dataclasses.replace(before, view_wide=True)
    assert shown(area(at, theme.KEY_ASSISTANT)) == chat and shown(area(at, "card")) == card
    # The assistant is still the first area and the viewer the second.
    assert with_class(left, "rt-title") == [texts.ASSISTANT_TITLE]
    assert with_class(right, "rt-title") == [texts.VIEWER_TITLE]

    click(at, "viewer-enlarge")

    left, right = main_areas(at)
    assert (left.weight, right.weight) == (pytest.approx(0.55), pytest.approx(0.45))
    assert at.button(key="viewer-enlarge").label == texts.ENLARGE
    assert state_of(at) == before
    assert client.sent("POST") == ["/api/questions"] and not client.sent("DELETE")
