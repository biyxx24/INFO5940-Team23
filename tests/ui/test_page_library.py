"""Page tests of the layout, the Report Library, and the selection: PT-01 to PT-09, PT-59.

The page runs under ``AppTest`` on the real app. A library written for the test holds other
companies than the sample library, so nothing that the page shows can come from code.
"""

from __future__ import annotations

import dataclasses
import html
import re
from datetime import date
from typing import Any

import pytest
import streamlit as st

from reporttrace.agent.answer_schema import AgentGap
from reporttrace.ui import state as transitions
from reporttrace.ui import texts, theme
from reporttrace.ui.state import DocumentRef, Note, Turn
from tests.fakes.answers import make_answer
from tests.fakes.question_service import read, sentence
from tests.fakes.recording_model import answer_message, tool_calls
from tests.fakes.u4 import ReportSpec
from tests.ui.support import (
    QUARTZ,
    RAIL,
    REPORTS,
    SECTIONS,
    Backends,
    area,
    ask,
    boxes,
    click,
    company_headings,
    drawn,
    main_areas,
    page_on,
    parent_of,
    revenue_script,
    rich_script,
    shown,
    state_of,
    tick,
    untick,
    with_class,
)

OTHER_REPORTS = [
    ReportSpec("UUU", "Umber Union Works", 2027, SECTIONS, period_end=date(2027, 3, 31)),
    ReportSpec("VVV", "Violet Vale Mills", 2026, SECTIONS, period_end=date(2026, 9, 30)),
]
OUTSIDE = answer_message(
    make_answer("outside_reports", not_found=[AgentGap(topic="the share price")])
)


def _scope(at: Any) -> list[tuple[str, str]]:
    """What the top bar says about the selection: the style class and the text of each
    chip and word, in order."""
    (body,) = [item.body for item in area(at, theme.KEY_TOP_BAR).html if "rt-scope" in item.body]
    return re.findall(r'<span class="([^"]+)">([^<]*)</span>', body)


def _scope_texts(at: Any) -> list[str]:
    return [html.unescape(text) for _style, text in _scope(at)]


def _using(at: Any) -> str:
    (line,) = [text for text in shown(area(at, theme.KEY_ASSISTANT)) if text.startswith("Using")]
    return line


# --- PT-01 ----------------------------------------------------------------------------------


def test_pt_01_the_page_loads_with_the_library_in_the_sidebar_and_two_main_areas(
    backends: Backends,
) -> None:
    """PT-01 (BR-U4-34, BR-U4-61, BR-U4-71 as revised by DD-2): the Report Library in the
    sidebar lists the companies of the library; the assistant is the first area of the main
    part and the viewer the second, in the proportion 55 to 45, under the top bar."""
    kit = backends.written(REPORTS)
    at, client = page_on(kit)

    assert not at.exception
    listed = kit.client.get("/api/companies").json()["companies"]
    assert [company["ticker"] for company in listed] == ["QQQ", "RRR"]
    assert company_headings(at) == [f"{QUARTZ} (QQQ)", f"{RAIL} (RRR)"]
    assert with_class(at.sidebar, "rt-title") == [texts.LIBRARY_TITLE]
    assert texts.TAGLINE in shown(at.sidebar)
    # The library stands in the sidebar only: the main part holds no tick box.
    assert len(at.sidebar.checkbox) == 4 and not at.main.checkbox
    assert client.sent("GET")[:2] == ["/api/health", "/api/companies"]

    first, *_rest = at.main.children.values()
    assert first.key == theme.KEY_TOP_BAR
    assert [button.key for button in first.button] == ["library-toggle"]
    left, right = main_areas(at)
    assert (left.weight, right.weight) == (pytest.approx(0.55), pytest.approx(0.45))
    assert with_class(left, "rt-title") == [texts.ASSISTANT_TITLE]
    assert with_class(right, "rt-title") == [texts.VIEWER_TITLE]
    assert [item.key for item in left.chat_input] == ["question"] and not right.chat_input
    assert parent_of(at, area(at, theme.KEY_VIEWER)) is right
    assert parent_of(at, parent_of(at, left)) is at.main


