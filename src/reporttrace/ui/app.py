"""The page of ReportTrace: ``streamlit run`` starts this file (the launcher does so).

One run draws the top bar, the Report Library in the sidebar, the assistant at the left,
and the Document Viewer at the right, from the session state and from the answers of the
backend. A question takes two runs: the first run takes the question and locks the page,
the second run draws every control disabled and then reads the stream (BR-U4-85).

The page reads two variables of the environment, the address of the backend and the mode of
the viewer. It loads no settings, no ``.env``, and no secret (BR-U4-99).
"""

from __future__ import annotations

import contextlib

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from reporttrace.api.schemas import CompanySchema, HealthResponse, StepEventSchema, StepSchema
from reporttrace.ui import state as transitions
from reporttrace.ui import texts, theme, views
from reporttrace.ui.client import (
    BackendAddressError,
    BackendClient,
    BackendError,
    BackendUnavailable,
    viewer_mode,
)
from reporttrace.ui.state import PageState

COMPANIES_KEY = "companies_cache"
NORMAL_WIDTHS = [55, 45]
WIDE_WIDTHS = [35, 65]


def _client() -> BackendClient | None:
    """The client of the session. A test puts its own client into the session first."""
    session = st.session_state
    client = session.get(views.CLIENT_KEY)
    if isinstance(client, BackendClient):
        return client
    try:
        client = BackendClient()
    except BackendAddressError:
        return None
    session[views.CLIENT_KEY] = client
    return client


def _health(client: BackendClient) -> tuple[HealthResponse | None, bool]:
    try:
        return client.health(), True
    except (BackendUnavailable, BackendError):
        return None, False


def _companies(
    client: BackendClient, health: HealthResponse | None
) -> tuple[list[CompanySchema], str | None]:
    """The companies of the library; when the request fails, the list of the last
    successful request (BR-U4-92)."""
    session = st.session_state
    kept: list[CompanySchema] = session.get(COMPANIES_KEY, [])
    if health is None:
        return kept, None
    if not health.library_loaded:
        return [], None
    try:
        companies = client.companies()
    except (BackendError, BackendUnavailable) as error:
        return kept, error.message
    session[COMPANIES_KEY] = companies
    return companies, None


def _housekeeping(client: BackendClient, state: PageState) -> PageState:
    """What the run before left to do."""
    session = st.session_state
    if state.stale_conversation is not None:
        # The backend may forget the conversation that the page left. A failure of this
        # call changes nothing: the next question starts a new conversation in any case.
        with contextlib.suppress(BackendError, BackendUnavailable):
            client.clear(state.stale_conversation)
        session["stale_conversation"] = None
    if state.busy and state.pending_question is None and state.in_flight is not None:
        # The run that read the stream ended before its final line (Stop, priority 2).
        transitions.save(session, transitions.stop_turn(transitions.load(session)))
    return transitions.load(session)


def _run_question(page: views.Page, live: DeltaGenerator) -> None:
    """Send the pending question and draw each step when its line arrives (BR-U4-81). The
    turn is stored from the final line; a failure ends it with a fixed message and the
    steps that arrived (BR-U4-96)."""
    session = st.session_state
    state = transitions.begin_stream(transitions.load(session))
    question = state.in_flight or ""
    sent_id = state.conversation_id
    transitions.save(session, state)
    steps: list[StepSchema] = []
    with live:
        with st.chat_message("user"):
            views.text(question, "rt-text rt-question")
        with st.chat_message("assistant"):
            st.button(texts.STOP, key="stop", help=texts.STOP_HELP)
            status = st.status(texts.WORKING, expanded=True)
            try:
                final = None
                for event in page.client.ask(
                    question, state.selected_ticker or "", state.selected_years, sent_id
                ):
                    if isinstance(event, StepEventSchema):
                        steps.append(event.step)
                        with status:
                            views.step_line(event.step)
                    else:
                        final = event
            except BackendUnavailable as error:
                state = transitions.fail_turn(
                    state, question, tuple(steps), transitions.BACKEND_DOWN, error.message
                )
            except BackendError as error:
                state = transitions.fail_turn(
                    state, question, tuple(steps), error.code, error.message
                )
            else:
                if final is None:
                    state = transitions.fail_turn(
                        state,
                        question,
                        tuple(steps),
                        transitions.BAD_RESPONSE,
                        texts.STREAM_BROKEN,
                    )
                else:
                    state = transitions.finish_turn(state, question, final, sent_id)
    transitions.save(session, state)
    st.rerun()


def main() -> None:
    session = st.session_state
    state = transitions.load(session)
    st.set_page_config(
        page_title=texts.PAGE_TITLE,
        layout="wide",
        initial_sidebar_state="expanded" if state.library_open else "collapsed",
    )
    st.html(theme.STYLE)
    client = _client()
    if client is None:
        st.error(theme.label(texts.BAD_ADDRESS))
        return

    state = _housekeeping(client, state)
    health, reachable = _health(client)
    companies, companies_error = _companies(client, health)
    session["card_missing"] = False
    page = views.Page(
        client=client,
        state=state,
        health=health,
        reachable=reachable,
        companies=companies,
        companies_error=companies_error,
        viewer_mode=viewer_mode(),
    )

    views.render_top_bar(page)
    with st.sidebar:
        views.render_library(page)
    left, right = st.columns(WIDE_WIDTHS if state.view_wide else NORMAL_WIDTHS)
    with left:
        live = views.render_assistant(page)
    with right:
        views.render_viewer(page)

    session["page_state"] = transitions.page_state(
        reachable, health, state, card_missing=bool(session.get("card_missing"))
    )
    # A message of the last action is shown once.
    session["message"] = None
    if state.busy and state.pending_question is not None:
        _run_question(page, live)


if __name__ == "__main__":
    main()
