"""Page tests of the error states and of the rules for text: PT-48 to PT-54 and PT-58.

A backend that stops, starts again, or sends a broken stream is a ``Wire`` between the real
client of the page and the real app: the test takes the backend away, puts another one in
its place, or cuts the lines of the stream. A library with a problem is the runtime that
the real ``build_runtime`` builds on such a library.
"""

from __future__ import annotations

import dataclasses
import json
import re
import string
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import date
from html import escape
from typing import Any

import pytest
import streamlit as st
from pydantic import BaseModel

from reporttrace.agent.answer_schema import AgentGap, AgentQuote
from reporttrace.api.schemas import english_date, year_label
from reporttrace.runtime import (
    EMBEDDING_MODEL_MISMATCH,
    INDEX_MISSING,
    LIBRARY_EMPTY,
    LIBRARY_MISSING,
)
from reporttrace.ui import state as transitions
from reporttrace.ui import texts, theme
from reporttrace.ui.client import VIEWER_MODE_VARIABLE
from reporttrace.ui.state import CardRef, DocumentRef, Note, PageState, Turn
from tests.fakes import page as p
from tests.fakes.answers import make_answer
from tests.fakes.question_service import REV25, read, sentence
from tests.fakes.recording_model import answer_message, tool_calls
from tests.fakes.u4 import ReportSpec
from tests.ui.support import (
    CALCULATION,
    CITE_CALCULATION_ROW,
    CITE_FIGURE,
    CITE_QUOTE,
    CITE_QUOTED_FIGURE,
    ITEM7_24,
    ITEM7_25,
    NOTE_IDS,
    QUARTZ,
    RAIL,
    REPORTS,
    REV_24_IN_25,
    STATEMENT_REPORTS,
    Backends,
    Lines,
    Wire,
    answered_turn,
    area,
    ask,
    bodies,
    boxes,
    cite_keys,
    click,
    company_headings,
    drawn,
    frames,
    keys,
    messages,
    nodes,
    page_on,
    path_of,
    plain,
    revenue_script,
    rich_script,
    shown,
    state_of,
    statement_figures,
    text_of,
    tick,
    untick,
    wired,
    with_class,
)

COMPANY = "Sample Company Inc. (AAPL)"
QUESTION = "What was revenue?"
STATED = "Revenue was $414.5 billion in FY2025."


def _errors(where: Any) -> list[str]:
    """The texts of the error boxes under a block."""
    return [plain(item.value) for item in where.get("error")]


def _popover(at: Any) -> Any:
    (found,) = [node for node in nodes(at) if node.type == "popover"]
    return found


def _no_python_error(at: Any) -> None:
    assert not at.exception
    said = " ".join(drawn(at))
    for word in ("Traceback", "Exception", "Error(", "httpx", "ConnectError", "BackendUnavailable"):
        assert word not in said, word


# --- PT-48 ----------------------------------------------------------------------------------


def test_pt_48_state_9_shows_the_message_and_retry_locks_the_input_and_keeps_the_turns(
    backends: Backends,
) -> None:
    """PT-48 (BR-U4-92): when the health request fails the page shows the fixed message in
    the open with an enabled Retry, locks the input with the same reason, keeps the turns,
    lists the companies of the last successful request disabled, and shows no exception of
    Python. Retry asks the backend again, and the page works again when it answers."""
    kit = backends.sample([*revenue_script(), *revenue_script()])
    wire = Wire(kit)
    at, client = wired(wire)
    tick(at, "AAPL", 2025)
    ask(at, QUESTION)
    before = state_of(at)
    chat = shown(area(at, theme.KEY_TURNS))
    assert at.session_state["page_state"] == transitions.STATE_ANSWER
    assert len(before.turns) == 1 and STATED in chat and len(frames(at)) == 1

    wire.kit = None  # the backend stops
    at.run()

    _no_python_error(at)
    assert at.session_state["page_state"] == transitions.STATE_BACKEND_DOWN
    # The message stands in the open; the open report cannot be loaded and says the same.
    assert boxes(at, "error") == [
        texts.BACKEND_DOWN,
        texts.REQUEST_FAILED.format(message=texts.BACKEND_DOWN),
    ]
    assert texts.BACKEND_DOWN == (
        'The ReportTrace backend cannot be reached. Start it with "uv run reporttrace", then '
        "click Retry."
    )
    retry = at.button(key="retry")
    assert (retry.label, retry.disabled) == (texts.RETRY, False)
    question = at.chat_input(key="question")
    assert question.disabled and question.placeholder == texts.BACKEND_DOWN
    assert texts.STATUS_DOWN in shown(area(at, theme.KEY_TOP_BAR))
    assert plain(_popover(at).proto.popover.label) == texts.STATUS_DOWN
    # The turns stay as they were.
    after = state_of(at)
    assert after.turns == before.turns and after.conversation_id == before.conversation_id
    assert (after.selected_ticker, after.selected_years) == ("AAPL", (2025,))
    assert shown(area(at, theme.KEY_TURNS)) == chat
    # The library shows the companies of the last successful request, drawn disabled.
    assert company_headings(at) == [COMPANY]
    assert [(box.value, box.disabled) for box in at.checkbox] == [(True, True), (False, True)]
    assert [at.button(key=f"open-AAPL-{year}").disabled for year in (2025, 2024)] == [True, True]
    assert texts.LIBRARY_EMPTY not in shown(at.sidebar)
    assert frames(at) == []
    health = client.sent("GET").count("/api/health")

    click(at, "retry")  # the backend is still away

    _no_python_error(at)
    assert at.session_state["page_state"] == transitions.STATE_BACKEND_DOWN
    assert client.sent("GET").count("/api/health") == health + 1
    assert state_of(at).turns == before.turns and not at.button(key="retry").disabled
    assert client.sent("POST") == ["/api/questions"]

    wire.kit = kit  # the backend runs again
    click(at, "retry")

    assert not at.exception and boxes(at, "error") == []
    assert at.session_state["page_state"] == transitions.STATE_ANSWER
    assert "retry" not in keys(at) and texts.STATUS_READY in shown(area(at, theme.KEY_TOP_BAR))
    assert not at.chat_input(key="question").disabled
    assert [box.disabled for box in at.checkbox] == [False, False]
    assert len(frames(at)) == 1 and shown(area(at, theme.KEY_TURNS)) == chat

    ask(at, "And again?")

    newest = state_of(at)
    assert [type(turn) for turn in newest.turns] == [Turn, Turn]
    assert client.asked[-1].conversation_id == before.conversation_id == newest.conversation_id
    assert len(kit.model.calls) == 4


def test_pt_48_a_page_that_opens_without_a_backend_says_so_and_works_after_retry(
    backends: Backends,
) -> None:
    """PT-48 (BR-U4-92): the first request of the page is refused. The page shows the
    message and Retry, asks for nothing else, and the library shows the message instead of
    saying that it holds no report. After Retry the page is the welcome page."""
    wire = Wire(None)
    at, client = wired(wire)

    _no_python_error(at)
    assert at.session_state["page_state"] == transitions.STATE_BACKEND_DOWN
    assert boxes(at, "error") == [texts.BACKEND_DOWN]
    assert client.requests == [("GET", "/api/health")]
    assert not at.button(key="retry").disabled
    question = at.chat_input(key="question")
    assert question.disabled and question.placeholder == texts.BACKEND_DOWN
    library = shown(at.sidebar)
    assert company_headings(at) == [] and len(at.checkbox) == 0
    assert texts.BACKEND_DOWN in library and texts.LIBRARY_EMPTY not in library
    assert messages(at) == []

    wire.kit = backends.sample()
    click(at, "retry")

    assert not at.exception and boxes(at, "error") == []
    assert at.session_state["page_state"] == transitions.STATE_WELCOME
    assert company_headings(at) == [COMPANY] and "retry" not in keys(at)
    assert texts.BACKEND_DOWN not in shown(at.sidebar)
    assert at.chat_input(key="question").placeholder == texts.INPUT_NO_YEAR
    assert [box.disabled for box in at.checkbox] == [False, False]


