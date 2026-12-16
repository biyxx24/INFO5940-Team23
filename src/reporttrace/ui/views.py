"""The areas of the page: top bar, Report Library, assistant, and Document Viewer (DD-2).

The functions draw what the session state and the backend say. They decide nothing about
the content: every value is shown as the string that the backend sent, and nothing is
computed, rounded, or converted here (BR-U4-60). Text of the backend goes to the page
escaped, as text (BR-U4-80). An event of a control is handled by a pure transition of
``state.py`` in a callback, followed by a new run of the page.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from reporttrace.api.schemas import (
    SEARCH_MAX_LENGTH,
    SEARCH_MIN_LENGTH,
    ZOOM_LEVELS,
    AnswerSentenceSchema,
    AnswerSources,
    CalculationSource,
    CheckedAnswerSchema,
    CompanySchema,
    FigureResponse,
    FigureRowSchema,
    HealthResponse,
    ReportResponse,
    SourceItem,
    StepSchema,
    english_date,
    year_label,
)
from reporttrace.ui import state as transitions
from reporttrace.ui import texts, theme
from reporttrace.ui.client import (
    EVIDENCE_NOT_FOUND,
    FIGURE_NOT_FOUND,
    VIEWER_TEXT,
    BackendClient,
    BackendError,
    BackendUnavailable,
)
from reporttrace.ui.state import (
    CardRef,
    DocumentRef,
    Note,
    PageState,
    Turn,
    ViewerTarget,
)

CLIENT_KEY = "client"
TURNS_HEIGHT = 540
FRAME_HEIGHT = 560
HITS_HEIGHT = 220
SEC_PREFIX = "https://www.sec.gov/"

STEP_MARKERS = {
    "tool_error": (texts.STEP_TOOL_ERROR, "rt-small rt-step-error"),
    "second_attempt": (texts.STEP_SECOND_ATTEMPT, "rt-small rt-step-flag"),
    "limit_reached": (texts.STEP_LIMIT, "rt-small rt-step-flag"),
}
STATUS_WORDS = {
    "changed": texts.STATUS_CHANGED,
    "same": texts.STATUS_SAME,
    "only_some_years": texts.STATUS_SOME,
    "incomplete": texts.STATUS_INCOMPLETE,
}
SCOPE_LABELS = {
    transitions.SCOPE_OUTSIDE: texts.SCOPE_OUTSIDE,
    transitions.SCOPE_OTHER_COMPANY: texts.SCOPE_OTHER_COMPANY,
}


@dataclass
class Page:
    """What one run of the page draws from."""

    client: BackendClient
    state: PageState
    health: HealthResponse | None
    reachable: bool
    companies: list[CompanySchema]
    companies_error: str | None
    viewer_mode: str

    @property
    def locked(self) -> bool:
        """A question runs: every control is drawn disabled (BR-U4-85)."""
        return self.state.busy

    @property
    def library_locked(self) -> bool:
        """The reports cannot be ticked or opened: a question runs, or the backend cannot
        be reached and the list is the one of the last successful request (BR-U4-92)."""
        return self.state.busy or not self.reachable

    def company(self, ticker: str | None) -> CompanySchema | None:
        return next((item for item in self.companies if item.ticker == ticker), None)

    def year_text(self, ticker: str | None, fiscal_year: int | None) -> str:
        """The label that the company uses for a fiscal year; the general words when the
        library has no report of that year."""
        if fiscal_year is None:
            return ""
        company = self.company(ticker)
        labels = {year.fiscal_year: year.label for year in company.fiscal_years} if company else {}
        return short(labels[fiscal_year]) if fiscal_year in labels else str(fiscal_year)

    def describe(self, ticker: str, years: tuple[int, ...]) -> str:
        """The note of a changed selection, in the names of the library."""
        company = self.company(ticker)
        return texts.NOTE_SELECTION_CHANGED.format(
            company=company.name if company else ticker,
            ticker=ticker,
            years=texts.YEARS_JOIN.join(self.year_text(ticker, year) for year in years),
        )


# --- Small pieces ---------------------------------------------------------------------------


def short(label: str) -> str:
    """The label of a fiscal year without the date in brackets that may follow it."""
    return label.split(" (")[0]


def text(value: str, style: str = "rt-text") -> None:
    """Draw text of the backend or of the page as text."""
    st.html(theme.block(value, style))


def act(transition: Callable[..., PageState], *args: Any, **kwargs: Any) -> None:
    """Apply a pure transition to the state of the session."""
    transitions.save(
        st.session_state, transition(transitions.load(st.session_state), *args, **kwargs)
    )


def filing_link(url: str, key: str) -> None:
    """The stored filing URL as a link, and only when it is an address of sec.gov; any
    other value is shown as text (BR-U4-41)."""
    if url.startswith(SEC_PREFIX):
        st.link_button(texts.OPEN_SEC, url, key=key)
    else:
        text(texts.FILING_ADDRESS.format(url=url), "rt-small")


def request_failed(message: str) -> None:
    st.error(theme.label(texts.REQUEST_FAILED.format(message=message)))


# --- Top bar --------------------------------------------------------------------------------


def render_top_bar(page: Page) -> None:
    """The product, the control of the library, what is selected, and the status."""
    state = page.state
    with st.container(key=theme.KEY_TOP_BAR):
        brand, toggle, scope, status = st.columns([2.2, 1.7, 7, 2.4], vertical_alignment="center")
        with brand:
            st.html(theme.brand(texts.APP_NAME))
        with toggle:
            st.button(
                texts.LIBRARY_TOGGLE,
                key="library-toggle",
                help=texts.LIBRARY_TOGGLE_HELP,
                on_click=act,
                args=(transitions.toggle_library,),
                disabled=page.locked,
            )
        with scope:
            company = page.company(state.selected_ticker)
            st.html(
                theme.scope(
                    company.name if company else state.selected_ticker,
                    state.selected_ticker,
                    [page.year_text(state.selected_ticker, year) for year in state.selected_years],
                    transitions.mode_text(state.selected_years),
                )
            )
        with status:
            _status(page)
    _banner(page)


def _status_word(page: Page) -> tuple[str, str]:
    if not page.reachable or page.health is None:
        return texts.STATUS_DOWN, "down"
    if page.health.problems:
        return texts.STATUS_PROBLEM, "problem"
    return texts.STATUS_READY, "ready"


def _status(page: Page) -> None:
    word, level = _status_word(page)
    with st.popover(word, key="status"):
        st.html(theme.status(word, level))
        health = page.health
        if not page.reachable or health is None:
            text(texts.BACKEND_DOWN, "rt-small")
            return
        text(
            texts.STATUS_FACTS.format(
                companies=health.companies,
                reports=health.reports,
                built=health.library_built_at or texts.STATUS_BUILT_UNKNOWN,
            ),
            "rt-small",
        )
        for problem in health.problems:
            text(texts.STATUS_PROBLEM_LINE.format(message=problem.message), "rt-small")
            text(texts.STATUS_RECOVERY_LINE.format(recovery=problem.recovery), "rt-small")


def _banner(page: Page) -> None:
    """States 9 and 10: the reason and the way to recover, in the open, with Retry."""
    health = page.health
    if not page.reachable or health is None:
        st.error(theme.label(texts.BACKEND_DOWN))
        st.button(texts.RETRY, key="retry", disabled=page.locked)
        return
    if not health.problems:
        return
    lines = [texts.LIBRARY_PROBLEM]
    for problem in health.problems:
        lines.append(problem.message)
        lines.append(problem.recovery)
    lines.append(texts.STATUS_QUESTIONS_OFF)
    st.warning(theme.label(" ".join(lines)))
    st.button(texts.RETRY, key="retry", disabled=page.locked)


# --- Report Library -------------------------------------------------------------------------


def _on_tick(ticker: str, fiscal_year: int, key: str, describe: Callable[..., str]) -> None:
    act(transitions.toggle_year, ticker, fiscal_year, bool(st.session_state[key]), describe)


def _on_search() -> None:
    session = st.session_state
    session["library_query"] = str(session.get("library-search", ""))


def render_library(page: Page) -> None:
    """Every company of the library with its reports: a tick lets the AI search a report,
    a click on its name opens it in the viewer (BR-U4-61, BR-U4-64, BR-U4-68)."""
    state = page.state
    st.html(theme.brand(texts.APP_NAME))
    text(texts.TAGLINE, "rt-small")
    st.html(theme.block(texts.LIBRARY_TITLE, "rt-title"))
    if state.message == texts.MAX_YEARS:
        st.warning(theme.label(state.message))
    st.text_input(
        texts.LIBRARY_SEARCH,
        key="library-search",
        on_change=_on_search,
        disabled=page.locked,
    )
    if page.companies_error is not None:
        request_failed(page.companies_error)
    query = state.library_query.strip().casefold()
    shown = [
        company
        for company in page.companies
        if query in company.name.casefold() or query in company.ticker.casefold()
    ]
    if not page.reachable and not page.companies:
        # No list was ever loaded: the library says why, not that it is empty (BR-U4-92).
        text(texts.BACKEND_DOWN, "rt-small")
    elif not page.companies and page.companies_error is None:
        text(texts.LIBRARY_EMPTY, "rt-small")
    elif not shown:
        text(texts.LIBRARY_NO_MATCH, "rt-small")
    for company in shown:
        _company_group(page, company, opened=bool(query) or len(shown) == 1)
    st.divider()
    _selection_footer(page)


def _company_group(page: Page, company: CompanySchema, *, opened: bool) -> None:
    state = page.state
    document = state.active_document
    reading_here = document is not None and document.ticker == company.ticker
    heading = texts.COMPANY_HEADING.format(name=company.name, ticker=company.ticker)
    expanded = opened or company.ticker == state.selected_ticker or reading_here
    # The group keeps the state the reader gave it: the page opens a group that becomes
    # relevant and never closes one, so an untick does not fold the group under the mouse.
    group_key = f"group-{company.ticker}"
    if expanded or group_key not in st.session_state:
        st.session_state[group_key] = expanded
    with st.expander(theme.label(heading), key=group_key, on_change="rerun"):
        for year in company.fiscal_years:
            ticked = company.ticker == state.selected_ticker and (
                year.fiscal_year in state.selected_years
            )
            reading = document == DocumentRef(company.ticker, year.fiscal_year)
            tick_key = f"tick-{company.ticker}-{year.fiscal_year}"
            st.session_state[tick_key] = ticked
            tick, name = st.columns([1, 6], vertical_alignment="top")
            with tick:
                st.checkbox(
                    texts.REPORT_TICK_HELP,
                    key=tick_key,
                    help=texts.REPORT_TICK_HELP,
                    label_visibility="collapsed",
                    on_change=_on_tick,
                    args=(company.ticker, year.fiscal_year, tick_key, page.describe),
                    disabled=page.library_locked,
                )
            with name:
                st.button(
                    theme.label(short(year.label)),
                    key=f"open-{company.ticker}-{year.fiscal_year}",
                    help=texts.REPORT_OPEN_HELP,
                    type="tertiary",
                    on_click=act,
                    args=(transitions.open_report, company.ticker, year.fiscal_year),
                    disabled=page.library_locked,
                )
                text(texts.REPORT_ENDED.format(date=english_date(year.period_end)), "rt-small")
                if reading:
                    st.html(theme.block(texts.REPORT_READING, "rt-reading"))


def _selection_footer(page: Page) -> None:
    state = page.state
    text(texts.MAY_SEARCH, "rt-small rt-strong")
    if state.selected_years and state.selected_ticker:
        years = texts.YEARS_JOIN.join(
            page.year_text(state.selected_ticker, year) for year in state.selected_years
        )
        text(f"{state.selected_ticker} {years}", "rt-text")
    else:
        text(texts.MAY_SEARCH_NOTHING, "rt-small")
    text(texts.TICKED_COUNT.format(count=len(state.selected_years)), "rt-small")
    text(texts.LEGEND, "rt-small")


# --- Assistant ------------------------------------------------------------------------------


def using_line(page: Page) -> str:
    state = page.state
    if not state.selected_years or state.selected_ticker is None:
        return texts.USING_NONE
    company = page.company(state.selected_ticker)
    return texts.USING.format(
        company=company.name if company else state.selected_ticker,
        ticker=state.selected_ticker,
        years=texts.YEARS_JOIN.join(
            page.year_text(state.selected_ticker, year) for year in state.selected_years
        ),
        mode=transitions.mode_text(state.selected_years),
    )


def render_assistant(page: Page) -> DeltaGenerator:
    """The chat: the turns in a box that scrolls, and the input under it. Returns the place
    where a running question is drawn."""
    state = page.state
    with st.container(key=theme.KEY_ASSISTANT):
        head, clear = st.columns([4, 1.7], vertical_alignment="center")
        with head:
            st.html(theme.block(texts.ASSISTANT_TITLE, "rt-title"))
            text(using_line(page), "rt-small")
        with clear:
            st.button(
                texts.CLEAR,
                key="clear",
                on_click=act,
                args=(transitions.clear_conversation,),
                disabled=page.locked or not state.turns,
            )
        with st.container(height=TURNS_HEIGHT, key=theme.KEY_TURNS, border=False):
            if not state.turns and not page.locked:
                text(texts.WELCOME_CHAT, "rt-small")
            for index, item in enumerate(state.turns):
                if isinstance(item, Note):
                    text(item.text, "rt-note")
                else:
                    _turn(page, index, item)
            live = st.container()
        reason = transitions.input_lock(page.reachable, page.health, state)
        question = st.chat_input(
            reason or texts.INPUT_PLACEHOLDER, key="question", disabled=reason is not None
        )
        if state.message is not None and state.message != texts.MAX_YEARS:
            st.warning(theme.label(state.message))
        if reason is not None and not page.locked:
            text(reason, "rt-small")
    if question is not None:
        act(transitions.start_question, question)
        st.rerun()
    return live


def step_line(step: StepSchema) -> None:
    """One step with the description that U3 wrote, and a marker for the three kinds that
    have one; a kind the page does not know is a normal step (BR-U4-84)."""
    line = texts.STEP_LINE.format(index=step.index, description=step.description)
    marker = STEP_MARKERS.get(step.kind)
    if marker is None:
        text(line, "rt-small")
    else:
        text(f"{line} [{marker[0]}]", marker[1])


def _steps(steps: Sequence[StepSchema]) -> None:
    with st.expander(texts.STEPS_TITLE.format(count=len(steps)), expanded=False):
        for step in steps:
            step_line(step)


def _turn(page: Page, index: int, turn: Turn) -> None:
    with st.chat_message("user"):
        text(turn.question, "rt-text rt-question")
    with st.chat_message("assistant"):
        if turn.stopped:
            st.warning(theme.label(texts.STOPPED))
            return
        if turn.error is not None or turn.answer is None:
            # A turn that failed: the message and the steps so far, and no part of an
            # answer (BR-U4-95).
            message = turn.error.message if turn.error is not None else texts.BAD_RESPONSE
            st.error(theme.label(f"{texts.ERROR_TITLE} {message}"))
            if turn.steps:
                text(texts.ERROR_STEPS, "rt-small rt-strong")
                for step in turn.steps:
                    step_line(step)
            return
        _answer(page, index, turn, turn.answer)


def _based_on(page: Page, turn: Turn) -> str | None:
    selection = turn.selection
    if selection is None:
        return None
    company = page.company(selection.ticker)
    return texts.BASED_ON.format(
        company=company.name if company else selection.ticker,
        ticker=selection.ticker,
        years=texts.YEARS_JOIN.join(
            page.year_text(selection.ticker, year) for year in selection.fiscal_years
        ),
    )


def _answer(page: Page, index: int, turn: Turn, answer: CheckedAnswerSchema) -> None:
    """The four parts in the order of FR-3.7, each drawn also when it is empty (BR-U4-73)."""
    based_on = _based_on(page, turn)
    if based_on is not None:
        text(based_on, "rt-small")
    _steps(turn.steps)
    scope_label = SCOPE_LABELS.get(answer.scope)
    if scope_label is not None:
        st.html(theme.block(scope_label, "rt-label"))
    for note in answer.notes:
        text(note, "rt-note")
    if turn.sources is not None and not turn.sources.complete:
        text(texts.SOURCES_INCOMPLETE, "rt-small")
    cite = _Citations(page, index, turn, answer)

    text(texts.PART_ANSWER, "rt-eyebrow")
    if not answer.sentences:
        text(texts.EMPTY_ANSWER, "rt-small")
    for position, sentence in enumerate(answer.sentences):
        text(sentence.text)
        cite.buttons(sentence.citations, f"s{position}")

    text(texts.PART_FIGURES, "rt-eyebrow")
    if not answer.figures:
        text(texts.EMPTY_FIGURES, "rt-small")
    elif cite.comparison:
        _figures_by_year(page, turn, answer, cite)
    else:
        _figures(page, turn, answer, cite)

    if answer.comparison:
        text(texts.COMPARISON_TITLE, "rt-eyebrow")
        _comparison(page, turn, answer, cite)

    text(texts.PART_QUOTES, "rt-eyebrow")
    if not answer.quotes:
        text(texts.EMPTY_QUOTES, "rt-small")
    for position, quote in enumerate(answer.quotes):
        if cite.comparison:
            year = page.year_text(cite.ticker, quote.fiscal_year)
            text(texts.QUOTE_WITH_YEAR.format(year=year, text=quote.text))
        else:
            text(texts.QUOTE.format(text=quote.text))
        cite.buttons([quote.evidence_id], f"q{position}", quote=position)

    text(texts.PART_GAPS, "rt-eyebrow")
    if not answer.gaps:
        text(texts.EMPTY_GAPS, "rt-small")
    for gap in answer.gaps:
        text(gap.text)

    if answer.suggestions:
        text(texts.SUGGESTIONS, "rt-small rt-strong")
        for position, suggestion in enumerate(answer.suggestions):
            st.button(
                theme.label(suggestion),
                key=f"suggest-{index}-{position}",
                on_click=act,
                args=(transitions.start_question, suggestion),
                disabled=transitions.input_lock(page.reachable, page.health, page.state)
                is not None,
            )


class _Citations:
    """The citation controls of one turn: one small button for each citation, numbered by
    first appearance in the turn (BR-U4-75)."""

    def __init__(self, page: Page, index: int, turn: Turn, answer: CheckedAnswerSchema) -> None:
        self.page, self.index, self.turn = page, index, turn
        self.numbers = transitions.citation_numbers(answer)
        selection = turn.selection
        self.ticker = selection.ticker if selection is not None else None
        self.years = tuple(selection.fiscal_years) if selection is not None else ()
        self.comparison = len(self.years) > 1

    def item(self, source_id: str) -> SourceItem | None:
        sources = self.turn.sources
        return sources.items.get(source_id) if sources is not None else None

    def buttons(
        self,
        source_ids: Sequence[str],
        slot: str,
        *,
        quote: int | None = None,
        figure_row: int | None = None,
    ) -> None:
        if not source_ids:
            return
        with st.container(horizontal=True, gap="small"):
            for position, source_id in enumerate(source_ids):
                item = self.item(source_id)
                st.button(
                    self.label(source_id, item),
                    key=f"cite-{self.index}-{slot}-{position}",
                    help=theme.label(self.help(item, figure_row)),
                    on_click=on_cite,
                    args=(self.index, source_id, quote, figure_row),
                    disabled=self.page.locked or item is None,
                )

    def label(self, source_id: str, item: SourceItem | None) -> str:
        number = self.numbers.get(source_id, "")
        year = item.fiscal_year if item is not None else None
        if self.comparison and item is not None and year is not None:
            return texts.CITE_WITH_YEAR.format(
                number=number, year=theme.label(self.page.year_text(item.ticker, year))
            )
        return texts.CITE.format(number=number)

    def help(self, item: SourceItem | None, figure_row: int | None) -> str:
        """The kind of the source, its fiscal year, and its section or label. The kind is
        the one that ``sources`` names; it is never guessed (BR-U4-57)."""
        if item is None:
            return texts.CITE_UNKNOWN
        kind = kind_text(item.kind, quoted=figure_row is not None)
        where = item.section or item.label or item.id
        if item.fiscal_year is None:
            return texts.CITE_HELP_SHORT.format(kind=kind, where=where)
        year = self.page.year_text(item.ticker, item.fiscal_year)
        return texts.CITE_HELP.format(kind=kind, year=year, where=where)


def kind_text(kind: str, *, quoted: bool = False) -> str:
    if kind == "figure":
        return texts.KIND_FIGURE
    if kind == "calculation":
        return texts.KIND_CALCULATION
    return texts.KIND_QUOTED_FIGURE if quoted else texts.KIND_PASSAGE


def figure_notes(page: Page, ticker: str | None, row: FigureRowSchema) -> list[str]:
    """What the note of a figure row says (BR-U4-74)."""
    notes: list[str] = []
    if row.quoted:
        notes.append(texts.NOTE_QUOTED)
    if row.based_on_quoted:
        notes.append(texts.NOTE_BASED_ON_QUOTED)
    if row.formula:
        notes.append(row.formula)
    if row.source_report is not None and row.source_report != row.fiscal_year:
        label = page.year_text(ticker, row.source_report)
        notes.append(texts.NOTE_FROM_REPORT.format(label=label))
    return notes


def _header(widths: Sequence[float], names: Sequence[str]) -> None:
    for column, name in zip(st.columns(list(widths)), names, strict=True):
        with column:
            text(name, "rt-head")


def _figures(page: Page, turn: Turn, answer: CheckedAnswerSchema, cite: _Citations) -> None:
    """One row for each figure row. The value is the string of the answer."""
    widths = [3, 2.2, 2.4, 1.2, 1.3, 3]
    _header(
        widths,
        [
            texts.COL_FIGURE,
            texts.COL_YEAR,
            texts.COL_VALUE,
            texts.COL_UNIT,
            texts.COL_SOURCE,
            texts.COL_NOTE,
        ],
    )
    for position, row in enumerate(answer.figures):
        name, year, value, unit, source, note = st.columns(widths)
        with name:
            text(row.label)
        with year:
            text(page.year_text(cite.ticker, row.fiscal_year))
        with value:
            text(row.display_value, "rt-number")
        with unit:
            text(row.unit)
        with source:
            cite.buttons([row.source_id], f"f{position}", figure_row=position)
        with note:
            for line in figure_notes(page, cite.ticker, row):
                text(line, "rt-small")


def _figures_by_year(page: Page, turn: Turn, answer: CheckedAnswerSchema, cite: _Citations) -> None:
    """Comparison mode: rows with the same label and unit share one row with a column for
    each year. Nothing is computed between the columns (BR-U4-88)."""
    years = sorted({*cite.years, *(row.fiscal_year for row in answer.figures)})
    groups: dict[tuple[str, str], list[tuple[int, FigureRowSchema]]] = {}
    for position, row in enumerate(answer.figures):
        groups.setdefault((row.label, row.unit), []).append((position, row))
    widths = [3.0, *[2.6 for _ in years], 1.2]
    _header(
        widths,
        [texts.COL_FIGURE, *[page.year_text(cite.ticker, y) for y in years], texts.COL_UNIT],
    )
    for (label, unit), rows in groups.items():
        first, *between, last = st.columns(widths)
        with first:
            text(label)
        for column, year in zip(between, years, strict=False):
            with column:
                cells = [(position, row) for position, row in rows if row.fiscal_year == year]
                if not cells:
                    text(texts.CELL_NOT_IN_ANSWER, "rt-small")
                for position, row in cells:
                    text(row.display_value, "rt-number")
                    cite.buttons([row.source_id], f"f{position}", figure_row=position)
                    for line in figure_notes(page, cite.ticker, row):
                        text(line, "rt-small")
        with last:
            text(unit)


def _comparison(page: Page, turn: Turn, answer: CheckedAnswerSchema, cite: _Citations) -> None:
    """One row for each aspect, one column for each ticked year, the status in words
    (BR-U4-86). Every citation shows the fiscal year of its source (BR-U4-87)."""
    years = sorted({*cite.years, *(year for row in answer.comparison for year in row.cells)})
    widths = [2.4, *[3.0 for _ in years], 1.6]
    _header(
        widths,
        [texts.COL_ASPECT, *[page.year_text(cite.ticker, y) for y in years], texts.COL_STATUS],
    )
    for position, row in enumerate(answer.comparison):
        first, *between, last = st.columns(widths)
        with first:
            text(row.aspect, "rt-text rt-strong")
        for column, year in zip(between, years, strict=False):
            with column:
                sentences: list[AnswerSentenceSchema] = row.cells.get(year, [])
                if not sentences:
                    text(texts.CELL_NOTHING, "rt-small")
                for place, sentence in enumerate(sentences):
                    text(sentence.text)
                    cite.buttons(sentence.citations, f"c{position}-{year}-{place}")
        with last:
            text(STATUS_WORDS.get(row.status, row.status), "rt-small rt-strong")


# --- Citations ------------------------------------------------------------------------------


def _figure_place(source_id: str) -> tuple[DocumentRef | None, ViewerTarget | None]:
    """The row of the source report that matches a filed figure in every check of the
    backend, or nothing (priority 2, BR-U4-49). The page itself locates nothing."""
    client = st.session_state.get(CLIENT_KEY)
    if not isinstance(client, BackendClient):
        return None, None
    try:
        place = client.figure_location(source_id)
    except (BackendError, BackendUnavailable):
        return None, None
    if not place.located or place.ticker is None or place.fiscal_year is None:
        return None, None
    if place.evidence_id is None or place.row is None:
        return None, None
    target = ViewerTarget(evidence_id=place.evidence_id, row=place.row, cell=place.cell)
    return DocumentRef(place.ticker, place.fiscal_year), target


def open_source(
    turn: Turn,
    turn_index: int,
    source_id: str,
    quote: int | None = None,
    figure_row: int | None = None,
) -> None:
    """One click on a citation: the card, and for a source with a place also the document
    (BR-U4-76). The kind comes from ``sources`` (BR-U4-57)."""
    sources = turn.sources
    item = sources.items.get(source_id) if sources is not None else None
    if sources is None or item is None:
        return
    card = CardRef(item.kind, source_id, turn_index, quote, figure_row)
    document: DocumentRef | None = None
    target: ViewerTarget | None = None
    if item.kind == "passage":
        target = transitions.citation_target(item, sources, quote, figure_row)
        if target is not None and item.ticker is not None and item.report_year is not None:
            document = DocumentRef(item.ticker, item.report_year)
    elif item.kind == "figure":
        document, target = _figure_place(source_id)
    act(transitions.follow_citation, card, turn, document, target)


def on_cite(turn_index: int, source_id: str, quote: int | None, figure_row: int | None) -> None:
    turns = transitions.load(st.session_state).turns
    if turn_index < len(turns):
        turn = turns[turn_index]
        if isinstance(turn, Turn):
            open_source(turn, turn_index, source_id, quote, figure_row)


def on_operand(source_id: str) -> None:
    """An operand of the open calculation card opens its own card."""
    state = transitions.load(st.session_state)
    if state.card is not None and state.card_turn is not None:
        open_source(state.card_turn, state.card.turn, source_id)


# --- Document Viewer ------------------------------------------------------------------------


def render_viewer(page: Page) -> None:
    """The open report: its name, the fiscal years, the sections, the Evidence Card, and
    the document."""
    state = page.state
    document = state.active_document
    with st.container(key=theme.KEY_VIEWER):
        st.html(theme.block(texts.VIEWER_TITLE, "rt-title"))
        report: ReportResponse | None = None
        if document is not None:
            try:
                report = page.client.report(document.ticker, document.fiscal_year)
            except BackendError as error:
                request_failed(error.message)
            except BackendUnavailable as error:
                request_failed(error.message)
        if report is not None:
            _toolbar(page, report)
        render_card(page)
        if document is None:
            st.session_state["viewer_url"] = None
            _placeholder(page)
        elif report is not None:
            _document(page, report)


def _placeholder(page: Page) -> None:
    state = page.state
    if not state.selected_years and not state.turns:
        text(texts.WELCOME_TITLE, "rt-text rt-strong")
        for line in (texts.WELCOME_1, texts.WELCOME_2, texts.WELCOME_3):
            text(line)
    else:
        text(texts.NO_DOCUMENT, "rt-small")


def _on_year(ticker: str) -> None:
    act(transitions.open_report, ticker, st.session_state["viewer-year"])


def _on_section() -> None:
    act(transitions.set_section, st.session_state["viewer-section"])


def current_section(state: PageState, report: ReportResponse) -> int | None:
    """The section that the toolbar names: the one that was chosen, or the one of the
    target passage, or the first."""
    if not report.sections:
        return None
    indexes = [section.index for section in report.sections]
    target = state.viewer_target
    if target is not None and target.section_index in indexes:
        return target.section_index
    firsts = {section.index: section.first_evidence_id for section in report.sections}
    found = transitions.section_of(target.evidence_id if target else None, firsts)
    return found if found is not None else indexes[0]


def _toolbar(page: Page, report: ReportResponse) -> None:
    state = page.state
    label = year_label(report.fiscal_year_label, report.period_end)
    text(
        texts.DOCUMENT_TITLE.format(company=report.company_name, form=texts.FORM_NAME, label=label),
        "rt-text rt-strong",
    )
    note, link = st.columns([3, 2], vertical_alignment="center")
    with note:
        text(texts.VIEWER_STORED, "rt-small")
    with link:
        filing_link(report.filing_url, "viewer-filing")

    company = page.company(report.ticker)
    years = [year.fiscal_year for year in company.fiscal_years] if company else []
    if report.fiscal_year not in years:
        years = [report.fiscal_year, *years]
    year_area, section_area = st.columns([2, 3], vertical_alignment="center")
    st.session_state["viewer-year"] = report.fiscal_year
    year_area.radio(
        texts.VIEWER_YEARS,
        years,
        format_func=lambda year: theme.label(page.year_text(report.ticker, year)),
        horizontal=True,
        key="viewer-year",
        on_change=_on_year,
        args=(report.ticker,),
        disabled=page.locked,
        label_visibility="collapsed",
    )

    indexes = [section.index for section in report.sections]
    names = {
        section.index: texts.SECTION_OPTION.format(label=section.section, title=section.title)
        for section in report.sections
    }
    current = current_section(state, report)
    before: dict[int | None, int] = dict(zip(indexes[1:], indexes, strict=False))
    after: dict[int | None, int] = dict(zip(indexes, indexes[1:], strict=False))
    if indexes:
        st.session_state["viewer-section"] = current
        section_area.selectbox(
            texts.SECTION,
            indexes,
            format_func=lambda index: names.get(index, ""),
            key="viewer-section",
            on_change=_on_section,
            disabled=page.locked,
            label_visibility="collapsed",
        )
    previous, following, back = st.columns([1, 1, 1])
    with previous:
        st.button(
            texts.PREVIOUS,
            key="viewer-previous",
            on_click=act,
            args=(transitions.set_section, before.get(current)),
            disabled=page.locked or current not in before,
        )
    with following:
        st.button(
            texts.NEXT,
            key="viewer-next",
            on_click=act,
            args=(transitions.set_section, after.get(current)),
            disabled=page.locked or current not in after,
        )
    with back:
        st.button(
            texts.BACK,
            key="viewer-back",
            help=texts.BACK_HELP,
            on_click=act,
            args=(transitions.go_back,),
            disabled=page.locked or not state.viewer_history,
        )
    _view_options(page, report)


def _on_zoom() -> None:
    act(transitions.set_view, zoom=st.session_state["viewer-zoom"])


def _on_fit() -> None:
    act(transitions.set_view, fit=bool(st.session_state["viewer-fit"]))


def _view_options(page: Page, report: ReportResponse) -> None:
    """Priority 2: find in the open report, the size of the text, the fit, and the
    proportion of the two areas. They change the address of the frame or the layout and
    never the text (BR-U4-120 to BR-U4-122)."""
    state = page.state
    with st.expander(texts.VIEW_OPTIONS, expanded=False):
        words = st.text_input(
            texts.FIND, key="viewer-find-text", help=texts.FIND_HELP, disabled=page.locked
        ).strip()
        if words:
            _hits(page, report, words)
        st.session_state["viewer-zoom"] = state.viewer_zoom
        st.selectbox(
            texts.ZOOM,
            list(ZOOM_LEVELS),
            format_func=lambda percent: texts.ZOOM_OPTION.format(percent=percent),
            key="viewer-zoom",
            on_change=_on_zoom,
            disabled=page.locked,
        )
        st.session_state["viewer-fit"] = state.viewer_fit
        st.toggle(texts.FIT, key="viewer-fit", on_change=_on_fit, disabled=page.locked)
        st.button(
            texts.RESTORE if state.view_wide else texts.ENLARGE,
            key="viewer-enlarge",
            on_click=act,
            args=(transitions.set_view,),
            kwargs={"wide": not state.view_wide},
            disabled=page.locked,
        )


def _hits(page: Page, report: ReportResponse, words: str) -> None:
    if not SEARCH_MIN_LENGTH <= len(words) <= SEARCH_MAX_LENGTH:
        text(texts.FIND_LENGTH, "rt-small")
        return
    try:
        found = page.client.search(report.ticker, report.fiscal_year, words)
    except (BackendError, BackendUnavailable) as error:
        request_failed(error.message)
        return
    if not found.hits:
        text(texts.FIND_NONE, "rt-small")
        return
    text(texts.FIND_COUNT.format(count=len(found.hits)), "rt-small")
    if found.truncated:
        text(texts.FIND_TRUNCATED.format(count=len(found.hits)), "rt-small")
    with st.container(height=HITS_HEIGHT):
        for position, hit in enumerate(found.hits):
            st.button(
                theme.label(texts.FIND_HIT.format(section=hit.section, snippet=hit.snippet)),
                key=f"hit-{position}",
                type="tertiary",
                on_click=act,
                args=(transitions.open_hit, hit.evidence_id, hit.span, words),
                disabled=page.locked,
            )


def _document(page: Page, report: ReportResponse) -> None:
    state = page.state
    target = state.viewer_target or ViewerTarget()
    if page.viewer_mode == VIEWER_TEXT:
        st.session_state["viewer_url"] = None
        _text_viewer(page, report, target)
        return
    url = page.client.document_url(
        report.ticker,
        report.fiscal_year,
        evidence_id=target.evidence_id,
        section_index=target.section_index,
        mark=target.mark,
        row=target.row,
        cell=target.cell,
        counter=state.viewer_counter,
        find=state.viewer_find,
        zoom=state.viewer_zoom,
        fit=state.viewer_fit,
    )
    # Kept so that a test can read the address that the frame was given.
    st.session_state["viewer_url"] = url
    st.iframe(url, height=FRAME_HEIGHT)


def _text_viewer(page: Page, report: ReportResponse, target: ViewerTarget) -> None:
    """The fallback of the viewer: the cited passage and its neighbours as elements of
    Streamlit, and no frame (BR-U4-98)."""
    text(texts.TEXT_MODE, "rt-small")
    evidence_id = target.evidence_id
    if evidence_id is None:
        chosen = current_section(page.state, report)
        firsts = {section.index: section.first_evidence_id for section in report.sections}
        evidence_id = firsts.get(chosen) if chosen is not None else None
    if evidence_id is None:
        return
    try:
        evidence = page.client.evidence(evidence_id)
        context = page.client.context(evidence_id)
    except (BackendError, BackendUnavailable) as error:
        request_failed(error.message)
        return
    if context.before is not None:
        text(texts.CONTEXT_BEFORE, "rt-small rt-strong")
        st.html(theme.marked_passage(context.before.text, plain=True))
    if target.evidence_id is not None:
        text(texts.TEXT_MODE_TARGET, "rt-small rt-strong")
    st.html(theme.marked_passage(evidence.text, mark=target.mark, row=target.row, cell=target.cell))
    if context.after is not None:
        text(texts.CONTEXT_AFTER, "rt-small rt-strong")
        st.html(theme.marked_passage(context.after.text, plain=True))


# --- Evidence Card --------------------------------------------------------------------------


def render_card(page: Page) -> None:
    """One source at a time, in one open expander at the top of the viewer, built of
    elements of Streamlit only: it does not depend on the frame (BR-U4-52)."""
    state = page.state
    card = state.card
    if card is None:
        return
    turn = state.card_turn
    answer = turn.answer if turn is not None else None
    numbers = transitions.citation_numbers(answer) if answer is not None else {}
    kind = kind_text(card.kind, quoted=card.figure_row is not None)
    number = numbers.get(card.source_id)
    heading = (
        texts.CARD_HEADING_PLAIN.format(kind=kind)
        if number is None
        else texts.CARD_HEADING.format(number=number, kind=kind)
    )
    with st.expander(theme.label(heading), expanded=True, key="card"):
        if card.kind == "passage":
            _passage_card(page, card, turn)
        elif card.kind == "figure":
            _figure_card(page, card)
        else:
            _calculation_card(page, card, turn)
        st.button(
            texts.CLOSE_CARD,
            key="card-close",
            on_click=act,
            args=(transitions.close_card,),
            disabled=page.locked,
        )


def _missing_card(source_id: str) -> None:
    """The source is not in the library any more; the page goes on working (BR-U4-55)."""
    st.session_state["card_missing"] = True
    text(texts.EVIDENCE_NOT_FOUND, "rt-text rt-strong")
    text(source_id, "rt-small")
    text(texts.EVIDENCE_GONE, "rt-small")


def mark_sentence(card: CardRef, sources: AnswerSources | None) -> str:
    """What the card says about the mark, in words (business-rules.md Section 7.1)."""
    if card.quote is not None:
        marks = sources.quote_marks if sources is not None else []
        found = card.quote < len(marks) and marks[card.quote].found
        return texts.MARK_QUOTE if found else texts.MARK_QUOTE_MISSING
    if card.figure_row is not None:
        levels = sources.figure_marks if sources is not None else []
        level = levels[card.figure_row].level if card.figure_row < len(levels) else "passage"
        return {
            "cell": texts.MARK_CELL,
            "row": texts.MARK_ROW,
            "value": texts.MARK_VALUE,
        }.get(level, texts.MARK_VALUE_MISSING)
    return texts.MARK_WHOLE


def _on_context() -> None:
    act(transitions.set_card_context, bool(st.session_state["card-context"]))


def _passage_card(page: Page, card: CardRef, turn: Turn | None) -> None:
    try:
        evidence = page.client.evidence(card.source_id)
    except BackendError as error:
        if error.code == EVIDENCE_NOT_FOUND:
            _missing_card(card.source_id)
        else:
            request_failed(error.message)
        return
    except BackendUnavailable as error:
        request_failed(error.message)
        return
    year = _year_of(evidence.fiscal_year_label, evidence.period_end, evidence.fiscal_year)
    section = (
        texts.SECTION_OPTION.format(label=evidence.section, title=evidence.section_title)
        if evidence.section_title
        else evidence.section
    )
    st.html(
        theme.fields(
            [
                (texts.FIELD_COMPANY, evidence.company_name),
                (texts.FIELD_YEAR, year),
                (texts.FIELD_SECTION, section),
                (texts.FIELD_ID, evidence.evidence_id),
            ]
        )
    )
    sources = turn.sources if turn is not None else None
    item = sources.items.get(card.source_id) if sources is not None else None
    target = (
        transitions.citation_target(item, sources, card.quote, card.figure_row)
        if item is not None and sources is not None
        else None
    )
    st.html(
        theme.marked_passage(
            evidence.text,
            mark=target.mark if target else None,
            row=target.row if target else None,
            cell=target.cell if target else None,
        )
    )
    text(mark_sentence(card, sources), "rt-small")
    _context(page, card.source_id)
    _source_line(
        texts.SOURCE_LINE_PASSAGE.format(
            company=evidence.company_name,
            form=texts.FORM_NAME,
            year=year,
            section=section,
            id=evidence.evidence_id,
            url=evidence.filing_url,
        )
    )
    filing_link(evidence.filing_url, "card-filing")


def _year_of(label: str | None, period_end: Any, fiscal_year: int) -> str:
    if label is None or period_end is None:
        return texts.FISCAL_YEAR_GENERAL.format(year=fiscal_year)
    return year_label(label, period_end)


def _context(page: Page, evidence_id: str) -> None:
    """On request, the passage before and the passage after in the same section
    (BR-U4-54)."""
    st.session_state["card-context"] = page.state.card_context
    st.toggle(texts.SHOW_CONTEXT, key="card-context", on_change=_on_context, disabled=page.locked)
    if not page.state.card_context:
        return
    try:
        context = page.client.context(evidence_id)
    except (BackendError, BackendUnavailable) as error:
        request_failed(error.message)
        return
    if context.before is None:
        text(texts.CONTEXT_FIRST, "rt-small")
    else:
        text(texts.CONTEXT_BEFORE, "rt-small rt-strong")
        st.html(theme.marked_passage(context.before.text, plain=True))
    if context.after is None:
        text(texts.CONTEXT_LAST, "rt-small")
    else:
        text(texts.CONTEXT_AFTER, "rt-small rt-strong")
        st.html(theme.marked_passage(context.after.text, plain=True))


def _source_line(line: str) -> None:
    """One plain line with the source details, in a block that can be copied (BR-U4-59)."""
    text(texts.SOURCE_LINE, "rt-small rt-strong")
    st.code(line, language=None, wrap_lines=True)


def _figure_card(page: Page, card: CardRef) -> None:
    try:
        figure = page.client.figure(card.source_id)
    except BackendError as error:
        if error.code == FIGURE_NOT_FOUND:
            _missing_card(card.source_id)
        else:
            request_failed(error.message)
        return
    except BackendUnavailable as error:
        request_failed(error.message)
        return
    year = figure.fiscal_year_label or texts.FISCAL_YEAR_GENERAL.format(year=figure.fiscal_year)
    source = figure.source_report_label or texts.FISCAL_YEAR_GENERAL.format(
        year=figure.source_fiscal_year
    )
    st.html(
        theme.fields(
            [
                (texts.FIELD_COMPANY, figure.company_name),
                (texts.FIELD_LABEL, figure.filed_label),
                (texts.FIELD_LINE_ITEM, figure.line_item_label),
                (texts.FIELD_YEAR, year),
                (texts.FIELD_VALUE, f"{figure.value_text} {figure.unit}"),
                (texts.FIELD_PERIOD, _period(figure)),
                (texts.FIELD_SOURCE_REPORT, source),
                (texts.FIELD_ID, figure.figure_id),
            ]
        )
    )
    if figure.source_fiscal_year != figure.fiscal_year:
        text(texts.FIGURE_FILED_IN.format(label=source), "rt-small")
    for line in _figure_place_lines(page, figure):
        text(line, "rt-small")
    st.button(
        texts.OPEN_SOURCE_REPORT,
        key="card-source-report",
        on_click=act,
        args=(transitions.open_report, figure.ticker, figure.source_fiscal_year),
        disabled=page.locked,
    )
    _source_line(
        texts.SOURCE_LINE_FIGURE.format(
            company=figure.company_name,
            form=texts.FORM_NAME,
            year=year,
            label=figure.filed_label,
            id=figure.figure_id,
            url=figure.filing_url,
        )
    )
    filing_link(figure.filing_url, "card-filing")


def _period(figure: FigureResponse) -> str:
    end = english_date(figure.period_end)
    if figure.period_start is None:
        return texts.PERIOD_AT.format(end=end)
    return texts.PERIOD_RANGE.format(start=english_date(figure.period_start), end=end)


def _figure_place_lines(page: Page, figure: FigureResponse) -> list[str]:
    """What the card says about the place of a filed figure in the report text. A place is
    named only when the backend located it; in every other case the card says that it was
    not located (BR-U4-50)."""
    try:
        place = page.client.figure_location(figure.figure_id)
    except (BackendError, BackendUnavailable):
        return [texts.FIGURE_NOT_LOCATED]
    if not place.located:
        return [texts.FIGURE_NOT_LOCATED]
    lines = [texts.FIGURE_LOCATED]
    if place.places > 1:
        lines.append(texts.FIGURE_PLACES.format(count=place.places))
    return lines


def _calculation_card(page: Page, card: CardRef, turn: Turn | None) -> None:
    """The formula as U2 wrote it, the result as the answer shows it, and the inputs. The
    page computes and checks nothing (BR-U4-58)."""
    sources = turn.sources if turn is not None else None
    answer = turn.answer if turn is not None else None
    calculation: CalculationSource | None = (
        sources.calculations.get(card.source_id) if sources is not None else None
    )
    row: FigureRowSchema | None = None
    if answer is not None and card.figure_row is not None and card.figure_row < len(answer.figures):
        row = answer.figures[card.figure_row]
    elif answer is not None:
        # Opened from a sentence or as an operand: the figure row in which the answer
        # shows this calculation, so the result is the one that the answer shows.
        row = next((item for item in answer.figures if item.source_id == card.source_id), None)
    based_on_quoted = (calculation is not None and calculation.based_on_quoted) or (
        row is not None and row.based_on_quoted
    )
    if based_on_quoted:
        st.html(theme.block(texts.CALC_BASED_ON_QUOTED, "rt-label"))
    rows: list[tuple[str, str]] = [(texts.FIELD_ID, card.source_id)]
    formula = calculation.formula if calculation is not None else (row.formula if row else None)
    if formula:
        rows.append((texts.CALC_FORMULA, formula))
    # The result and its unit are two fields: a shown value may hold its unit already
    # ("24.4%"), and the two run together would read "24.4% %".
    if row is not None:
        rows.append((texts.CALC_RESULT, row.display_value))
        if row.unit:
            rows.append((texts.COL_UNIT, row.unit))
    elif calculation is not None:
        rows.append((texts.CALC_RESULT, calculation.result))
        if calculation.unit:
            rows.append((texts.COL_UNIT, calculation.unit))
    st.html(theme.fields(rows))
    if calculation is None or not calculation.operands or sources is None:
        text(texts.CALC_NO_INPUTS, "rt-small")
        return
    text(texts.CALC_SAYS, "rt-small")
    text(texts.CALC_INPUTS, "rt-eyebrow")
    numbers = transitions.citation_numbers(answer) if answer is not None else {}
    for position, operand in enumerate(calculation.operands):
        item = sources.items.get(operand.source_id)
        value, where, source = st.columns([2.4, 4, 2])
        with value:
            text(operand.value_text, "rt-number")
        with where:
            if item is not None:
                parts = [item.label or item.section or item.id]
                if item.fiscal_year is not None:
                    parts.append(page.year_text(item.ticker, item.fiscal_year))
                text(texts.YEARS_JOIN.join(parts), "rt-small")
            else:
                text(operand.source_id, "rt-small")
        with source:
            number = numbers.get(operand.source_id)
            st.button(
                texts.CALC_OPEN_INPUT if number is None else texts.CITE.format(number=number),
                key=f"operand-{position}",
                help=texts.CALC_OPEN_INPUT,
                on_click=on_operand,
                args=(operand.source_id,),
                disabled=page.locked or item is None,
            )