# --- PT-02 ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reports", "expected"),
    [
        (
            REPORTS,
            {
                f"{QUARTZ} (QQQ)": [
                    ("FY2031", "ended Jan 31, 2031"),
                    ("Fiscal 2030", "ended Jun 29, 2030"),
                    ("FY2029", "ended Jun 30, 2029"),
                ],
                f"{RAIL} (RRR)": [("FY2030", "ended Dec 31, 2030")],
            },
        ),
        (
            OTHER_REPORTS,
            {
                "Umber Union Works (UUU)": [("FY2027", "ended Mar 31, 2027")],
                "Violet Vale Mills (VVV)": [("FY2026", "ended Sep 30, 2026")],
            },
        ),
    ],
    ids=["two companies", "two other companies"],
)
def test_pt_02_the_page_lists_the_companies_and_years_of_the_library_it_is_given(
    backends: Backends, reports: list[ReportSpec], expected: dict[str, list[tuple[str, str]]]
) -> None:
    """PT-02 (BR-U4-7): with another library the page lists the companies and the years of
    that library. No name, ticker, or year of the sample library or of the other test
    library is on the page, so none of them comes from code."""
    kit = backends.written(reports)
    at, _client = page_on(kit)

    assert not at.exception
    assert company_headings(at) == list(expected)
    for group, rows in zip(at.sidebar.expander, expected.values(), strict=True):
        assert [button.label for button in group.button] == [label for label, _ended in rows]
        assert with_class(group, "rt-small") == [ended for _label, ended in rows]
    everything = "\n".join(drawn(at))
    theirs = {spec.ticker for spec in reports} | {spec.name for spec in reports}
    others = {spec.ticker for spec in REPORTS + OTHER_REPORTS} | {
        spec.name for spec in REPORTS + OTHER_REPORTS
    }
    for foreign in (others - theirs) | {"AAPL", "Sample Company"}:
        assert foreign not in everything, foreign
    health = kit.client.get("/api/health").json()
    assert (health["companies"], health["reports"]) == (len(expected), len(reports))
    facts = texts.STATUS_FACTS.format(
        companies=len(expected), reports=len(reports), built=health["library_built_at"]
    )
    assert facts in shown(area(at, "status"))

    # A tick takes the names of the top bar and of the assistant from the same library.
    ticker, name, year = reports[0].ticker, reports[0].name, reports[0].fiscal_year
    tick(at, ticker, year)
    assert _scope_texts(at) == [name, ticker, f"FY{year}", texts.MODE_SINGLE]
    assert _using(at) == f"Using: {name} ({ticker}) - FY{year} - Single-Year"


# --- PT-03 ----------------------------------------------------------------------------------


def test_pt_03_an_open_company_shows_its_reports_newest_first_with_label_and_end_date(
    backends: Backends,
) -> None:
    """PT-03 (BR-U4-34, BR-U4-64): each report with the label of the company and the end
    date in English, newest first; every month is written as the fixed English list of the
    texts writes it."""
    kit = backends.written(REPORTS)
    at, _client = page_on(kit)

    assert not at.exception
    group = at.sidebar.expander[0]
    assert [box.key for box in group.checkbox] == [
        "tick-QQQ-2031",
        "tick-QQQ-2030",
        "tick-QQQ-2029",
    ]
    assert [button.key for button in group.button] == [
        "open-QQQ-2031",
        "open-QQQ-2030",
        "open-QQQ-2029",
    ]
    assert [button.label for button in group.button] == ["FY2031", "Fiscal 2030", "FY2029"]
    assert with_class(group, "rt-small") == [
        "ended Jan 31, 2031",
        "ended Jun 29, 2030",
        "ended Jun 30, 2029",
    ]
    stored = kit.client.get("/api/companies").json()["companies"][0]["fiscal_years"]
    assert [year["period_end"] for year in stored] == ["2031-01-31", "2030-06-29", "2029-06-30"]
    assert all(button.help == texts.REPORT_OPEN_HELP for button in group.button)
    assert all(box.help == texts.REPORT_TICK_HELP for box in group.checkbox)
    assert texts.MONTHS[0] == "Jan" and texts.MONTHS[5] == "Jun"
    assert [ended.split()[1] in texts.MONTHS for ended in with_class(group, "rt-small")] == [
        True,
        True,
        True,
    ]


def test_pt_03_the_end_date_of_the_sample_library_is_written_once(backends: Backends) -> None:
    """PT-03 (BR-U4-64): a label of the library that already holds the date is shown as
    the name of the year with the date under it, not twice."""
    at, _client = page_on(backends.sample())

    assert not at.exception
    group = at.sidebar.expander[0]
    assert [button.label for button in group.button] == ["FY2025", "FY2024"]
    assert with_class(group, "rt-small") == ["ended Sep 27, 2025", "ended Sep 28, 2024"]