# --- PT-49 ----------------------------------------------------------------------------------

READABLE = (INDEX_MISSING, EMBEDDING_MODEL_MISMATCH)


@pytest.mark.parametrize(
    "code", [LIBRARY_MISSING, LIBRARY_EMPTY, INDEX_MISSING, EMBEDDING_MODEL_MISMATCH]
)
def test_pt_49_state_10_shows_the_reason_and_the_way_to_recover_and_locks_the_input(
    backends: Backends, code: str
) -> None:
    """PT-49 (BR-U4-93): for each problem that the health answer of the real runtime
    reports, the page shows the message of the problem and the way to recover, in the open
    and under the status, and locks the input. When the library can be read it is still
    listed and a report can be read; no question is sent."""
    kit = backends.degraded(code, REPORTS)
    health = kit.client.get("/api/health").json()
    (problem,) = health["problems"]
    assert problem["code"] == code and health["questions_enabled"] is False

    at, client = page_on(kit)

    _no_python_error(at)
    assert at.session_state["page_state"] == transitions.STATE_ERROR
    assert boxes(at, "error") == []
    assert boxes(at, "warning") == [
        f"{texts.LIBRARY_PROBLEM} {problem['message']} {problem['recovery']} "
        f"{texts.STATUS_QUESTIONS_OFF}"
    ]
    assert problem["message"].endswith(".") and problem["recovery"].endswith(".")
    status = _popover(at)
    assert plain(status.proto.popover.label) == texts.STATUS_PROBLEM
    assert shown(status) == [
        texts.STATUS_PROBLEM,
        texts.STATUS_FACTS.format(
            companies=health["companies"],
            reports=health["reports"],
            built=health["library_built_at"] or texts.STATUS_BUILT_UNKNOWN,
        ),
        texts.STATUS_PROBLEM_LINE.format(message=problem["message"]),
        texts.STATUS_RECOVERY_LINE.format(recovery=problem["recovery"]),
    ]
    question = at.chat_input(key="question")
    assert question.disabled and question.placeholder == texts.INPUT_NOT_READY
    assert texts.INPUT_NOT_READY in shown(area(at, theme.KEY_ASSISTANT))
    assert not at.button(key="retry").disabled and messages(at) == []

    if code in READABLE:
        assert (health["library_loaded"], health["companies"], health["reports"]) == (True, 2, 4)
        assert company_headings(at) == [f"{QUARTZ} (QQQ)", f"{RAIL} (RRR)"]
        assert [box.disabled for box in at.checkbox] == [False] * 4

        click(at, "open-QQQ-2031")
        tick(at, "QQQ", 2031)

        assert not at.exception and boxes(at, "error") == []
        state = state_of(at)
        assert state.active_document == DocumentRef("QQQ", 2031)
        assert state.selected_years == (2031,)
        document = kit.client.get(frames(at)[0])
        assert document.status_code == 200 and escape(QUARTZ) in document.text
        # A ticked year does not open the input while the problem is there.
        question = at.chat_input(key="question")
        assert question.disabled and question.placeholder == texts.INPUT_NOT_READY
        assert at.session_state["page_state"] == transitions.STATE_ERROR
    else:
        assert company_headings(at) == [] and len(at.checkbox) == 0
        assert texts.LIBRARY_EMPTY in shown(at.sidebar)
        assert texts.WELCOME_TITLE in shown(area(at, theme.KEY_VIEWER))
    assert client.sent("POST") == [] and len(kit.model.calls) == 0


def test_pt_49_retry_leaves_state_10_when_the_problem_is_solved(backends: Backends) -> None:
    """PT-49 (BR-U4-93): after the way to recover was followed and the backend started
    again, Retry shows the library and the message is gone."""
    wire = Wire(backends.degraded(LIBRARY_MISSING))
    at, _client = wired(wire)
    assert at.session_state["page_state"] == transitions.STATE_ERROR
    assert len(boxes(at, "warning")) == 1 and company_headings(at) == []

    wire.kit = backends.written(REPORTS)
    click(at, "retry")

    assert not at.exception and boxes(at, "warning") == []
    assert at.session_state["page_state"] == transitions.STATE_WELCOME
    assert company_headings(at) == [f"{QUARTZ} (QQQ)", f"{RAIL} (RRR)"]
    assert "retry" not in keys(at) and texts.STATUS_READY in shown(area(at, theme.KEY_TOP_BAR))
    assert at.chat_input(key="question").placeholder == texts.INPUT_NO_YEAR


# --- PT-50 ----------------------------------------------------------------------------------


def test_pt_50_an_error_answer_of_a_report_request_is_shown_in_the_viewer(
    backends: Backends,
) -> None:
    """PT-50 (BR-U4-94): the backend starts again with a library that does not hold the
    open report. The message of its error answer stands in the viewer, in the place of the
    toolbar and the document, and the rest of the page goes on working."""
    wire = Wire(backends.written(REPORTS))
    at, client = wired(wire)
    click(at, "open-RRR-2030")
    assert len(frames(at)) == 1 and "viewer-section" in keys(at)

    other = backends.written(STATEMENT_REPORTS, statement_figures())
    wire.kit = other
    at.run()

    refused = other.client.get("/api/reports/RRR/2030")
    message = refused.json()["error"]["message"]
    assert refused.status_code == 404 and message.endswith(".")
    _no_python_error(at)
    expected = texts.REQUEST_FAILED.format(message=message)
    assert _errors(area(at, theme.KEY_VIEWER)) == [expected] == boxes(at, "error")
    assert frames(at) == [] and not [key for key in keys(at) if key.startswith("viewer-")]
    assert client.sent("GET")[-1] == "/api/reports/RRR/2030"
    # The rest of the page works: the library of the new backend, and another report.
    assert company_headings(at) == [f"{QUARTZ} (QQQ)"]
    assert at.session_state["page_state"] == transitions.STATE_NO_REPORT

    click(at, "open-QQQ-2030")

    assert not at.exception and boxes(at, "error") == []
    assert other.client.get(path_of(frames(at)[0])).status_code == 200


def test_pt_50_a_report_that_the_library_never_held_gives_the_message_and_questions_go_on(
    backends: Backends,
) -> None:
    """PT-50 (BR-U4-94): the state names a report that the library does not hold. The
    viewer shows the message of the backend, and a question is still answered beside it."""
    kit = backends.sample(revenue_script())
    refused = kit.client.get("/api/reports/AAPL/2019")
    message = refused.json()["error"]["message"]
    assert refused.status_code == 404
    assert message == "The library has no report of this company for one of the fiscal years."

    at, client = page_on(kit, active_document=DocumentRef("AAPL", 2019))

    _no_python_error(at)
    expected = texts.REQUEST_FAILED.format(message=message)
    assert _errors(area(at, theme.KEY_VIEWER)) == [expected] and frames(at) == []
    assert shown(area(at, theme.KEY_VIEWER)) == [texts.VIEWER_TITLE]
    assert "/api/reports/AAPL/2019" in client.sent("GET")

    tick(at, "AAPL", 2025)
    ask(at, QUESTION)

    assert not at.exception
    (turn,) = state_of(at).turns
    assert isinstance(turn, Turn) and turn.answer is not None and turn.error is None
    assert STATED in shown(area(at, theme.KEY_TURNS))
    assert boxes(at, "error") == [expected]  # still in its place, and nowhere else

    click(at, "open-AAPL-2025")

    assert boxes(at, "error") == [] and len(frames(at)) == 1


