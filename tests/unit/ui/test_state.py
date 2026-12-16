"""The transitions of the page state (U4): UT-P-01 to UT-P-13."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from reporttrace.api.schemas import ErrorBody, HealthResponse, ProblemSchema
from reporttrace.ui import state as s
from reporttrace.ui import texts
from reporttrace.ui.state import (
    CardRef,
    DocumentRef,
    Note,
    PageState,
    Turn,
    ViewerTarget,
)
from tests.fakes import page as p

P1 = "QQQ-FY2030-ITEM7-0000"
P2 = "QQQ-FY2029-ITEM7-0000"
F1 = "QQQ-FIG-REV-FY2030-R2030"


def _ticked(state: PageState, *years: int, ticker: str = "QQQ") -> PageState:
    for year in years:
        state = s.toggle_year(state, ticker, year, True)
    return state


def _answered(state: PageState, conversation_id: str = "c1", **options: Any) -> PageState:
    state = s.begin_stream(s.start_question(state, "What happened?"))
    event = p.answer_event(
        p.answer([p.sentence("Sales rose.", P1)]),
        p.sources([p.passage_item(P1)]),
        conversation_id=conversation_id,
        **options,
    )
    return s.finish_turn(state, "What happened?", event, state.conversation_id)


def _health(*problems: str, questions: bool = True) -> HealthResponse:
    return HealthResponse(
        status="degraded" if problems else "ok",
        library_loaded=True,
        index_ready=not problems,
        embedding_model_matches=True,
        questions_enabled=questions and not problems,
        companies=1,
        reports=2,
        library_built_at=None,
        library_embedding_model="m",
        configured_embedding_model="m",
        problems=[ProblemSchema(code=code, message="m", recovery="r") for code in problems],  # type: ignore[arg-type]
    )


# --- UT-P-01 to UT-P-04 ---------------------------------------------------------------------


def test_ut_p_01_ticks_give_the_selection_in_ascending_order_and_the_mode() -> None:
    state = PageState()
    assert s.mode_of(state.selected_years) == s.MODE_NONE
    assert s.mode_text(state.selected_years) == texts.MODE_NONE

    state = s.toggle_year(state, "QQQ", 2030, True)
    assert (state.selected_ticker, state.selected_years) == ("QQQ", (2030,))
    assert s.mode_text(state.selected_years) == texts.MODE_SINGLE

    state = s.toggle_year(state, "QQQ", 2027, True)  # not next to each other
    state = s.toggle_year(state, "QQQ", 2029, True)
    assert state.selected_years == (2027, 2029, 2030)
    assert s.mode_text(state.selected_years) == texts.MODE_COMPARISON

    state = s.toggle_year(state, "QQQ", 2029, False)
    assert state.selected_years == (2027, 2030)
    assert s.mode_of(state.selected_years) == s.MODE_COMPARISON
    assert s.toggle_year(state, "QQQ", 2030, True) is state  # already ticked
    assert s.toggle_year(state, "QQQ", 2025, False) is state  # was not ticked
    assert s.toggle_year(state, "RRR", 2030, False) is state  # another company, no tick

    state = s.toggle_year(s.toggle_year(state, "QQQ", 2027, False), "QQQ", 2030, False)
    assert (state.selected_ticker, state.selected_years) == (None, ())


def test_ut_p_02_a_tick_in_another_company_makes_it_the_selection() -> None:
    state = _ticked(PageState(), 2029, 2030)

    state = s.toggle_year(state, "RRR", 2028, True)

    assert (state.selected_ticker, state.selected_years) == ("RRR", (2028,))


def test_ut_p_03_a_fourth_tick_is_refused_with_the_message() -> None:
    state = _ticked(PageState(), 2028, 2029, 2030)

    refused = s.toggle_year(state, "QQQ", 2027, True)

    assert refused.selected_years == (2028, 2029, 2030)
    assert refused.message == texts.MAX_YEARS
    assert replace(refused, message=None) == state
    # The next accepted action clears the message.
    assert s.toggle_year(refused, "QQQ", 2030, False).message is None


def test_ut_p_04_a_change_of_the_selection_keeps_the_turns_and_forgets_the_conversation() -> None:
    state = _answered(_ticked(PageState(), 2030))
    assert state.conversation_id == "c1"
    turn = state.turns[0]

    changed = s.toggle_year(state, "QQQ", 2029, True, lambda t, y: f"now {t} {y}")

    assert changed.turns[0] is turn
    assert changed.turns[1] == Note("selection_changed", "now QQQ (2029, 2030)")
    assert changed.conversation_id is None
    assert changed.stale_conversation == "c1"
    # Several changes in a row leave one note, with the last selection.
    again = s.toggle_year(changed, "QQQ", 2028, True, lambda t, y: f"now {t} {y}")
    assert [type(item) for item in again.turns] == [Turn, Note]
    assert again.turns[1].text == "now QQQ (2028, 2029, 2030)"  # type: ignore[union-attr]
    assert again.stale_conversation == "c1"
    # With nothing ticked the note says so.
    empty = s.toggle_year(state, "QQQ", 2030, False)
    assert empty.turns[1] == Note("selection_changed", texts.NOTE_SELECTION_EMPTY)
    # Without a turn there is nothing to mark.
    assert s.toggle_year(_ticked(PageState(), 2030), "QQQ", 2029, True).turns == ()
    assert "QQQ" in s.describe_plainly("QQQ", (2029, 2030))


# --- UT-P-05 to UT-P-08 ---------------------------------------------------------------------


def test_ut_p_05_opening_a_report_changes_only_the_document_and_its_history() -> None:
    state = _answered(_ticked(PageState(), 2030))

    opened = s.open_report(state, "RRR", 2027)

    assert opened.active_document == DocumentRef("RRR", 2027)
    assert opened.viewer_target is None
    assert len(opened.viewer_history) == 1
    assert opened.viewer_history[0].document == DocumentRef("QQQ", 2030)
    same = replace(
        opened,
        active_document=state.active_document,
        viewer_target=state.viewer_target,
        viewer_history=state.viewer_history,
    )
    assert same == state
    assert s.open_report(opened, "RRR", 2027) is opened
    section = s.set_section(opened, 3)
    assert section.viewer_target == ViewerTarget(section_index=3)
    assert (section.selected_years, section.conversation_id) == ((2030,), "c1")
    assert s.set_section(PageState(), 2) == PageState()


def test_ut_p_06_only_the_first_tick_opens_its_report() -> None:
    first = s.toggle_year(PageState(), "QQQ", 2029, True)
    assert first.active_document == DocumentRef("QQQ", 2029)

    second = s.toggle_year(first, "QQQ", 2030, True)
    other = s.toggle_year(second, "RRR", 2028, True)

    assert second.active_document == DocumentRef("QQQ", 2029)
    assert other.active_document == DocumentRef("QQQ", 2029)
    reading = s.open_report(PageState(), "RRR", 2027)
    assert s.toggle_year(reading, "QQQ", 2030, True).active_document == DocumentRef("RRR", 2027)


def test_ut_p_07_a_citation_sets_the_card_and_the_target_and_pushes_the_place_before() -> None:
    state = _answered(_ticked(PageState(), 2029, 2030))
    turn = state.turns[0]
    assert isinstance(turn, Turn)
    card = CardRef("passage", P2, 0, quote=0)
    target = ViewerTarget(evidence_id=P2, mark=p.span(3, 9))

    after = s.follow_citation(state, card, turn, DocumentRef("QQQ", 2029), target)

    assert (after.card, after.card_turn) == (card, turn)
    assert (after.active_document, after.viewer_target) == (DocumentRef("QQQ", 2029), target)
    assert after.viewer_counter == state.viewer_counter + 1
    assert after.viewer_history[-1] == s.ViewerPlace(DocumentRef("QQQ", 2029), None, None, None)
    assert (after.selected_ticker, after.selected_years) == ("QQQ", (2029, 2030))
    assert after.conversation_id == state.conversation_id
    assert after.turns == state.turns
    # A filed figure or a calculation opens its card and does not move the viewer.
    figure = s.follow_citation(after, CardRef("figure", F1, 0, figure_row=0), turn)
    assert figure.card == CardRef("figure", F1, 0, figure_row=0)
    assert (figure.active_document, figure.viewer_target) == (DocumentRef("QQQ", 2029), target)
    assert figure.viewer_counter == after.viewer_counter + 1
    assert s.close_card(figure).card is None and s.close_card(figure).card_turn is None
    assert s.set_card_context(figure, True).card_context is True
    assert s.follow_citation(s.set_card_context(figure, True), card, turn).card_context is False


def test_ut_p_07_the_target_of_a_citation_comes_from_the_sources_only() -> None:
    item = p.passage_item(P1)
    found = p.sources(
        [item, p.figure_item(F1)],
        quote_marks=[p.quote_mark(4, 9), p.quote_mark()],
        figure_marks=[
            p.figure_mark("cell", (10, 30), (20, 25), 2030),
            p.figure_mark("row", (10, 30)),
            p.figure_mark("value", cell=(40, 45)),
            p.figure_mark("passage"),
            p.figure_mark("none"),
        ],
    )

    assert s.citation_target(item, found) == ViewerTarget(evidence_id=P1)
    assert s.citation_target(item, found, quote=0) == ViewerTarget(P1, mark=p.span(4, 9))
    assert s.citation_target(item, found, quote=1) == ViewerTarget(evidence_id=P1)
    assert s.citation_target(item, found, quote=7) == ViewerTarget(evidence_id=P1)
    assert s.citation_target(item, found, figure_row=0) == ViewerTarget(
        P1, row=p.span(10, 30), cell=p.span(20, 25)
    )
    assert s.citation_target(item, found, figure_row=1) == ViewerTarget(P1, row=p.span(10, 30))
    assert s.citation_target(item, found, figure_row=2) == ViewerTarget(P1, mark=p.span(40, 45))
    assert s.citation_target(item, found, figure_row=3) == ViewerTarget(evidence_id=P1)
    assert s.citation_target(p.figure_item(F1), found, figure_row=4) is None
    assert s.citation_target(p.calculation_item("CALC-001"), found) is None
    assert s.citation_target(p.passage_item(P1, found=False), found, quote=0) is None


def test_ut_p_08_back_restores_the_place_before_and_the_history_is_limited() -> None:
    state = _answered(_ticked(PageState(), 2030))
    turn = state.turns[0]
    assert isinstance(turn, Turn)
    assert s.go_back(state) is state

    first = s.follow_citation(
        state, CardRef("passage", P1, 0), turn, DocumentRef("QQQ", 2030), ViewerTarget(P1)
    )
    second = s.follow_citation(
        first, CardRef("passage", P2, 0), turn, DocumentRef("QQQ", 2029), ViewerTarget(P2)
    )

    back = s.go_back(second)
    assert (back.active_document, back.viewer_target) == (
        DocumentRef("QQQ", 2030),
        ViewerTarget(P1),
    )
    assert back.card == CardRef("passage", P1, 0) and back.card_turn is turn
    assert back.viewer_counter == second.viewer_counter + 1
    start = s.go_back(back)
    assert (start.active_document, start.viewer_target, start.card) == (
        DocumentRef("QQQ", 2030),
        None,
        None,
    )
    assert start.viewer_history == () and s.go_back(start) is start
    assert (start.selected_years, start.conversation_id) == ((2030,), "c1")

    many = state
    for number in range(30):
        many = s.follow_citation(
            many, CardRef("passage", P1, 0), turn, DocumentRef("QQQ", 2030), ViewerTarget(P1)
        )
        many = s.set_section(many, number)
    assert len(many.viewer_history) == s.HISTORY_LIMIT == 20
    assert many.viewer_history[-1].target == ViewerTarget(section_index=28)


# --- UT-P-09 to UT-P-11 ---------------------------------------------------------------------


def test_ut_p_09_clear_empties_the_chat_and_keeps_selection_document_and_card() -> None:
    state = _answered(_ticked(PageState(), 2030))
    turn = state.turns[0]
    assert isinstance(turn, Turn)
    state = s.follow_citation(
        state, CardRef("passage", P1, 0), turn, DocumentRef("QQQ", 2030), ViewerTarget(P1)
    )

    cleared = s.clear_conversation(state)

    assert cleared.turns == () and cleared.conversation_id is None
    assert cleared.stale_conversation == "c1"
    assert (cleared.selected_ticker, cleared.selected_years) == ("QQQ", (2030,))
    assert cleared.active_document == state.active_document
    assert cleared.viewer_target == state.viewer_target
    assert cleared.card == state.card and cleared.card_turn is turn
    assert s.clear_conversation(PageState()).stale_conversation is None


def test_ut_p_10_another_conversation_id_than_the_one_sent_adds_the_note() -> None:
    state = _answered(_ticked(PageState(), 2030), "c1")
    assert [type(item) for item in state.turns] == [Turn]  # the first answer: no note

    same = _answered(state, "c1")
    assert [type(item) for item in same.turns] == [Turn, Turn]
    assert same.conversation_id == "c1"

    restarted = _answered(same, "c2")
    assert [type(item) for item in restarted.turns] == [Turn, Turn, Note, Turn]
    assert restarted.turns[2] == Note("new_conversation", texts.NOTE_NEW_CONVERSATION)
    assert restarted.conversation_id == "c2"
    # After a change of the selection no ID is sent, so no such note is added.
    changed = _answered(s.toggle_year(restarted, "QQQ", 2029, True), "c3")
    assert [item.kind for item in changed.turns if isinstance(item, Note)] == [
        "new_conversation",
        "selection_changed",
    ]
    # An error line without an ID keeps the ID that the page has.
    busy = s.begin_stream(s.start_question(changed, "Again?"))
    failed = s.finish_turn(
        busy, "Again?", p.error_event("CONVERSATION_BUSY", conversation_id=None), "c3"
    )
    assert failed.conversation_id == "c3"
    assert isinstance(failed.turns[-1], Turn) and failed.turns[-1].error is not None
    assert failed.turns[-1].answer is None and len(failed.turns[-1].steps) == 1


def test_ut_p_11_sending_locks_the_page_and_the_final_line_or_a_failure_unlocks_it() -> None:
    state = _ticked(PageState(), 2030)

    sent = s.start_question(state, "  What was revenue?  ")
    assert (sent.busy, sent.pending_question) == (True, "What was revenue?")
    assert s.start_question(sent, "Another one") is sent  # one question at a time
    flying = s.begin_stream(sent)
    assert (flying.busy, flying.pending_question, flying.in_flight) == (
        True,
        None,
        "What was revenue?",
    )

    done = s.finish_turn(flying, "What was revenue?", p.answer_event(), None)
    assert (done.busy, done.pending_question, done.in_flight) == (False, None, None)
    failed = s.fail_turn(flying, "What was revenue?", (p.step(1),), "BAD_RESPONSE", "broken")
    assert (failed.busy, failed.pending_question, failed.in_flight) == (False, None, None)
    turn = failed.turns[-1]
    assert isinstance(turn, Turn) and turn.answer is None and turn.selection is None
    assert turn.error is not None and (turn.error.code, turn.error.message) == (
        "BAD_RESPONSE",
        "broken",
    )
    assert turn.steps == (p.step(1),)
    stopped = s.stop_turn(flying)
    assert stopped.busy is False and stopped.turns[-1] == Turn("What was revenue?", stopped=True)
    assert s.stop_turn(replace(state, busy=True)).busy is False

    for text, reason in (
        ("", texts.QUESTION_EMPTY),
        ("   \n ", texts.QUESTION_EMPTY),
        ("q" * 1001, texts.QUESTION_TOO_LONG),
    ):
        refused = s.start_question(state, text)
        assert (refused.busy, refused.pending_question, refused.message) == (False, None, reason)
    assert s.start_question(state, "q" * 1000).busy is True
    assert s.start_question(PageState(), "Why?").message == texts.INPUT_NO_YEAR
    assert s.question_problem("Why?") is None


# --- UT-P-12 --------------------------------------------------------------------------------


def test_ut_p_12_each_of_the_ten_states_is_named_for_its_conditions() -> None:
    ok = _health()
    one = _ticked(PageState(), 2030)
    two = _ticked(PageState(), 2029, 2030)
    answered = _answered(one)
    turn = answered.turns[0]
    assert isinstance(turn, Turn)
    carded = s.follow_citation(answered, CardRef("passage", P1, 0), turn)
    outside = s.finish_turn(
        s.begin_stream(s.start_question(one, "Weather?")),
        "Weather?",
        p.answer_event(p.answer(gaps=["Not covered."], scope="outside_reports")),
        None,
    )
    nothing = s.finish_turn(
        s.begin_stream(s.start_question(one, "Why?")), "Why?", p.answer_event(), None
    )
    failed = s.fail_turn(s.begin_stream(s.start_question(one, "Why?")), "Why?", (), "X", "m")

    assert s.page_state(True, ok, PageState()) == s.STATE_WELCOME == 1
    assert s.page_state(True, ok, s.toggle_year(answered, "QQQ", 2030, False)) == 2
    assert s.page_state(True, ok, s.open_report(PageState(), "QQQ", 2030)) == s.STATE_NO_REPORT
    assert s.page_state(True, ok, one) == s.STATE_SINGLE_YEAR == 3
    assert s.page_state(True, ok, two) == s.STATE_COMPARISON == 4
    assert s.page_state(True, ok, s.start_question(one, "Why?")) == s.STATE_PROCESSING == 5
    assert s.page_state(True, ok, answered) == s.STATE_ANSWER == 6
    assert s.page_state(True, ok, carded) == s.STATE_EVIDENCE == 7
    assert s.page_state(True, ok, outside) == s.STATE_NO_EVIDENCE == 8
    assert s.page_state(True, ok, nothing) == s.STATE_NO_EVIDENCE
    assert s.page_state(True, ok, carded, card_missing=True) == s.STATE_NO_EVIDENCE
    assert s.page_state(False, None, carded) == s.STATE_BACKEND_DOWN == 9
    assert s.page_state(True, None, one) == s.STATE_BACKEND_DOWN
    assert s.page_state(True, _health("INDEX_MISSING"), carded) == s.STATE_ERROR == 10
    assert s.page_state(True, ok, failed) == s.STATE_ERROR
    # The order: an error of the newest turn comes before a card; busy before an answer.
    assert s.page_state(True, ok, replace(carded, busy=True)) == s.STATE_PROCESSING
    assert s.page_state(False, ok, replace(carded, busy=True)) == s.STATE_BACKEND_DOWN


@pytest.mark.parametrize("reachable", [True, False])
@pytest.mark.parametrize("problem", [(), ("LIBRARY_EMPTY",)])
@pytest.mark.parametrize("busy", [True, False])
@pytest.mark.parametrize("years", [(), (2030,), (2029, 2030)])
@pytest.mark.parametrize("turns", ["none", "answer", "error", "empty"])
@pytest.mark.parametrize("card", [True, False])
def test_ut_p_12_exactly_one_state_for_any_input(
    reachable: bool,
    problem: tuple[str, ...],
    busy: bool,
    years: tuple[int, ...],
    turns: str,
    card: bool,
) -> None:
    state = replace(PageState(), selected_ticker="QQQ" if years else None, selected_years=years)
    if turns == "answer":
        state = replace(state, turns=(Turn("q", answer=p.answer([p.sentence("x", P1)])),))
    elif turns == "empty":
        state = replace(state, turns=(Turn("q", answer=p.answer()),))
    elif turns == "error":
        state = replace(state, turns=(Turn("q", error=ErrorBody(code="X", message="m")),))
    state = replace(state, busy=busy, card=CardRef("passage", P1, 0) if card else None)

    named = s.page_state(reachable, _health(*problem), state)

    assert named in range(1, 11)
    assert named == s.page_state(reachable, _health(*problem), state)
    lock = s.input_lock(reachable, _health(*problem), state)
    if busy:
        assert lock == texts.INPUT_BUSY
    elif not reachable:
        assert lock == texts.BACKEND_DOWN
    elif problem:
        assert lock == texts.INPUT_NOT_READY
    elif not years:
        assert lock == texts.INPUT_NO_YEAR
    else:
        assert lock is None


def test_the_input_is_locked_while_questions_are_switched_off() -> None:
    one = _ticked(PageState(), 2030)
    assert s.input_lock(True, _health(questions=False), one) == texts.INPUT_NOT_READY
    assert s.input_lock(True, None, one) == texts.BACKEND_DOWN


# --- UT-P-13 --------------------------------------------------------------------------------


def test_ut_p_13_citations_are_numbered_by_first_appearance_in_the_whole_turn() -> None:
    checked = p.answer(
        sentences=[p.sentence("One.", "B", "A"), p.sentence("Two.", "A", "C")],
        figures=[p.figure_row("Revenue", 2030, "1", "D"), p.figure_row("Share", 2030, "2", "B")],
        quotes=[p.quote("words", "E", 2030), p.quote("more", "A", 2030)],
        comparison=[
            p.comparison_row(
                "Risk",
                "changed",
                {2030: [p.sentence("Now.", "G")], 2029: [p.sentence("Then.", "F")]},
            )
        ],
    )

    numbers = s.citation_numbers(checked)

    assert numbers == {"B": 1, "A": 2, "C": 3, "D": 4, "E": 5, "F": 6, "G": 7}
    assert s.citation_numbers(p.answer()) == {}


def test_the_state_is_kept_in_the_session_under_its_own_keys() -> None:
    session: dict[str, Any] = {"selected_ticker": "QQQ", "another_key": 1}

    state = s.load(session)
    assert state == replace(PageState(), selected_ticker="QQQ")
    s.save(session, s.toggle_library(replace(state, selected_years=(2030,))))

    assert session["selected_years"] == (2030,) and session["library_open"] is False
    assert session["another_key"] == 1
    assert set(s.STATE_KEYS) <= set(session)
    assert {"selected_ticker", "selected_years", "active_document", "viewer_target"} <= set(
        s.STATE_KEYS
    )
    assert s.toggle_library(s.toggle_library(state)) == state
    wide = s.set_view(state, zoom=125, fit=True, wide=True)
    assert (wide.viewer_zoom, wide.viewer_fit, wide.view_wide) == (125, True, True)
    assert s.set_view(wide) == wide
    hit = s.open_hit(s.open_report(state, "QQQ", 2030), P1, p.span(2, 7), "sales")
    assert hit.viewer_target == ViewerTarget(P1, mark=p.span(2, 7)) and hit.viewer_find == "sales"
    assert s.open_hit(PageState(), P1, p.span(2, 7), "sales") == PageState()
    firsts = {1: "QQQ-FY2030-ITEM1-0000", 2: "QQQ-FY2030-ITEM7-0000"}
    assert s.section_of("QQQ-FY2030-ITEM7-0004", firsts) == 2
    assert s.section_of("QQQ-FY2030-ITEM9-0000", firsts) is None
    assert s.section_of(None, firsts) is None