# --- PT-04 ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("rail", [f"{RAIL} (RRR)"]),
        ("RAIL", [f"{RAIL} (RRR)"]),
        ("rrr", [f"{RAIL} (RRR)"]),
        ("QqQ", [f"{QUARTZ} (QQQ)"]),
        ("Quartz Q", [f"{QUARTZ} (QQQ)"]),
        ("  quarry ", [f"{QUARTZ} (QQQ)"]),
        ("r", [f"{QUARTZ} (QQQ)", f"{RAIL} (RRR)"]),
        ("", [f"{QUARTZ} (QQQ)", f"{RAIL} (RRR)"]),
    ],
)
def test_pt_04_the_search_keeps_the_companies_whose_name_or_ticker_holds_the_text(
    backends: Backends, typed: str, kept: list[str]
) -> None:
    """PT-04 (BR-U4-61): the name or the ticker holds the text, with the case ignored."""
    at, _client = page_on(backends.written(REPORTS))

    at.sidebar.text_input(key="library-search").set_value(typed).run()

    assert not at.exception
    assert at.sidebar.text_input(key="library-search").label == texts.LIBRARY_SEARCH
    assert company_headings(at) == kept
    assert texts.LIBRARY_NO_MATCH not in shown(at.sidebar)


def test_pt_04_a_search_without_a_match_says_so_and_changes_no_selection(
    backends: Backends,
) -> None:
    """PT-04 (BR-U4-61): no company is listed, the text says why, and what the AI may
    search is the same; an emptied search lists every company again."""
    at, _client = page_on(backends.written(REPORTS))
    tick(at, "QQQ", 2030)

    at.sidebar.text_input(key="library-search").set_value("zzz").run()

    assert not at.exception
    assert company_headings(at) == []
    assert texts.LIBRARY_NO_MATCH in shown(at.sidebar)
    assert texts.LIBRARY_EMPTY not in shown(at.sidebar)
    assert (state_of(at).selected_ticker, state_of(at).selected_years) == ("QQQ", (2030,))
    at.sidebar.text_input(key="library-search").set_value("").run()
    assert company_headings(at) == [f"{QUARTZ} (QQQ)", f"{RAIL} (RRR)"]
    assert at.checkbox(key="tick-QQQ-2030").value is True


# --- PT-05, PT-06 ---------------------------------------------------------------------------


def test_pt_05_state_1_shows_the_welcome_text_and_locks_the_input_with_the_hint(
    backends: Backends,
) -> None:
    """PT-05 (BR-U4-65, BR-U4-91): nothing ticked, no turn, no document."""
    kit = backends.sample()
    at, client = page_on(kit)

    assert not at.exception
    assert at.session_state["page_state"] == transitions.STATE_WELCOME
    assert [box.value for box in at.checkbox] == [False, False]
    _left, right = main_areas(at)
    assert shown(right) == [
        texts.VIEWER_TITLE,
        texts.WELCOME_TITLE,
        texts.WELCOME_1,
        texts.WELCOME_2,
        texts.WELCOME_3,
    ]
    assert at.session_state["viewer_url"] is None and not at.get("iframe")
    question = at.chat_input(key="question")
    assert question.disabled and question.placeholder == texts.INPUT_NO_YEAR
    assistant = shown(area(at, theme.KEY_ASSISTANT))
    assert texts.USING_NONE in assistant and texts.WELCOME_CHAT in assistant
    assert assistant[-1] == texts.INPUT_NO_YEAR
    assert texts.MAY_SEARCH_NOTHING in shown(at.sidebar)
    assert texts.TICKED_COUNT.format(count=0) in shown(at.sidebar)
    assert texts.MODE_NONE in _scope_texts(at)
    assert at.button(key="clear").disabled
    assert client.asked == [] and kit.model.calls == []