@pytest.mark.parametrize(
    ("item", "path"),
    [
        (p.passage_item(ITEM7_25, id="not an id"), "/api/evidence/not%20an%20id"),
        (p.figure_item(REV25, id="not an id"), "/api/figures/not%20an%20id"),
    ],
    ids=["passage card", "figure card"],
)
def test_pt_50_an_error_answer_of_a_card_request_is_shown_in_the_card(
    backends: Backends, item: Any, path: str
) -> None:
    """PT-50 (BR-U4-94): an error answer that is not "not found" is shown in the card with
    the message of the backend. It is not the Missing Card, the page is not in state 8, and
    the rest of the page goes on working."""
    kit = backends.sample(revenue_script())
    refused = kit.client.get(path)
    message = refused.json()["error"]["message"]
    assert refused.status_code == 422 and message.startswith("The request is not valid: ")
    turn = answered_turn(
        p.answer(sentences=[p.sentence("It says so.", "not an id")]), p.sources([item])
    )
    at, client = page_on(kit, turns=(turn,), selected_ticker="AAPL", selected_years=(2025,))

    click(at, "cite-0-s0-0")

    _no_python_error(at)
    card = area(at, "card")
    assert _errors(card) == [texts.REQUEST_FAILED.format(message=message)]
    assert shown(card) == [] and [button.key for button in card.button] == ["card-close"]
    assert path in client.sent("GET")
    assert at.session_state["card_missing"] is False
    assert at.session_state["page_state"] == transitions.STATE_EVIDENCE
    assert state_of(at).card == CardRef(item.kind, "not an id", 0)

    click(at, "card-close")
    click(at, "open-AAPL-2025")
    ask(at, QUESTION)

    assert not at.exception and boxes(at, "error") == []
    newest = state_of(at).turns[-1]
    assert isinstance(newest, Turn) and newest.answer is not None
    assert len(frames(at)) == 1


def test_pt_50_a_card_of_a_backend_that_lost_its_library_shows_the_message_of_the_backend(
    backends: Backends,
) -> None:
    """PT-50 (BR-U4-94): the backend starts again without its library. A click on a
    citation of an earlier answer shows the message of the backend in the card; the turns
    stay."""
    wire = Wire(backends.sample(revenue_script()))
    at, client = wired(wire)
    tick(at, "AAPL", 2025)
    ask(at, QUESTION)
    turns = state_of(at).turns
    lost = backends.degraded(LIBRARY_MISSING)
    wire.kit = lost

    click(at, "cite-0-s0-0")

    refused = lost.client.get(f"/api/figures/{REV25}")
    message = refused.json()["error"]["message"]
    assert refused.status_code == 503 and message.startswith(texts.LIBRARY_PROBLEM)
    _no_python_error(at)
    assert _errors(area(at, "card")) == [texts.REQUEST_FAILED.format(message=message)]
    assert f"/api/figures/{REV25}" in client.sent("GET")
    assert state_of(at).card == CardRef("figure", REV25, 0)
    assert state_of(at).turns == turns
    chat = shown(area(at, theme.KEY_TURNS))
    assert chat[0] == QUESTION and STATED in chat and texts.PART_GAPS in chat
    assert at.session_state["page_state"] == transitions.STATE_ERROR
    assert at.chat_input(key="question").placeholder == texts.INPUT_NOT_READY


# --- PT-51 ----------------------------------------------------------------------------------


def _step_lines(lines: Sequence[bytes]) -> list[str]:
    """The steps of a stream as the page writes them."""
    events = [json.loads(line) for line in lines]
    return [
        texts.STEP_LINE.format(
            index=event["step"]["index"], description=event["step"]["description"]
        )
        for event in events
        if event["type"] == "step"
    ]


@pytest.mark.parametrize(
    ("cut", "message", "kept"),
    [
        (lambda lines: Lines(lines[:-1]), texts.STREAM_BROKEN, 2),
        (lambda lines: Lines(lines[:1]), texts.STREAM_BROKEN, 1),
        (lambda lines: Lines(lines[:1], lost=True), texts.STREAM_BROKEN, 1),
        (lambda lines: Lines([]), texts.STREAM_BROKEN, 0),
        (
            lambda lines: Lines([lines[0], b"<html>oops</html>\n", *lines[1:]]),
            texts.BAD_RESPONSE,
            1,
        ),
        (
            lambda lines: Lines([lines[0], b'{"type": "step", "nonsense": 1}\n', *lines[1:]]),
            texts.BAD_RESPONSE,
            1,
        ),
        (lambda lines: Lines([*lines, lines[0]]), texts.BAD_RESPONSE, 2),
    ],
    ids=[
        "ends before the final line",
        "ends after the first step",
        "the connection is lost",
        "ends before any line",
        "a line that is not an event",
        "an event of another form",
        "a line after the final line",
    ],
)
def test_pt_51_a_stream_that_breaks_ends_the_turn_with_the_message_and_the_steps_so_far(
    backends: Backends, cut: Callable[[list[bytes]], Lines], message: str, kept: int
) -> None:
    """PT-51 (BR-U4-96): the real client of the page reads a stream of the real backend
    that was cut or spoiled on the way. The turn ends with the fixed message of the rule
    and the steps that arrived, no part of an answer is shown (also when the answer line
    arrived before the bad line), the page unlocks, and the next question is answered."""
    kit = backends.sample([*revenue_script(), *revenue_script()])
    sent: list[bytes] = []

    def spoiled(lines: list[bytes]) -> Lines:
        sent.extend(lines)
        return cut(lines)

    wire = Wire(kit, spoiled)
    at, client = wired(wire)
    tick(at, "AAPL", 2025)

    ask(at, QUESTION)

    _no_python_error(at)
    assert len(_step_lines(sent)) == 2 and json.loads(sent[-1])["type"] == "answer"
    state = state_of(at)
    assert (state.busy, state.in_flight, state.pending_question) == (False, None, None)
    (turn,) = state.turns
    assert isinstance(turn, Turn) and turn.answer is None and turn.error is not None
    assert (turn.error.code, turn.error.message) == (transitions.BAD_RESPONSE, message)
    steps = _step_lines(sent)[:kept]
    question, reply = messages(at)
    assert shown(question) == [QUESTION]
    assert shown(reply) == ([texts.ERROR_STEPS, *steps] if steps else [])
    assert boxes(at, "error") == [f"{texts.ERROR_TITLE} {message}"] == _errors(reply)
    said = shown(at.main)
    assert texts.PART_ANSWER not in said and STATED not in said and cite_keys(at) == []
    # The page unlocks.
    assert at.session_state["page_state"] == transitions.STATE_ERROR
    box = at.chat_input(key="question")
    assert (box.disabled, box.placeholder) == (False, texts.INPUT_PLACEHOLDER)
    assert [item.disabled for item in at.checkbox] == [False, False] and "stop" not in keys(at)

    wire.stream = None
    ask(at, "And again?")

    assert not at.exception
    first, second = state_of(at).turns
    assert first == turn
    assert isinstance(second, Turn) and second.answer is not None and second.error is None
    assert STATED in shown(messages(at)[3]) and len(client.asked) == 2
    assert boxes(at, "error") == [f"{texts.ERROR_TITLE} {message}"]
    assert at.session_state["page_state"] == transitions.STATE_ANSWER


