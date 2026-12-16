"""The state of the page and its transitions (BR-U4-61 to BR-U4-70, BR-U4-91).

Everything here is pure: a transition takes the state and an event and returns the new
state. Nothing imports Streamlit, so the rules of the page are tested without a page. The
page keeps the fields of ``PageState`` in the session state under their own names.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, replace
from typing import Any, Literal, Protocol

from reporttrace.api.schemas import (
    QUESTION_MAX_LENGTH,
    AnswerEventSchema,
    AnswerSources,
    CheckedAnswerSchema,
    ErrorBody,
    ErrorEventSchema,
    HealthResponse,
    SelectionSchema,
    SourceItem,
    Span,
    StepSchema,
)
from reporttrace.ui import texts

MAX_YEARS = 3
HISTORY_LIMIT = 20
DEFAULT_ZOOM = 100

MODE_NONE = "none"
MODE_SINGLE = "single"
MODE_COMPARISON = "comparison"

SCOPE_OUTSIDE = "outside_reports"
SCOPE_OTHER_COMPANY = "other_company"

BACKEND_DOWN = "BACKEND_DOWN"
BAD_RESPONSE = "BAD_RESPONSE"

# The ten states of the page (frontend-components.md Section 9).
STATE_WELCOME = 1
STATE_NO_REPORT = 2
STATE_SINGLE_YEAR = 3
STATE_COMPARISON = 4
STATE_PROCESSING = 5
STATE_ANSWER = 6
STATE_EVIDENCE = 7
STATE_NO_EVIDENCE = 8
STATE_BACKEND_DOWN = 9
STATE_ERROR = 10


@dataclass(frozen=True)
class DocumentRef:
    """The report that the viewer shows."""

    ticker: str
    fiscal_year: int


@dataclass(frozen=True)
class ViewerTarget:
    """A place in the open document, with the marks that the backend validated."""

    evidence_id: str | None = None  # None: the top of the document or a section
    section_index: int | None = None
    mark: Span | None = None
    row: Span | None = None
    cell: Span | None = None


@dataclass(frozen=True)
class CardRef:
    """The open Evidence Card: which source, of which turn."""

    kind: Literal["passage", "figure", "calculation"]
    source_id: str
    turn: int
    quote: int | None = None
    figure_row: int | None = None


@dataclass(frozen=True)
class Turn:
    """One question with what came back for it."""

    question: str
    selection: SelectionSchema | None = None
    conversation_id: str | None = None
    steps: tuple[StepSchema, ...] = ()
    answer: CheckedAnswerSchema | None = None
    sources: AnswerSources | None = None
    limit_reached: bool = False
    error: ErrorBody | None = None
    stopped: bool = False


@dataclass(frozen=True)
class Note:
    """A line between two turns."""

    kind: Literal["selection_changed", "new_conversation"]
    text: str


@dataclass(frozen=True)
class ViewerPlace:
    """What the viewer showed before a citation moved it."""

    document: DocumentRef | None
    target: ViewerTarget | None
    card: CardRef | None
    card_turn: Turn | None = None


@dataclass(frozen=True)
class PageState:
    """The session state of the page (domain-entities.md Section 5).

    ``card_turn`` keeps the turn of the open card, so that the card can still be drawn after
    the chat was cleared. ``stale_conversation`` names a conversation that the backend may
    forget. ``in_flight`` is the question whose stream is being read.
    """

    selected_ticker: str | None = None
    selected_years: tuple[int, ...] = ()
    active_document: DocumentRef | None = None
    viewer_target: ViewerTarget | None = None
    viewer_history: tuple[ViewerPlace, ...] = ()
    viewer_counter: int = 0
    viewer_url: str | None = None
    card: CardRef | None = None
    card_turn: Turn | None = None
    card_context: bool = False
    conversation_id: str | None = None
    stale_conversation: str | None = None
    turns: tuple[Turn | Note, ...] = ()
    pending_question: str | None = None
    in_flight: str | None = None
    busy: bool = False
    library_query: str = ""
    library_open: bool = True
    view_wide: bool = False
    viewer_zoom: int = DEFAULT_ZOOM
    viewer_fit: bool = False
    viewer_find: str | None = None
    message: str | None = None


STATE_KEYS = tuple(field.name for field in fields(PageState))


class Session(Protocol):
    """What the page state needs of the session state of Streamlit; a ``dict`` has it too."""

    def __contains__(self, key: Any, /) -> bool: ...

    def __getitem__(self, key: Any, /) -> Any: ...

    def __setitem__(self, key: Any, value: Any, /) -> None: ...


def load(session: Session) -> PageState:
    """The state as the session holds it; a key that is not there has its start value."""
    start = PageState()
    return PageState(
        **{key: session[key] if key in session else getattr(start, key) for key in STATE_KEYS}
    )


def save(session: Session, state: PageState) -> None:
    for key in STATE_KEYS:
        session[key] = getattr(state, key)


# --- Selection ------------------------------------------------------------------------------

Describe = Callable[[str, tuple[int, ...]], str]


def describe_plainly(ticker: str, years: tuple[int, ...]) -> str:
    """The note of a changed selection when the names of the library are not at hand."""
    return texts.NOTE_SELECTION_CHANGED.format(
        company=ticker,
        ticker=ticker,
        years=texts.YEARS_JOIN.join(texts.FISCAL_YEAR_GENERAL.format(year=y) for y in years),
    )


def mode_of(years: tuple[int, ...]) -> str:
    """One year is Single-Year, two or three are Comparison (BR-U4-63)."""
    if not years:
        return MODE_NONE
    return MODE_SINGLE if len(years) == 1 else MODE_COMPARISON


def mode_text(years: tuple[int, ...]) -> str:
    return {
        MODE_NONE: texts.MODE_NONE,
        MODE_SINGLE: texts.MODE_SINGLE,
        MODE_COMPARISON: texts.MODE_COMPARISON,
    }[mode_of(years)]


def toggle_year(
    state: PageState,
    ticker: str,
    fiscal_year: int,
    ticked: bool,
    describe: Describe = describe_plainly,
) -> PageState:
    """Tick or untick one fiscal year of one company (BR-U4-61, BR-U4-62).

    A tick in another company makes that company the selection with that one year. A fourth
    tick is refused with a message. A change of the selection keeps the turns, adds a note,
    and forgets the conversation (BR-U4-29, BR-U4-67).
    """
    same_company = ticker == state.selected_ticker
    current = state.selected_years if same_company else ()
    if ticked:
        if fiscal_year in current:
            return state
        if len(current) >= MAX_YEARS:
            return replace(state, message=texts.MAX_YEARS)
        years = tuple(sorted((*current, fiscal_year)))
    else:
        if fiscal_year not in current:
            return state
        years = tuple(year for year in current if year != fiscal_year)

    new = replace(
        state,
        selected_ticker=ticker if years else None,
        selected_years=years,
        conversation_id=None,
        stale_conversation=state.conversation_id or state.stale_conversation,
        message=None,
    )
    if ticked and state.active_document is None:
        # The first tick opens that report, and never a later one (BR-U4-69).
        new = replace(new, active_document=DocumentRef(ticker, fiscal_year), viewer_target=None)
    text = describe(ticker, years) if years else texts.NOTE_SELECTION_EMPTY
    return _with_selection_note(new, text)


def _with_selection_note(state: PageState, text: str) -> PageState:
    """Mark the place of the change in the chat; several changes in a row leave one note."""
    if not any(isinstance(item, Turn) for item in state.turns):
        return state
    turns = state.turns
    last = turns[-1]
    if isinstance(last, Note) and last.kind == "selection_changed":
        turns = turns[:-1]
    return replace(state, turns=(*turns, Note("selection_changed", text)))


# --- Viewer ---------------------------------------------------------------------------------


def _place(state: PageState) -> ViewerPlace:
    return ViewerPlace(state.active_document, state.viewer_target, state.card, state.card_turn)


def _pushed(state: PageState) -> tuple[ViewerPlace, ...]:
    return (*state.viewer_history, _place(state))[-HISTORY_LIMIT:]


def open_report(state: PageState, ticker: str, fiscal_year: int) -> PageState:
    """Open a report in the viewer. Only the Active Document and its history change
    (BR-U4-68): the selection and the conversation stay as they are."""
    document = DocumentRef(ticker, fiscal_year)
    if document == state.active_document and state.viewer_target is None:
        return state
    history = _pushed(state) if state.active_document is not None else state.viewer_history
    return replace(
        state,
        active_document=document,
        viewer_target=None,
        viewer_history=history,
        viewer_find=None,
    )


def set_section(state: PageState, section_index: int) -> PageState:
    """Go to the first passage of a section of the open document."""
    if state.active_document is None:
        return state
    return replace(state, viewer_target=ViewerTarget(section_index=section_index))


def citation_target(
    source: SourceItem,
    sources: AnswerSources,
    quote: int | None = None,
    figure_row: int | None = None,
) -> ViewerTarget | None:
    """The place that a citation of a passage opens, with the marks that ``sources`` gives.

    The page invents no position: without a validated span the passage is the target as a
    whole (BR-U4-43, BR-U4-44). A filed figure and a calculation have no place here.
    """
    if source.kind != "passage" or not source.found:
        return None
    if quote is not None and 0 <= quote < len(sources.quote_marks):
        mark = sources.quote_marks[quote]
        return ViewerTarget(evidence_id=source.id, mark=mark.span if mark.found else None)
    if figure_row is not None and 0 <= figure_row < len(sources.figure_marks):
        found = sources.figure_marks[figure_row]
        if found.level == "cell":
            return ViewerTarget(evidence_id=source.id, row=found.row, cell=found.cell)
        if found.level == "row":
            return ViewerTarget(evidence_id=source.id, row=found.row)
        if found.level == "value":
            return ViewerTarget(evidence_id=source.id, mark=found.cell)
    return ViewerTarget(evidence_id=source.id)


def follow_citation(
    state: PageState,
    card: CardRef,
    turn: Turn | None,
    document: DocumentRef | None = None,
    target: ViewerTarget | None = None,
) -> PageState:
    """One click on a citation: the card opens and, when the source has a place, the viewer
    goes there (BR-U4-76). The place before is put on the history (BR-U4-70). The selection
    and the conversation do not change (BR-U4-68)."""
    new = replace(
        state,
        card=card,
        card_turn=turn,
        card_context=False,
        viewer_history=_pushed(state),
        viewer_counter=state.viewer_counter + 1,
    )
    if document is None:
        return new  # the viewer does not move (BR-U4-50)
    return replace(new, active_document=document, viewer_target=target, viewer_find=None)


def go_back(state: PageState) -> PageState:
    """Return the viewer to the place before; with an empty history nothing changes."""
    if not state.viewer_history:
        return state
    place = state.viewer_history[-1]
    return replace(
        state,
        active_document=place.document,
        viewer_target=place.target,
        card=place.card,
        card_turn=place.card_turn,
        card_context=False,
        viewer_history=state.viewer_history[:-1],
        viewer_counter=state.viewer_counter + 1,
        viewer_find=None,
    )


def close_card(state: PageState) -> PageState:
    return replace(state, card=None, card_turn=None, card_context=False)


def set_card_context(state: PageState, shown: bool) -> PageState:
    return replace(state, card_context=shown)


def open_hit(state: PageState, evidence_id: str, span: Span, words: str) -> PageState:
    """Open a hit of the search of the open report with the words marked (priority 2)."""
    if state.active_document is None:
        return state
    return replace(
        state,
        viewer_target=ViewerTarget(evidence_id=evidence_id, mark=span),
        viewer_history=_pushed(state),
        viewer_counter=state.viewer_counter + 1,
        viewer_find=words,
    )


def set_view(
    state: PageState,
    *,
    zoom: int | None = None,
    fit: bool | None = None,
    wide: bool | None = None,
) -> PageState:
    """The size of the text, the fit, and the proportion of the two areas (priority 2)."""
    return replace(
        state,
        viewer_zoom=state.viewer_zoom if zoom is None else zoom,
        viewer_fit=state.viewer_fit if fit is None else fit,
        view_wide=state.view_wide if wide is None else wide,
    )


def toggle_library(state: PageState) -> PageState:
    """The control of the top bar: the wanted state of the sidebar, and nothing else."""
    return replace(state, library_open=not state.library_open)


# --- Conversation ---------------------------------------------------------------------------


def clear_conversation(state: PageState) -> PageState:
    """Empty the chat. The selection, the open document, and the open card stay
    (BR-U4-30)."""
    return replace(
        state,
        turns=(),
        conversation_id=None,
        stale_conversation=state.conversation_id or state.stale_conversation,
        message=None,
    )


def question_problem(text: str) -> str | None:
    """Why a question is not sent, or ``None`` (BR-U4-72)."""
    stripped = text.strip()
    if not stripped:
        return texts.QUESTION_EMPTY
    if len(stripped) > QUESTION_MAX_LENGTH:
        return texts.QUESTION_TOO_LONG
    return None


def start_question(state: PageState, text: str) -> PageState:
    """Take a question for sending: the page locks until its final line (BR-U4-32)."""
    if state.busy:
        return state
    if not state.selected_years or state.selected_ticker is None:
        return replace(state, message=texts.INPUT_NO_YEAR)
    problem = question_problem(text)
    if problem is not None:
        return replace(state, message=problem)
    return replace(state, pending_question=text.strip(), busy=True, message=None)


def begin_stream(state: PageState) -> PageState:
    """The question leaves the page now. A run that ends before the final line leaves
    ``in_flight`` behind, which the next run sees."""
    return replace(state, in_flight=state.pending_question, pending_question=None)


def _unlocked(state: PageState, turn: Turn, *notes: Note) -> PageState:
    return replace(
        state,
        turns=(*state.turns, *notes, turn),
        pending_question=None,
        in_flight=None,
        busy=False,
    )


def finish_turn(
    state: PageState,
    question: str,
    event: AnswerEventSchema | ErrorEventSchema,
    sent_conversation_id: str | None,
) -> PageState:
    """Store a turn from its final line, which carries all its steps (BR-U4-83)."""
    received = event.conversation_id
    notes: list[Note] = []
    if sent_conversation_id is not None and received not in (None, sent_conversation_id):
        # The selection cannot change while a question runs, so the backend started anew.
        notes.append(Note("new_conversation", texts.NOTE_NEW_CONVERSATION))
    if isinstance(event, AnswerEventSchema):
        turn = Turn(
            question=question,
            selection=event.selection,
            conversation_id=received,
            steps=tuple(event.steps),
            answer=event.answer,
            sources=event.sources,
            limit_reached=event.limit_reached,
        )
    else:
        turn = Turn(
            question=question,
            conversation_id=received,
            steps=tuple(event.steps),
            error=ErrorBody(code=event.code, message=event.message),
        )
    new = _unlocked(state, turn, *notes)
    return replace(new, conversation_id=received or state.conversation_id)


def fail_turn(
    state: PageState,
    question: str,
    steps: tuple[StepSchema, ...],
    code: str,
    message: str,
) -> PageState:
    """End a turn that got no final line: the message and the steps that arrived
    (BR-U4-96). The page unlocks."""
    turn = Turn(question=question, steps=steps, error=ErrorBody(code=code, message=message))
    return _unlocked(state, turn)


def stop_turn(state: PageState) -> PageState:
    """A question whose stream was closed before its final line (priority 2, BR-U4-123)."""
    if state.in_flight is None:
        return replace(state, busy=False, pending_question=None)
    return _unlocked(state, Turn(question=state.in_flight, stopped=True))


# --- Reading the state ----------------------------------------------------------------------


def newest_turn(state: PageState) -> Turn | None:
    return next((item for item in reversed(state.turns) if isinstance(item, Turn)), None)


def answer_is_empty(answer: CheckedAnswerSchema) -> bool:
    """An answer that states nothing, or that the reports cannot give (BR-U4-78)."""
    outside = answer.scope in (SCOPE_OUTSIDE, SCOPE_OTHER_COMPANY)
    return outside or not (answer.sentences or answer.figures or answer.quotes)


def page_state(
    reachable: bool,
    health: HealthResponse | None,
    state: PageState,
    *,
    card_missing: bool = False,
) -> int:
    """The one state of the page, by the order of frontend-components.md Section 9."""
    newest = newest_turn(state)
    if not reachable or health is None:
        return STATE_BACKEND_DOWN
    if health.problems or (newest is not None and newest.error is not None):
        return STATE_ERROR
    if state.busy:
        return STATE_PROCESSING
    newest_answer = newest.answer if newest is not None else None
    if card_missing or (newest_answer is not None and answer_is_empty(newest_answer)):
        return STATE_NO_EVIDENCE
    if state.card is not None:
        return STATE_EVIDENCE
    if not state.selected_years:
        if not state.turns and state.active_document is None:
            return STATE_WELCOME
        return STATE_NO_REPORT
    if newest_answer is not None:
        return STATE_ANSWER
    return STATE_COMPARISON if len(state.selected_years) > 1 else STATE_SINGLE_YEAR


def input_lock(reachable: bool, health: HealthResponse | None, state: PageState) -> str | None:
    """Why the input is locked, or ``None`` when a question can be sent (BR-U4-65)."""
    if state.busy:
        return texts.INPUT_BUSY
    if not reachable or health is None:
        return texts.BACKEND_DOWN
    if health.problems or not health.questions_enabled:
        return texts.INPUT_NOT_READY
    if not state.selected_years:
        return texts.INPUT_NO_YEAR
    return None


def citation_numbers(answer: CheckedAnswerSchema) -> dict[str, int]:
    """The citations of a turn, numbered by first appearance: one ID has one number in the
    whole turn (BR-U4-75)."""
    order: list[str] = []
    for sentence in answer.sentences:
        order += sentence.citations
    order += [row.source_id for row in answer.figures]
    order += [quote.evidence_id for quote in answer.quotes]
    for row in answer.comparison:
        for year in sorted(row.cells):
            for sentence in row.cells[year]:
                order += sentence.citations
    numbers: dict[str, int] = {}
    for source_id in order:
        numbers.setdefault(source_id, len(numbers) + 1)
    return numbers


def section_of(evidence_id: str | None, first_ids: Mapping[int, str]) -> int | None:
    """The section of a passage, read from the list of the sections of its report: the
    passages of one section share the part of the ID before the number."""
    if evidence_id is None:
        return None
    stem = evidence_id.rsplit("-", 1)[0]
    return next(
        (index for index, first in first_ids.items() if first.rsplit("-", 1)[0] == stem), None
    )