def test_pt_06_state_2_locks_the_input_and_keeps_the_earlier_turns(backends: Backends) -> None:
    """PT-06 (BR-U4-65, BR-U4-91): after the last tick is removed the input is locked with
    the hint, the turn that was answered stays, and a note says that nothing is selected."""
    kit = backends.sample(revenue_script())
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "What was revenue?")
    assert at.session_state["page_state"] == transitions.STATE_ANSWER
    assert not at.chat_input(key="question").disabled

    untick(at, "AAPL", 2025)

    assert not at.exception
    state = state_of(at)
    assert state.selected_years == () and state.selected_ticker is None
    assert at.session_state["page_state"] == transitions.STATE_NO_REPORT
    question = at.chat_input(key="question")
    assert question.disabled and question.placeholder == texts.INPUT_NO_YEAR
    assistant = shown(area(at, theme.KEY_ASSISTANT))
    assert assistant[-1] == texts.INPUT_NO_YEAR and texts.USING_NONE in assistant
    turn, note = state.turns
    assert isinstance(turn, Turn) and turn.question == "What was revenue?"
    assert note == Note("selection_changed", texts.NOTE_SELECTION_EMPTY)
    for text in (
        "What was revenue?",
        "Based on Sample Company Inc. (AAPL), FY2025",
        "Revenue was $414.5 billion in FY2025.",
        texts.NOTE_SELECTION_EMPTY,
    ):
        assert text in assistant, text
    assert texts.MAY_SEARCH_NOTHING in shown(at.sidebar)
    # The document that was open stays, and no second question was sent.
    assert state.active_document == DocumentRef("AAPL", 2025)
    assert len(client.asked) == 1 and len(kit.model.calls) == 2


# --- PT-07 ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("years", "mode", "number"),
    [
        ((2030,), texts.MODE_SINGLE, transitions.STATE_SINGLE_YEAR),
        ((2029, 2031), texts.MODE_COMPARISON, transitions.STATE_COMPARISON),
        ((2029, 2030, 2031), texts.MODE_COMPARISON, transitions.STATE_COMPARISON),
    ],
    ids=["one year", "two years", "three years"],
)
def test_pt_07_the_mode_follows_the_number_of_ticks_in_the_top_bar_and_in_the_assistant(
    backends: Backends, years: tuple[int, ...], mode: str, number: int
) -> None:
    """PT-07 (BR-U4-63): one tick is Single-Year, two or three are Comparison (states 3
    and 4), in the top bar and in the line ``Using``."""
    at, _client = page_on(backends.written(REPORTS))

    tick(at, "QQQ", *years)

    assert not at.exception
    assert (texts.MODE_SINGLE, texts.MODE_COMPARISON) == ("Single-Year", "Comparison")
    assert _scope_texts(at)[-1] == mode
    assert _using(at).endswith(f" - {mode}")
    assert at.session_state["page_state"] == number
    assert state_of(at).selected_years == years
    assert not at.chat_input(key="question").disabled
    assert texts.TICKED_COUNT.format(count=len(years)) in shown(at.sidebar)


def test_pt_07_a_fourth_tick_is_refused_with_the_message(backends: Backends) -> None:
    """PT-07 (BR-U4-62, BR-U4-63): three years are the most; the fourth tick changes
    nothing and the page says why."""
    quartz = [ReportSpec("QQQ", QUARTZ, year, SECTIONS) for year in (2028, 2029, 2030, 2031)]
    at, _client = page_on(backends.written(quartz))
    tick(at, "QQQ", 2031, 2030, 2029)

    tick(at, "QQQ", 2028)

    assert not at.exception
    assert state_of(at).selected_years == (2029, 2030, 2031)
    assert at.checkbox(key="tick-QQQ-2028").value is False
    assert boxes(at, "warning") == [texts.MAX_YEARS]
    assert _scope_texts(at)[-1] == texts.MODE_COMPARISON


# --- PT-08 ----------------------------------------------------------------------------------


def test_pt_08_two_years_that_are_not_neighbours_are_both_sent_with_the_question(
    backends: Backends,
) -> None:
    """PT-08 (BR-U4-62): FY2029 and FY2031 without FY2030 can be ticked, in any order, and
    the request carries exactly these two years in ascending order."""
    kit = backends.written(REPORTS)
    first, second = (kit.library.id_of("QQQ", year, "Item 7") for year in (2029, 2031))
    kit.model.items.extend(
        [
            tool_calls(read("Item 7", 2029), read("Item 7", 2031)),
            answer_message(
                make_answer(answer=[sentence("Sales rose in the year.", first, second)])
            ),
        ]
    )
    at, client = page_on(kit)

    tick(at, "QQQ", 2031, 2029)
    ask(at, "How did sales change?")

    assert not at.exception
    assert [box.value for box in at.sidebar.expander[0].checkbox] == [True, False, True]
    (asked,) = client.asked
    assert (asked.ticker, asked.fiscal_years, asked.conversation_id) == ("QQQ", (2029, 2031), None)
    (turn,) = state_of(at).turns
    assert isinstance(turn, Turn) and turn.error is None and turn.selection is not None
    assert (turn.selection.ticker, turn.selection.fiscal_years) == ("QQQ", [2029, 2031])
    # The backend read each of the two reports and no other.
    assert [(step.kind, step.fiscal_year) for step in turn.steps][:2] == [
        ("read_section", 2029),
        ("read_section", 2031),
    ]
    assert "Based on Quartz Quarry Corp (QQQ), FY2029, FY2031" in shown(at.main)