# --- PT-52 ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "how", ["the backend forgot the conversation", "the backend started again"]
)
def test_pt_52_another_conversation_id_adds_the_note_that_earlier_turns_are_not_used(
    backends: Backends, how: str
) -> None:
    """PT-52 (BR-U4-31): the page sends the ID that it has, the backend answers with
    another one while the selection is the same, and the page keeps the new ID and shows
    the note between the two turns, once."""
    script = [*revenue_script(), *revenue_script(), *revenue_script()]
    kit = backends.sample(script)
    wire = Wire(kit)
    at, client = wired(wire)
    tick(at, "AAPL", 2025)
    ask(at, QUESTION)
    first = state_of(at).conversation_id
    assert first is not None and with_class(at.main, "rt-note") == []

    if how == "the backend started again":
        wire.kit = backends.sample(script)
    else:
        assert kit.client.delete(f"/api/conversations/{first}").status_code == 204
    ask(at, "And again?")

    assert not at.exception
    state = state_of(at)
    assert [type(item) for item in state.turns] == [Turn, Note, Turn]
    note, newest = state.turns[1], state.turns[2]
    assert isinstance(note, Note) and isinstance(newest, Turn)
    assert (note.kind, note.text) == ("new_conversation", texts.NOTE_NEW_CONVERSATION)
    assert texts.NOTE_NEW_CONVERSATION == (
        "The backend started a new conversation. Earlier turns are not used for the next answers."
    )
    assert client.asked[1].conversation_id == first
    assert newest.conversation_id == state.conversation_id
    assert state.conversation_id not in (None, first)
    assert (state.selected_ticker, state.selected_years) == ("AAPL", (2025,))
    # The note stands between the two turns.
    assert with_class(at.main, "rt-note") == [texts.NOTE_NEW_CONVERSATION]
    said = shown(area(at, theme.KEY_TURNS))
    assert said.index(QUESTION) < said.index(note.text) < said.index("And again?")

    ask(at, "And once more?")

    state = state_of(at)
    assert [type(item) for item in state.turns] == [Turn, Note, Turn, Turn]
    assert client.asked[2].conversation_id == newest.conversation_id == state.conversation_id
    assert with_class(at.main, "rt-note") == [texts.NOTE_NEW_CONVERSATION]


# --- PT-53 ----------------------------------------------------------------------------------

FIXED = {
    name: value for name, value in vars(texts).items() if name.isupper() and isinstance(value, str)
}
MARKERS = {
    "STEP_TOOL_ERROR": texts.STEP_TOOL_ERROR,
    "STEP_SECOND_ATTEMPT": texts.STEP_SECOND_ATTEMPT,
    "STEP_LIMIT": texts.STEP_LIMIT,
}
# The kinds of element that hold text, which ``drawn`` reads, and the kinds that hold none.
KINDS = {
    "html",
    "button",
    "checkbox",
    "toggle",
    "text_input",
    "chat_input",
    "selectbox",
    "radio",
    "expander",
    "status",
    "popover",
    "link_button",
    "error",
    "warning",
    "code",
} | {"column", "flex_container", "chat_message", "divider", "iframe"}


def _literals(template: str) -> list[str]:
    """The fixed pieces of a text with fields, in order: one more than it has fields."""
    parsed = list(string.Formatter().parse(template))
    literals = [literal for literal, _field, _spec, _conversion in parsed]
    return literals if parsed[-1][1] is None else [*literals, ""]


PATTERNS = {name: _literals(value) for name, value in FIXED.items() if "{" in value}


def _filled(text: str, literals: Sequence[str], accounted: Callable[[str], bool]) -> bool:
    """Whether ``text`` is a field, then ``literals[0]``, then a field, and so on, with
    every field accounted for."""
    literal, *rest = literals
    if not rest:
        field = text[: len(text) - len(literal)]
        return text.endswith(literal) and bool(field) and accounted(field)
    start = text.find(literal, 1)
    while start != -1:
        if accounted(text[:start]) and _filled(text[start + len(literal) :], rest, accounted):
            return True
        start = text.find(literal, start + 1)
    return False