# --- PT-09 ----------------------------------------------------------------------------------


def test_pt_09_the_top_bar_and_the_line_using_show_the_company_and_the_ticked_years(
    backends: Backends,
) -> None:
    """PT-09 (BR-U4-66 as revised by DD-2): the company, its ticker, and each ticked year
    with the label of the company, in the top bar, in the line ``Using`` above the chat,
    and in the footer of the Report Library."""
    at, _client = page_on(backends.written(REPORTS))
    assert _scope_texts(at) == [texts.MODE_NONE] and _using(at) == texts.USING_NONE

    tick(at, "QQQ", 2031, 2030)

    assert not at.exception
    assert _scope(at) == [
        ("rt-company", QUARTZ),
        ("rt-chip rt-ticker", "QQQ"),
        ("rt-chip rt-year", "Fiscal 2030"),
        ("rt-chip rt-year", "FY2031"),
        ("rt-mode", texts.MODE_COMPARISON),
    ]
    assert _using(at) == texts.USING.format(
        company=QUARTZ, ticker="QQQ", years="Fiscal 2030, FY2031", mode=texts.MODE_COMPARISON
    )
    assert _using(at) == "Using: Quartz Quarry Corp (QQQ) - Fiscal 2030, FY2031 - Comparison"
    footer = shown(at.sidebar)
    assert footer[footer.index(texts.MAY_SEARCH) + 1] == "QQQ Fiscal 2030, FY2031"

    # A tick in another company makes that company the selection, with that one year.
    tick(at, "RRR", 2030)
    assert _scope_texts(at) == [RAIL, "RRR", "FY2030", texts.MODE_SINGLE]
    assert _using(at) == "Using: Red River Rail Ltd (RRR) - FY2030 - Single-Year"
    assert [box.value for box in at.sidebar.expander[0].checkbox] == [False, False, False]


# --- PT-59 ----------------------------------------------------------------------------------


def test_pt_59_the_library_control_of_the_top_bar_closes_and_opens_the_sidebar(
    backends: Backends, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PT-59 (BR-U4-71): the control "Report library" changes the wanted state of the
    sidebar from open to closed and back, the page hands that state to Streamlit, and
    nothing else of the state changes. That the browser then closes the sidebar is seen in
    a browser only (MV-1)."""
    wanted: list[str] = []
    real_config = st.set_page_config

    def recording_config(*args: Any, **options: Any) -> None:
        wanted.append(options["initial_sidebar_state"])
        real_config(*args, **options)

    monkeypatch.setattr(st, "set_page_config", recording_config)
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    ask(at, "How much of revenue was net income?")
    click(at, "cite-0-q0-0")
    before = state_of(at)
    assert before.library_open and before.card is not None and len(before.turns) == 1
    toggle = at.button(key="library-toggle")
    assert (toggle.label, toggle.help) == (texts.LIBRARY_TOGGLE, texts.LIBRARY_TOGGLE_HELP)
    assert area(at, theme.KEY_TOP_BAR).button[0].key == "library-toggle"
    requests = len(client.requests)

    click(at, "library-toggle")

    assert not at.exception
    assert state_of(at) == dataclasses.replace(before, library_open=False)
    assert wanted[-2:] == ["expanded", "collapsed"]
    # The library is still drawn, so the native control of the sidebar shows it again.
    assert company_headings(at) == ["Sample Company Inc. (AAPL)"]

    click(at, "library-toggle")

    assert not at.exception
    assert state_of(at) == before
    assert wanted[-1] == "expanded"
    assert client.sent("POST") == ["/api/questions"] and not client.sent("DELETE")
    assert len(client.requests) > requests and len(kit.model.calls) == 4