def _plainly(value: Any) -> Any:
    """A value as dictionaries, lists, and plain values."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _plainly(getattr(value, field.name)) for field in dataclasses.fields(value)
        }
    if isinstance(value, dict):
        return {key: _plainly(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plainly(item) for item in value]
    return value


def _strings(value: Any) -> Iterator[str]:
    """Every string of a value, and what the shared functions of the API write from a
    label of a fiscal year and from a date."""
    if isinstance(value, str):
        yield value
        if len(value) == 10 and value[4] == value[7] == "-":
            yield english_date(date.fromisoformat(value))
    elif isinstance(value, dict):
        label = value.get("label") or value.get("fiscal_year_label")
        if isinstance(label, str):
            yield label.split(" (")[0]
            if isinstance(value.get("period_end"), str):
                yield year_label(label, date.fromisoformat(value["period_end"]))
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


class Accounts:
    """Decides whether a string that the page drew is accounted for (BR-U4-79): it is a
    text of ``ui/texts.py``; or such a text with its fields filled in; or data, which is
    what the backend sent or what the user typed; or one of the few ways in which the page
    puts such pieces side by side. Any other string is a text that the page made up."""

    def __init__(self, data: Iterable[Any]) -> None:
        self.data = set(_strings(_plainly(list(data))))
        self.used: set[str] = set()
        self._known: dict[str, bool] = {}

    def accounted(self, text: str) -> bool:
        if text not in self._known:
            self._known[text] = False  # a text is never accounted for by itself
            self._known[text] = self._check(text)
        return self._known[text]

    def _check(self, text: str) -> bool:
        names = {name for name, value in FIXED.items() if value == text}
        if names:
            self.used |= names
            return True
        if self._value(text):
            return True
        fitting = {
            name
            for name, literals in PATTERNS.items()
            if any(literals)
            and text.startswith(literals[0])
            and _filled(text[len(literals[0]) :], literals[1:], self.accounted)
        }
        self.used |= fitting
        return bool(fitting) or self._side_by_side(text)

    def _value(self, text: str) -> bool:
        """Data, a number, or values of the backend with a comma between them."""
        if text in self.data or text.isdigit():
            return True
        parts = text.split(texts.YEARS_JOIN)
        return len(parts) > 1 and all(self._value(part) for part in parts)

    def _pair(self, text: str) -> bool:
        """Two values of the backend with a space between them: a ticker and its years, a
        value and its unit, the message of a problem and the way to recover."""
        places = [place for place, character in enumerate(text) if character == " "]
        return any(self._value(text[:place]) and self._value(text[place + 1 :]) for place in places)

    def _side_by_side(self, text: str) -> bool:
        for name, marker in MARKERS.items():  # a step with its marker
            tail = f" [{marker}]"
            if text.endswith(tail) and self.accounted(text[: -len(tail)]):
                self.used.add(name)
                return True
        head = f"{texts.ERROR_TITLE} "  # the error box of a turn
        if text.startswith(head) and self.accounted(text[len(head) :]):
            self.used.add("ERROR_TITLE")
            return True
        head, tail = f"{texts.LIBRARY_PROBLEM} ", f" {texts.STATUS_QUESTIONS_OFF}"  # state 10
        if (
            text.startswith(head)
            and text.endswith(tail)
            and self._pair(text[len(head) : -len(tail)])
        ):
            self.used |= {"LIBRARY_PROBLEM", "STATUS_QUESTIONS_OFF"}
            return True
        parts = text.split(texts.YEARS_JOIN)
        if len(parts) > 1 and all(self.accounted(part) for part in parts):
            return True
        return self._pair(text)


class Look:
    """Reads the page at one moment of a scenario and keeps which texts it used."""

    def __init__(self) -> None:
        self.used: set[str] = set()
        self.looks = 0

    def __call__(self, at: Any, client: Any, *told: Any) -> None:
        assert not at.exception
        kinds = {node.type for node in nodes(at)}
        assert kinds <= KINDS, kinds - KINDS
        accounts = Accounts([*client.received, *client.events, *told])
        strange = [text for text in drawn(at) if not accounts.accounted(text)]
        assert strange == []
        self.used |= accounts.used
        self.looks += 1


def _welcome(backends: Backends, look: Look, monkeypatch: pytest.MonkeyPatch) -> None:
    at, client = page_on(backends.sample())
    look(at, client)
    at.text_input(key="library-search").set_value("zzz").run()
    look(at, client, "zzz")


def _an_answer_and_its_cards(
    backends: Backends, look: Look, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = backends.sample()
    kit.model.items.extend(rich_script(kit))
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    asked = "How much of revenue was net income?"
    ask(at, asked)
    look(at, client, asked)
    click(at, CITE_QUOTE)
    at.toggle(key="card-context").set_value(True).run()
    at.text_input(key="viewer-find-text").set_value("net sales").run()
    look(at, client, asked, "net sales")
    at.text_input(key="viewer-find-text").set_value("zebra").run()
    look(at, client, asked, "zebra")
    for citation in (CITE_QUOTED_FIGURE, CITE_FIGURE, CITE_CALCULATION_ROW, "operand-0"):
        click(at, citation)
        look(at, client, asked, "zebra")
    click(at, "viewer-enlarge")
    tick(at, "AAPL", 2024)
    look(at, client, asked, "zebra")
    untick(at, "AAPL", 2025, 2024)
    look(at, client, asked, "zebra")


def _a_comparison(backends: Backends, look: Look, monkeypatch: pytest.MonkeyPatch) -> None:
    formula = "percent_of = FY2025 Net income / FY2025 Revenue x 100"
    turn = answered_turn(
        p.answer(
            sentences=[p.sentence("Revenue rose.", REV25, REV_24_IN_25)],
            figures=[
                p.figure_row("Revenue", 2025, "$414.5 billion", REV25),
                p.figure_row("Revenue", 2024, "$391.0 billion", REV_24_IN_25, source_report=2025),
                p.figure_row(
                    "Share",
                    2025,
                    "24.4%",
                    CALCULATION,
                    unit="%",
                    formula=formula,
                    based_on_quoted=True,
                ),
                p.figure_row("Sales change", 2025, "6%", ITEM7_25, unit="%", quoted=True),
            ],
            quotes=[p.quote("The following discussion", ITEM7_25, 2025)],
            comparison=[
                p.comparison_row(
                    "Revenue",
                    "changed",
                    {
                        2024: [p.sentence("It was lower.", ITEM7_24)],
                        2025: [p.sentence("It was higher.", ITEM7_25)],
                    },
                ),
                p.comparison_row("Risks", "same", {2025: [p.sentence("No change.", ITEM7_25)]}),
                p.comparison_row("Staff", "only_some_years", {}),
                p.comparison_row("Leases", "incomplete", {}),
            ],
        ),
        p.sources(
            [
                p.figure_item(REV25),
                p.figure_item(REV_24_IN_25),
                p.calculation_item(CALCULATION),
                p.passage_item(ITEM7_25),
                p.passage_item(ITEM7_24),
            ],
            quote_marks=[p.quote_mark(0, 24)],
            figure_marks=[p.figure_mark() for _row in range(4)],
            calculations=[
                p.calculation(
                    CALCULATION,
                    [("1", "101,050,000,000", ITEM7_25), ("2", "414,530,000,000", REV25)],
                    formula=formula,
                    based_on_quoted=True,
                )
            ],
        ),
        years=(2024, 2025),
    )
    at, client = page_on(
        backends.sample(), turns=(turn,), selected_ticker="AAPL", selected_years=(2024, 2025)
    )
    look(at, client, turn)
    click(at, "cite-0-f2-0")
    look(at, client, turn)


def _turns_of_every_kind(backends: Backends, look: Look, monkeypatch: pytest.MonkeyPatch) -> None:
    outside = answered_turn(
        p.answer(
            gaps=["No supported statement on the weather."],
            notes=["The selected reports do not cover this question."],
            scope=transitions.SCOPE_OUTSIDE,
            suggestions=["What were the main risks?"],
        ),
        p.sources(complete=False),
        steps=0,
    )
    other = answered_turn(
        p.answer(
            sentences=[p.sentence("A statement without the details of its source.", ITEM7_25)],
            scope=transitions.SCOPE_OTHER_COMPANY,
        ),
        p.sources(),
    )
    steps = (
        p.step(1, kind="tool_error"),
        p.step(2, kind="second_attempt"),
        p.step(3, kind="limit_reached"),
        p.step(4),
    )
    failed = transitions.fail_turn(
        PageState(), "Why?", steps, "MODEL_ERROR", "The AI service did not respond. Try again."
    ).turns[-1]
    limited = dataclasses.replace(other, question="And the steps?", steps=steps)
    stopped = Turn(question="And then?", stopped=True)
    forgotten = Note("new_conversation", texts.NOTE_NEW_CONVERSATION)
    turns = (outside, forgotten, other, failed, limited, stopped)
    at, client = page_on(
        backends.sample(), turns=turns, selected_ticker="AAPL", selected_years=(2025,)
    )
    look(at, client, *turns)
    ask(at, "x" * 1001)
    look(at, client, *turns)


def _a_missing_card_and_the_text_mode(
    backends: Backends, look: Look, monkeypatch: pytest.MonkeyPatch
) -> None:
    gone = "AAPL-FY2019-ITEM7-0000"
    turn = answered_turn(
        p.answer(sentences=[p.sentence("It said so.", gone)]),
        p.sources([p.passage_item(gone, found=False)]),
    )
    at, client = page_on(
        backends.sample(), turns=(turn,), selected_ticker="AAPL", selected_years=(2025,)
    )
    click(at, "cite-0-s0-0")
    assert at.session_state["page_state"] == transitions.STATE_NO_EVIDENCE
    look(at, client, turn)

    monkeypatch.setenv(VIEWER_MODE_VARIABLE, "text")
    noted = answered_turn(
        p.answer(sentences=[p.sentence("The note says so.", NOTE_IDS[1])]),
        p.sources([p.passage_item(NOTE_IDS[1], section="Item 8, Note 1", title="Notes")]),
        ticker="QQQ",
        years=(2030,),
    )
    kit = backends.written(STATEMENT_REPORTS, statement_figures())
    at, client = page_on(kit, turns=(noted,), selected_ticker="QQQ", selected_years=(2030,))
    click(at, "cite-0-s0-0")
    assert frames(at) == []
    look(at, client, noted)


def _states_9_and_10(backends: Backends, look: Look, monkeypatch: pytest.MonkeyPatch) -> None:
    wire = Wire(backends.sample(revenue_script()))
    at, client = wired(wire)
    tick(at, "AAPL", 2025)
    ask(at, QUESTION)
    wire.kit = None
    at.run()
    assert at.session_state["page_state"] == transitions.STATE_BACKEND_DOWN
    look(at, client, QUESTION)
    for code in (INDEX_MISSING, LIBRARY_MISSING):
        at, client = page_on(backends.degraded(code, REPORTS))
        assert at.session_state["page_state"] == transitions.STATE_ERROR
        look(at, client)


def _a_question_that_runs(backends: Backends, look: Look, monkeypatch: pytest.MonkeyPatch) -> None:
    at, client = page_on(backends.sample(revenue_script()))
    tick(at, "AAPL", 2025)
    client.interrupt_after = 1
    ask(at, QUESTION)
    assert at.session_state["page_state"] == transitions.STATE_PROCESSING
    look(at, client, QUESTION)
    click(at, "stop")
    look(at, client, QUESTION)


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        (
            _welcome,
            "APP_NAME TAGLINE LIBRARY_TOGGLE LIBRARY_TOGGLE_HELP MODE_NONE STATUS_READY "
            "STATUS_FACTS LIBRARY_TITLE LIBRARY_SEARCH LIBRARY_NO_MATCH COMPANY_HEADING "
            "REPORT_ENDED REPORT_TICK_HELP REPORT_OPEN_HELP MAY_SEARCH MAY_SEARCH_NOTHING "
            "TICKED_COUNT LEGEND ASSISTANT_TITLE USING_NONE CLEAR WELCOME_CHAT INPUT_NO_YEAR "
            "VIEWER_TITLE WELCOME_TITLE WELCOME_1 WELCOME_2 WELCOME_3",
        ),
        (
            _an_answer_and_its_cards,
            "MODE_SINGLE MODE_COMPARISON USING BASED_ON STEPS_TITLE STEP_LINE PART_ANSWER "
            "PART_FIGURES PART_QUOTES PART_GAPS EMPTY_GAPS COL_FIGURE COL_VALUE COL_UNIT "
            "COL_SOURCE COL_NOTE NOTE_QUOTED QUOTE INPUT_PLACEHOLDER DOCUMENT_TITLE VIEWER_STORED "
            "SECTION SECTION_OPTION PREVIOUS NEXT BACK BACK_HELP OPEN_SEC REPORT_READING "
            "VIEW_OPTIONS FIND FIND_HELP FIND_COUNT FIND_HIT FIND_NONE ZOOM ZOOM_OPTION FIT "
            "ENLARGE RESTORE CARD_HEADING CARD_HEADING_PLAIN KIND_PASSAGE KIND_QUOTED_FIGURE "
            "KIND_FIGURE KIND_CALCULATION MARK_QUOTE MARK_VALUE FIELD_COMPANY FIELD_ID "
            "FIELD_LABEL FIELD_LINE_ITEM FIELD_VALUE FIELD_PERIOD FIELD_SOURCE_REPORT PERIOD_RANGE "
            "FIGURE_NOT_LOCATED OPEN_SOURCE_REPORT CALC_SAYS CALC_FORMULA CALC_RESULT CALC_INPUTS "
            "CALC_OPEN_INPUT SHOW_CONTEXT CONTEXT_FIRST CONTEXT_LAST SOURCE_LINE "
            "SOURCE_LINE_PASSAGE SOURCE_LINE_FIGURE CLOSE_CARD CITE_HELP NOTE_SELECTION_CHANGED "
            "NOTE_SELECTION_EMPTY",
        ),
        (
            _a_comparison,
            "COMPARISON_TITLE COL_ASPECT COL_STATUS STATUS_CHANGED STATUS_SAME STATUS_SOME "
            "STATUS_INCOMPLETE CELL_NOTHING CELL_NOT_IN_ANSWER CITE_WITH_YEAR QUOTE_WITH_YEAR "
            "NOTE_FROM_REPORT NOTE_BASED_ON_QUOTED CALC_BASED_ON_QUOTED",
        ),
        (
            _turns_of_every_kind,
            "SCOPE_OUTSIDE SCOPE_OTHER_COMPANY SUGGESTIONS SOURCES_INCOMPLETE EMPTY_ANSWER "
            "EMPTY_FIGURES EMPTY_QUOTES CITE_UNKNOWN ERROR_TITLE ERROR_STEPS STEP_TOOL_ERROR "
            "STEP_SECOND_ATTEMPT STEP_LIMIT STOPPED NOTE_NEW_CONVERSATION QUESTION_TOO_LONG "
            "NO_DOCUMENT",
        ),
        (
            _a_missing_card_and_the_text_mode,
            "EVIDENCE_NOT_FOUND EVIDENCE_GONE TEXT_MODE TEXT_MODE_TARGET CONTEXT_BEFORE "
            "CONTEXT_AFTER MARK_WHOLE",
        ),
        (
            _states_9_and_10,
            "BACKEND_DOWN RETRY STATUS_DOWN REQUEST_FAILED LIBRARY_PROBLEM STATUS_PROBLEM "
            "STATUS_PROBLEM_LINE STATUS_RECOVERY_LINE STATUS_QUESTIONS_OFF STATUS_BUILT_UNKNOWN "
            "INPUT_NOT_READY LIBRARY_EMPTY",
        ),
        (_a_question_that_runs, "WORKING STOP STOP_HELP INPUT_BUSY STOPPED"),
    ],
    ids=[
        "welcome",
        "an answer and its cards",
        "a comparison",
        "turns of every kind",
        "a missing card and the text mode",
        "states 9 and 10",
        "a question that runs",
    ],
)
def test_pt_53_every_text_that_the_page_draws_is_a_text_of_the_module_or_data(
    backends: Backends,
    monkeypatch: pytest.MonkeyPatch,
    scenario: Callable[[Backends, Look, pytest.MonkeyPatch], None],
    expected: str,
) -> None:
    """PT-53 (BR-U4-79): at every moment of the scenario, each string that the page draws
    (texts, labels, help texts, placeholders, options, messages) is a text of
    ``ui/texts.py``, such a text with data in its fields, or data of the backend or of the
    user; the page draws no kind of element that could hold another text; and the title of
    the browser tab is the text of the module. The texts named for the scenario were
    drawn, so the check did read them."""
    titles: list[str] = []
    real_config = st.set_page_config

    def recording_config(*args: Any, **options: Any) -> None:
        titles.append(options["page_title"])
        real_config(*args, **options)

    monkeypatch.setattr(st, "set_page_config", recording_config)
    look = Look()

    scenario(backends, look, monkeypatch)

    assert look.looks > 0 and set(titles) == {texts.PAGE_TITLE}
    assert set(expected.split()) <= FIXED.keys()
    assert sorted(set(expected.split()) - look.used) == []


def test_pt_53_the_check_refuses_a_text_that_is_not_of_the_module() -> None:
    """PT-53 (BR-U4-79): the check of the test above is not empty. A sentence, a label,
    and a filled-in text that ``ui/texts.py`` does not hold are refused, also when their
    words are words of the module or data; the same forms with a text of the module pass."""
    accounts = Accounts([{"name": "Sample Company Inc.", "ticker": "AAPL", "label": "FY2025"}])

    for made_up in (
        "Loading the report ...",
        "Figure Value",
        "Evidence of the report",
        "Sample Company Inc. is selected",
        "Using: Sample Company Inc.",
        "Evidence [1] - Summary",
        "1. A step that nobody sent.",
        f"{texts.ERROR_TITLE} Something went wrong.",
        "AAPL Retry",
    ):
        assert not accounts.accounted(made_up), made_up
    for known in (
        texts.RETRY,
        "Sample Company Inc. (AAPL)",
        "Using: Sample Company Inc. (AAPL) - FY2025 - Single-Year",
        "Evidence [1] - Passage",
        "AAPL FY2025",
        f"{texts.ERROR_TITLE} {texts.STREAM_BROKEN}",
    ):
        assert accounts.accounted(known), known
    assert {"RETRY", "COMPANY_HEADING", "USING", "MODE_SINGLE", "CARD_HEADING"} <= accounts.used


# --- PT-54 ----------------------------------------------------------------------------------

MARKUP = (
    '<script>alert("x")</script> **bold** costs $5 and $6 <img src=x onerror=alert(1)> '
    "[link](http://example.test) :material/home: `code`"
)
MARKUP_QUOTE = '<script>alert("x")</script> **bold** costs $5 and $6'
MARKUP_NAME = "Dollar & <b>Sign</b> $5 *Co* [x](y)"
MARKUP_LABEL = "FY2030 <i>*y*</i> $z$"
MARKUP_TITLE = "Discussion **of** $results$ <i>x</i>"
MARKUP_SENTENCE = "The report says **bold** costs $5 and $6 <b>now</b>."
MARKUP_GAP = "<b>margins</b> of $x$ and *y*"
MARKUP_SUGGESTIONS = [
    "What does <b>the</b> report say about *risks*?",
    "Which [costs](x) does the $report$ name?",
]
MARKUP_QUESTION = "What about <img src=x> $5 and **this**?"
MARKUP_REPORT = ReportSpec(
    "QQQ",
    MARKUP_NAME,
    2030,
    (("Item 7", MARKUP_TITLE, ("# Not a heading", MARKUP, "~~After~~ <u>it</u>")),),
    label=MARKUP_LABEL,
    period_end=date(2030, 6, 29),
)
MARKUP_ID = "QQQ-FY2030-ITEM7-0001"
OWN_TAG = re.compile(r'</?(?:div|span|mark)(?: class="[a-z0-9 -]+")?(?: aria-hidden="true")?>')
# What Markdown, LaTeX, or a directive of Streamlit acts on.
ACTIVE = set("\\`*_$[]<>~:#|")


def _own_markup_only(body: str) -> bool:
    """Whether a piece of markup holds no tag but the ones that the page writes itself: an
    element of text with a style class, and the mark of a passage."""
    rest = OWN_TAG.sub("", body)
    return "<" not in rest and ">" not in rest


def _escaped_for_markdown(text: str) -> bool:
    """Whether every character that Markdown would act on has a backslash before it."""
    place = 0
    while place < len(text):
        if text[place] == "\\":
            if place + 1 >= len(text) or text[place + 1] not in ACTIVE:
                return False
            place += 2
        elif text[place] in ACTIVE:
            return False
        else:
            place += 1
    return True


def _read_as_markdown(at: Any) -> list[str]:
    """Every string of the page that Streamlit reads as Markdown: labels, help texts, the
    options of a radio, and message boxes."""
    found: list[str] = []
    for node in nodes(at):
        kind = node.type
        if kind in ("button", "checkbox", "toggle", "text_input", "selectbox", "radio"):
            found += [node.label, node.help or ""]
            if kind == "radio":
                found += list(node.options)
        elif kind == "expander":
            found.append(node.label)
        elif kind == "popover":
            found.append(node.proto.popover.label)
        elif kind == "link_button":
            found += [node.proto.label, node.proto.help]
        elif kind in ("error", "warning"):
            found.append(node.value)
    return [text for text in found if text]


def _markup_page(backends: Backends) -> tuple[Any, Any, Any]:
    kit = backends.written([MARKUP_REPORT])
    assert kit.library.id_of("QQQ", 2030, "Item 7", 1) == MARKUP_ID
    kit.model.items.extend(
        [
            tool_calls(read("Item 7", 2030)),
            answer_message(
                make_answer(
                    answer=[sentence(MARKUP_SENTENCE, MARKUP_ID, topic="costs")],
                    quotes=[AgentQuote(text=MARKUP_QUOTE, evidence_id=MARKUP_ID, topic="costs")],
                    not_found=[AgentGap(topic=MARKUP_GAP)],
                    suggestions=MARKUP_SUGGESTIONS,
                )
            ),
        ]
    )
    at, client = page_on(kit)
    tick(at, "QQQ", 2030)
    ask(at, MARKUP_QUESTION)
    return kit, at, client


def test_pt_54_text_of_an_answer_and_of_a_report_that_looks_like_markup_is_drawn_as_text(
    backends: Backends,
) -> None:
    """PT-54 (BR-U4-80, BR-U4-103): the name of the company, the label of the year, the
    title of a section, the passages, the question, and the sentence, quote, gap, and
    suggestions of a checked answer hold ``<script>``, ``**bold**``, ``$5 and $6``, and
    more of the kind. Every piece of markup of the page holds them escaped and no tag of
    theirs; every label that Streamlit reads as Markdown holds them with each active
    character escaped, also the dollar sign; and the text that a reader sees is the
    original text."""
    kit, at, _client = _markup_page(backends)
    (turn,) = state_of(at).turns
    assert isinstance(turn, Turn) and turn.answer is not None and turn.error is None
    # The answer check let the texts pass unchanged, so the page has them to draw.
    assert [item.text for item in turn.answer.sentences] == [MARKUP_SENTENCE]
    assert [item.text for item in turn.answer.quotes] == [MARKUP_QUOTE]
    assert turn.answer.suggestions == MARKUP_SUGGESTIONS
    (gap,) = [item.text for item in turn.answer.gaps]
    assert MARKUP_GAP in gap

    click(at, "cite-0-q0-0")
    at.toggle(key="card-context").set_value(True).run()
    at.text_input(key="viewer-find-text").set_value("$5").run()

    assert not at.exception
    assert "markdown" not in {node.type for node in nodes(at)}
    markup = bodies(at)
    assert len(markup) >= 40 and all(_own_markup_only(body) for body in markup)
    (style,) = [item.body for item in at.html if item.body not in markup]
    assert (
        style.startswith("<style>") and "<script" not in style and "<script" not in "".join(markup)
    )
    # The pieces arrive escaped, character for character.
    chat = bodies(area(at, theme.KEY_TURNS))
    assert (
        '<div class="rt-text rt-question">What about &lt;img src=x&gt; $5 and **this**?</div>'
        in chat
    )
    assert (
        '<div class="rt-text">The report says **bold** costs $5 and $6 '
        "&lt;b&gt;now&lt;/b&gt;.</div>" in chat
    )
    assert (
        '<div class="rt-text">&quot;&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; **bold** '
        "costs $5 and $6&quot;</div>" in chat
    )
    assert f'<div class="rt-text">{escape(gap)}</div>' in chat and "&lt;b&gt;margins" in escape(gap)
    card = [item.body for item in area(at, "card").html]
    assert (
        '<div class="rt-passage"><mark>&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; **bold** '
        "costs $5 and $6</mark> &lt;img src=x onerror=alert(1)&gt; [link](http://example.test) "
        ":material/home: `code`</div>" in card
    )
    assert '<div class="rt-passage rt-plain"># Not a heading</div>' in card
    assert '<div class="rt-passage rt-plain">~~After~~ &lt;u&gt;it&lt;/u&gt;</div>' in card
    # What a reader sees is the original text.
    seen = [text_of(body) for body in markup]
    for original in (MARKUP_QUESTION, MARKUP_SENTENCE, f'"{MARKUP_QUOTE}"', gap, MARKUP):
        assert original in seen, original
    assert f"{MARKUP_NAME} - Form 10-K - {MARKUP_LABEL} (ended Jun 29, 2030)" in seen
    assert f"Using: {MARKUP_NAME} (QQQ) - {MARKUP_LABEL} - Single-Year" in seen
    (scope,) = [body for body in bodies(area(at, theme.KEY_TOP_BAR)) if 'class="rt-scope"' in body]
    assert "Dollar &amp; &lt;b&gt;Sign&lt;/b&gt; $5 *Co* [x](y)" in scope
    assert "FY2030 &lt;i&gt;*y*&lt;/i&gt; $z$" in scope

    # Labels, help texts, options of a radio, and message boxes are read as Markdown.
    read_as_markdown = _read_as_markdown(at)
    assert all(_escaped_for_markdown(text) for text in read_as_markdown)
    shown_labels = [plain(text) for text in read_as_markdown]
    for original in (
        f"{MARKUP_NAME} (QQQ)",
        MARKUP_LABEL,
        *MARKUP_SUGGESTIONS,
        f"Passage, {MARKUP_LABEL}, Item 7",
        f"Item 7: {MARKUP}",
    ):
        assert original in shown_labels, original
    assert [at.button(key=f"suggest-0-{place}").label for place in (0, 1)] == [
        "What does \\<b\\>the\\</b\\> report say about \\*risks\\*?",
        "Which \\[costs\\](x) does the \\$report\\$ name?",
    ]
    assert at.sidebar.expander[0].label == (
        "Dollar & \\<b\\>Sign\\</b\\> \\$5 \\*Co\\* \\[x\\](y) (QQQ)"
    )
    assert at.radio(key="viewer-year").options == ["FY2030 \\<i\\>\\*y\\*\\</i\\> \\$z\\$"]
    # A list of options and a block of code are not read as Markdown: they hold the text.
    assert at.selectbox(key="viewer-section").options == [f"Item 7 - {MARKUP_TITLE}"]
    (line,) = [item.value for item in at.get("code")]
    assert line == (
        f"{MARKUP_NAME} | Form 10-K | {MARKUP_LABEL} (ended Jun 29, 2030) | "
        f"Item 7 - {MARKUP_TITLE} | {MARKUP_ID} | https://www.sec.gov/Archives/QQQ/2030"
    )

    # The document page of the backend, at the address that the frame was given.
    document = kit.client.get(frames(at)[0])
    assert document.status_code == 200
    assert "<script" not in document.text and "<img" not in document.text
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in document.text


def test_pt_54_a_suggestion_that_looks_like_markup_is_sent_as_the_text_that_it_is(
    backends: Backends,
) -> None:
    """PT-54 (BR-U4-80, BR-U4-103): the escaping is for the eye only. A click on a
    suggested question sends the original text, and the hit of a search in text with
    dollar signs opens the passage with exactly the words marked."""
    kit, at, client = _markup_page(backends)
    kit.model.items.extend(
        [tool_calls(read("Item 7", 2030)), answer_message(make_answer(answer=[]))]
    )

    click(at, "suggest-0-1")

    assert not at.exception
    assert [asked.question for asked in client.asked] == [MARKUP_QUESTION, MARKUP_SUGGESTIONS[1]]
    assert shown(messages(at)[2]) == [MARKUP_SUGGESTIONS[1]]

    at.text_input(key="viewer-find-text").set_value("$5").run()
    click(at, "hit-0")

    assert not at.exception
    target = state_of(at).viewer_target
    assert target is not None and target.evidence_id == MARKUP_ID and target.mark is not None
    assert MARKUP[target.mark.start : target.mark.end] == "$5"
    document = kit.client.get(frames(at)[0])
    assert document.status_code == 200 and "<mark>$5</mark>" in document.text
    assert "<script" not in document.text


# --- PT-58 (priority 2) ---------------------------------------------------------------------


def test_pt_58_stop_ends_a_running_question_and_the_next_question_works(
    backends: Backends,
) -> None:
    """PT-58 (BR-U4-123), the half of the page. ``AppTest`` has no browser and cannot
    click while a script runs, so that a click on Stop closes the stream is only provable
    in a browser; that the backend cancels a question whose stream was closed is IT-A-17.

    Here the run of the page ends in the middle of the stream, as Streamlit ends it when
    a control is used. The page then shows an enabled Stop and the steps so far. The run
    that the click on Stop starts stores the turn as stopped: it says so, shows no part of
    an answer, and sends nothing again. The page unlocks and answers the next question."""
    kit = backends.sample([*revenue_script(), *revenue_script()])
    at, client = page_on(kit)
    tick(at, "AAPL", 2025)
    client.interrupt_after = 1

    ask(at, QUESTION)

    running = state_of(at)
    assert (running.busy, running.in_flight, running.pending_question) == (True, QUESTION, None)
    assert at.session_state["page_state"] == transitions.STATE_PROCESSING
    stop = at.button(key="stop")
    assert (stop.label, stop.help, stop.disabled) == (texts.STOP, texts.STOP_HELP, False)
    assert client.trace == ["step line"] and len(running.turns) == 0
    (status,) = at.get("status")
    assert status.label == texts.WORKING and len(shown(status)) == 1

    click(at, "stop")

    assert not at.exception
    state = state_of(at)
    assert (state.busy, state.in_flight, state.pending_question) == (False, None, None)
    assert state.turns == (Turn(question=QUESTION, stopped=True),)
    question, reply = messages(at)
    assert shown(question) == [QUESTION] and shown(reply) == []
    assert [plain(item.value) for item in reply.get("warning")] == [texts.STOPPED]
    assert texts.STOPPED == "You stopped this question. No answer is shown."
    said = shown(at.main)
    assert texts.PART_ANSWER not in said and STATED not in said and cite_keys(at) == []
    assert len(area(at, theme.KEY_TURNS).expander) == 0 and boxes(at, "error") == []
    assert "stop" not in keys(at) and len(at.get("status")) == 0
    assert client.sent("POST") == ["/api/questions"]  # the question was not sent again
    box = at.chat_input(key="question")
    assert (box.disabled, box.placeholder) == (False, texts.INPUT_PLACEHOLDER)
    assert [item.disabled for item in at.checkbox] == [False, False]

    ask(at, "And now?")

    assert not at.exception
    first, second = state_of(at).turns
    assert isinstance(first, Turn) and first.stopped
    assert isinstance(second, Turn) and second.answer is not None and not second.stopped
    assert client.asked[1].conversation_id is None
    assert STATED in shown(messages(at)[3]) and boxes(at, "warning") == [texts.STOPPED]


def test_pt_58_a_run_that_ended_inside_a_stream_is_stored_as_a_stopped_turn(
    backends: Backends,
) -> None:
    """PT-58 (BR-U4-123), the half of the page: the state that a stopped run leaves behind
    (busy, a question in flight, none pending) becomes a stopped turn after the earlier
    turns at the next run; nothing is sent; the next question is answered. That a click
    closes the stream is only provable in a browser."""
    kit = backends.sample(revenue_script())
    earlier = answered_turn(
        p.answer(sentences=[p.sentence("Revenue rose.", ITEM7_25)]),
        p.sources([p.passage_item(ITEM7_25)]),
    )
    at, client = page_on(
        kit,
        turns=(earlier,),
        selected_ticker="AAPL",
        selected_years=(2025,),
        busy=True,
        in_flight="q",
        pending_question=None,
    )

    assert not at.exception
    state = state_of(at)
    assert (state.busy, state.in_flight) == (False, None)
    assert state.turns == (earlier, Turn(question="q", stopped=True))
    assert client.sent("POST") == [] and len(kit.model.calls) == 0
    assert boxes(at, "warning") == [texts.STOPPED]
    assert [shown(message) for message in messages(at)[2:]] == [["q"], []]
    assert "Revenue rose." in shown(messages(at)[1])
    assert not at.chat_input(key="question").disabled and "stop" not in keys(at)

    ask(at, QUESTION)

    newest = state_of(at).turns[-1]
    assert len(state_of(at).turns) == 3
    assert isinstance(newest, Turn) and newest.answer is not None
    assert len(kit.model.calls) == 2 and STATED in shown(area(at, theme.KEY_TURNS))
