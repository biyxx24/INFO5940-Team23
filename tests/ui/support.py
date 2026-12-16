"""Support for the page tests (PT-01 to PT-59).

A page test runs the real page (``ui/app.py``) under ``AppTest`` of Streamlit. The page gets
a client that sends its requests to the real app of the backend in the same process, so the
page, the API, the question service, and the library are the real code; only the chat model
is the scripted one. Nothing leaves the process.

What ``AppTest`` cannot show is said where it matters: it has no browser, so it does not
load the frame, does not show time, and does not send a click while a script runs.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import httpx
import streamlit as st
from streamlit.testing.v1 import AppTest

import reporttrace.ui
from reporttrace.agent.answer_schema import AgentQuote
from reporttrace.api.schemas import AnswerEventSchema, StepEventSchema
from reporttrace.domain import Figure
from reporttrace.runtime import EMBEDDING_MODEL_MISMATCH, LIBRARY_EMPTY, LIBRARY_MISSING
from reporttrace.runtime import build_runtime as build_real_runtime
from reporttrace.ui import state as transitions
from reporttrace.ui import theme
from reporttrace.ui.client import BackendClient, BackendUnavailable, QuestionEvent
from reporttrace.ui.state import PageState, Turn
from tests.conftest import make_settings
from tests.fakes import page as p
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.embeddings import make_fake_embeddings
from tests.fakes.library import build_sample_library
from tests.fakes.question_service import NETINC25, REV25, SUPPORTED, calc, lookup, read, sentence
from tests.fakes.recording_model import answer_message, recording_model, tool_calls
from tests.fakes.u4 import (
    Backend,
    ReportSpec,
    make_backend,
    runtime_on,
    sample_backend,
    write_library,
    written_backend,
)

APP = str(Path(reporttrace.ui.__file__).resolve().parent / "app.py")
WIRE_ADDRESS = "http://127.0.0.1:8000"
TIMEOUT = 60

# The sample library: one invented company with two fiscal years.
SAMPLE = "AAPL"
ITEM7_25 = "AAPL-FY2025-ITEM7-0000"
ITEM7_24 = "AAPL-FY2024-ITEM7-0000"
ITEM8_25 = "AAPL-FY2025-ITEM8-0000"
REV_24_IN_25 = "AAPL-FIG-REV-FY2024-R2025"
CALCULATION = "CALC-001"
QUOTED_FIGURE = "increased 6% or $23.5 billion"


# A library written for a test: two companies that the sample library does not hold.
SECTIONS = (
    ("Item 1", "Business", ("The company digs stone.", "It also sells gravel.")),
    ("Item 7", "Discussion", ("Sales rose in the year.",)),
)
QUARTZ = "Quartz Quarry Corp"
RAIL = "Red River Rail Ltd"
REPORTS = [
    ReportSpec("QQQ", QUARTZ, 2029, SECTIONS, period_end=date(2029, 6, 30)),
    ReportSpec("QQQ", QUARTZ, 2030, SECTIONS, label="Fiscal 2030", period_end=date(2030, 6, 29)),
    ReportSpec("QQQ", QUARTZ, 2031, SECTIONS, period_end=date(2031, 1, 31)),
    ReportSpec("RRR", RAIL, 2030, SECTIONS),
]


# A second written library: one report with a statement table and a section of three notes.
STATEMENT = (
    "Consolidated statements (in millions, except per share amounts)\n"
    "2030 2029\n"
    "Total revenues 1,250 1,100\n"
    "Other revenues 1,250 90\n"
    "Net income 300 250\n"
)
NOTES = ("First note about leases.", "Second note about taxes.", "Third note about Sales.")
STATEMENT_REPORTS = [
    ReportSpec(
        "QQQ",
        QUARTZ,
        2030,
        sections=(
            ("Item 7", "Discussion", ("Sales rose. The sales team grew.",)),
            ("Item 8", "Financial Statements", (STATEMENT,)),
            ("Item 8, Note 1", "Notes", NOTES),
        ),
    ),
    ReportSpec("QQQ", QUARTZ, 2029, sections=(("Item 7", "Discussion", ("An older year.",)),)),
]
STATEMENT_ID = "QQQ-FY2030-ITEM8-0000"
NOTE_IDS = tuple(f"QQQ-FY2030-ITEM8NOT-000{number}" for number in range(3))
QUARTZ_REVENUE = "QQQ-FIG-REV-FY2030-R2030"


def statement_figures() -> list[Figure]:
    """The filed revenue of the statement library: the value of the row "Total revenues"."""
    return [
        Figure(
            figure_id=f"QQQ-FIG-REV-FY{year}-R2030",
            ticker="QQQ",
            line_item="revenue",
            filed_label="Total revenues",
            fiscal_year=year,
            period_start=date(year, 1, 1),
            period_end=date(year, 12, 31),
            value=Decimal(value),
            unit="USD",
            source_fiscal_year=2030,
            filing_url="https://www.sec.gov/Archives/QQQ/2030",
        )
        for year, value in ((2030, "1250000000"), (2029, "1100000000"))
    ]


def statement_script() -> list[Any]:
    """A question on the statement library whose answer cites the statement as a passage,
    a figure quoted from its table, and the filed figure of the same value."""
    stated = sentence(
        "The statement shows total revenues of 1,250, in millions.", STATEMENT_ID, topic="revenues"
    )
    return [
        tool_calls(read("Item 8", 2030)),
        tool_calls(lookup("revenue", 2030)),
        answer_message(
            make_answer(
                answer=[stated],
                figures=[
                    make_figure("Total revenues", STATEMENT_ID, quoted_text="1,250"),
                    make_figure("Revenue", QUARTZ_REVENUE),
                ],
            )
        ),
    ]


# --- The client of the page -----------------------------------------------------------------


@dataclass(frozen=True)
class Asked:
    """One question as the page sent it."""

    question: str
    ticker: str
    fiscal_years: tuple[int, ...]
    conversation_id: str | None


class PageClient(BackendClient):
    """The client of the page on the real app, which keeps what was sent and received.

    A test can also make it stand for a backend that fails: ``down`` refuses every request,
    ``prepared`` holds the events (or one exception) of the next stream in place of the
    backend, and ``interrupt_after`` ends the run of the page after that many events, as
    Streamlit does when the user uses a control while a script runs.
    """

    def __init__(self, http: Any) -> None:
        super().__init__(http=http)
        self.requests: list[tuple[str, str]] = []
        self.received: list[Any] = []
        self.asked: list[Asked] = []
        self.events: list[QuestionEvent] = []
        self.trace: list[str] = []
        self.down = False
        self.prepared: list[Any] | None = None
        self.interrupt_after: int | None = None

    def sent(self, method: str) -> list[str]:
        """The paths of the requests of one method, in order."""
        return [path for verb, path in self.requests if verb == method]

    def _send(self, method: str, path: str, **options: Any) -> Any:
        self.requests.append((method, path))
        if self.down:
            raise BackendUnavailable()
        answer = super()._send(method, path, **options)
        if answer.headers.get("content-type", "").startswith("application/json"):
            self.received.append(answer.json())
        return answer

    def _events(self, asked: Asked) -> Iterator[QuestionEvent]:
        if self.prepared is None:
            yield from super().ask(
                asked.question, asked.ticker, asked.fiscal_years, asked.conversation_id
            )
            return
        prepared, self.prepared = self.prepared, None
        for item in prepared:
            if isinstance(item, Exception):
                raise item
            yield item

    def ask(
        self,
        question: str,
        ticker: str,
        fiscal_years: tuple[int, ...] | list[int],
        conversation_id: str | None = None,
    ) -> Iterator[QuestionEvent]:
        asked = Asked(question, ticker, tuple(fiscal_years), conversation_id)
        self.asked.append(asked)
        self.requests.append(("POST", "/api/questions"))
        if self.down:
            raise BackendUnavailable()
        for number, event in enumerate(self._events(asked)):
            if self.interrupt_after is not None and number >= self.interrupt_after:
                self.interrupt_after = None
                st.stop()
            self.events.append(event)
            self.trace.append("step line" if isinstance(event, StepEventSchema) else "final line")
            yield event


class Lines(httpx.SyncByteStream):
    """The body of a stream answer: its lines, and then, when wanted, a lost connection."""

    def __init__(self, lines: Sequence[bytes], lost: bool = False) -> None:
        self._lines, self._lost = list(lines), lost

    def __iter__(self) -> Iterator[bytes]:
        yield from self._lines
        if self._lost:
            raise httpx.ReadError("the connection was lost")


class Wire:
    """The connection between the page and its backend, with the real client of the page
    at one end and the real app at the other.

    A test can take the backend away (``kit = None``: every connection is refused), put
    another backend in its place (a restart), and pass the lines of a stream answer through
    ``stream`` first, to cut the stream or to spoil a line.
    """

    def __init__(
        self, kit: Backend | None, stream: Callable[[list[bytes]], Lines] | None = None
    ) -> None:
        self.kit = kit
        self.stream = stream

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if self.kit is None:
            raise httpx.ConnectError("connection refused", request=request)
        answer = self.kit.client.request(
            request.method,
            request.url.raw_path.decode("ascii"),
            content=request.content,
            headers={"content-type": request.headers.get("content-type", "application/json")},
        )
        kind = {"content-type": answer.headers.get("content-type", "application/json")}
        streamed = request.url.path == "/api/questions" and answer.status_code == 200
        if streamed and self.stream is not None:
            lines = answer.content.splitlines(keepends=True)
            return httpx.Response(200, headers=kind, stream=self.stream(lines))
        return httpx.Response(answer.status_code, headers=kind, content=answer.content)

    def http(self) -> httpx.Client:
        """The HTTP client for the client of the page."""
        return httpx.Client(transport=httpx.MockTransport(self._answer), base_url=WIRE_ADDRESS)


def wired(wire: Wire, **seed: Any) -> tuple[AppTest, PageClient]:
    """Run the page once on a wire."""
    client = PageClient(wire.http())
    return open_page(client, **seed), client


def path_of(url: str) -> str:
    """The address of a frame without the address of the backend, as a test asks the real
    app for it."""
    split = urlsplit(url)
    return f"{split.path}?{split.query}" if split.query else split.path


# --- Backends -------------------------------------------------------------------------------


class Backends:
    """The backends of one test, each in its own folder; all are closed at the end."""

    def __init__(self, tmp_path: Path) -> None:
        self._tmp_path = tmp_path
        self._made: list[Backend] = []

    def _folder(self) -> Path:
        folder = self._tmp_path / f"backend-{len(self._made)}"
        folder.mkdir()
        return folder

    def _keep(self, kit: Backend) -> Backend:
        self._made.append(kit)
        return kit

    def sample(self, items: Sequence[Any] = ()) -> Backend:
        """The real runtime on the ingested sample library."""
        return self._keep(sample_backend(self._folder(), items))

    def sample_service(self, items: Sequence[Any] = (), **options: Any) -> Backend:
        """The real question service on the sample library, with options of the service
        (for example a lower limit of tool calls)."""
        folder = self._folder()
        library = build_sample_library(folder)
        runtime, model, log_dir = runtime_on(library, folder, items, **options)
        return self._keep(make_backend(runtime, model, library=library, log_dir=log_dir))

    def written(
        self,
        reports: Sequence[ReportSpec],
        figures: Sequence[Any] = (),
        items: Sequence[Any] = (),
    ) -> Backend:
        """The real question service on a library that holds exactly these reports."""
        folder = self._folder()
        return self._keep(written_backend(write_library(folder, reports, figures), folder, items))

    def degraded(self, code: str, reports: Sequence[ReportSpec] = ()) -> Backend:
        """The runtime that the real ``build_runtime`` builds on a library with one problem."""
        folder = self._folder()
        if code == LIBRARY_MISSING:
            settings = make_settings(folder)
        else:
            other_model = "another-embedding-model" if code == EMBEDDING_MODEL_MISMATCH else None
            library = write_library(
                folder, [] if code == LIBRARY_EMPTY else reports, embedding_model=other_model
            )
            library.close()
            settings = library.settings
            if code == EMBEDDING_MODEL_MISMATCH:
                settings.chroma_dir.mkdir(parents=True)
        model = recording_model([])
        runtime = build_real_runtime(settings, chat_model=model, embeddings=make_fake_embeddings())
        assert [problem.code for problem in runtime.problems] == [code]
        return self._keep(make_backend(runtime, model))

    def close(self) -> None:
        for kit in self._made:
            kit.close()


# --- Scripts of the model -------------------------------------------------------------------


def revenue_script(year: int = 2025) -> list[Any]:
    """A question that looks up the revenue of one year of the sample company and says it."""
    figure_id = f"AAPL-FIG-REV-FY{year}-R{year}"
    value = {2024: "$391.0 billion", 2025: "$414.5 billion"}[year]
    stated = sentence(f"Revenue was {value} in FY{year}.", figure_id, topic="revenue")
    return [
        tool_calls(lookup("revenue", year)),
        answer_message(make_answer(answer=[stated], figures=[make_figure("Revenue", figure_id)])),
    ]


def first_words(kit: Backend, evidence_id: str = ITEM7_25, count: int = 6) -> str:
    """Words of a stored passage, for a quote that the answer check accepts."""
    passage = kit.library.passages.get(evidence_id)
    assert passage is not None
    return " ".join(passage.text.split()[:count])


def rich_script(kit: Backend) -> list[Any]:
    """A question whose answer cites a filed figure, a calculation, a passage, a quoted
    figure, and a quote: every kind of source that the page can open."""
    return [
        tool_calls(read("Item 7", 2025)),
        tool_calls(lookup("revenue", 2025), lookup("net_income", 2025)),
        tool_calls(calc("percent_of", ["101050000000", "414530000000"], [NETINC25, REV25])),
        answer_message(
            make_answer(
                answer=[
                    SUPPORTED,
                    sentence("Net income was 24.4% of revenue in FY2025.", CALCULATION),
                    sentence("Total net sales increased 6% in FY2025.", ITEM7_25, topic="sales"),
                ],
                figures=[
                    make_figure("Revenue", REV25),
                    make_figure("Net income share", CALCULATION),
                    make_figure("Net sales change", ITEM7_25, quoted_text=QUOTED_FIGURE),
                ],
                quotes=[
                    AgentQuote(text=first_words(kit), evidence_id=ITEM7_25, topic="the business")
                ],
            )
        ),
    ]


# Where the citations of the answer of ``rich_script`` stand on the page.
CITE_FIGURE = "cite-0-s0-0"
CITE_CALCULATION = "cite-0-s1-0"
CITE_PASSAGE = "cite-0-s2-0"
CITE_CALCULATION_ROW = "cite-0-f1-0"
CITE_QUOTED_FIGURE = "cite-0-f2-0"
CITE_QUOTE = "cite-0-q0-0"


# --- Running the page -----------------------------------------------------------------------


def open_page(client: BackendClient, **seed: Any) -> AppTest:
    """Run the page once with this client; ``seed`` sets keys of the session state first."""
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.session_state["client"] = client
    for key, value in seed.items():
        at.session_state[key] = value
    return at.run()


def page_on(kit: Backend, **seed: Any) -> tuple[AppTest, PageClient]:
    client = PageClient(kit.client)
    return open_page(client, **seed), client


def tick(at: AppTest, ticker: str, *years: int) -> AppTest:
    for year in years:
        at.checkbox(key=f"tick-{ticker}-{year}").check().run()
    return at


def untick(at: AppTest, ticker: str, *years: int) -> AppTest:
    for year in years:
        at.checkbox(key=f"tick-{ticker}-{year}").uncheck().run()
    return at


def ask(at: AppTest, question: str) -> AppTest:
    return at.chat_input(key="question").set_value(question).run()


def click(at: AppTest, key: str) -> AppTest:
    return at.button(key=key).click().run()


def state_of(at: AppTest) -> PageState:
    """The state of the page as the session holds it."""
    return transitions.load(at.session_state)


def stored_turn(question: str, event: AnswerEventSchema | Any) -> Turn:
    """A turn as the page stores it from a final line, without a question to a model."""
    turn = transitions.finish_turn(PageState(), question, event, None).turns[-1]
    assert isinstance(turn, Turn)
    return turn


def answered_turn(
    checked: Any,
    found: Any = None,
    *,
    ticker: str = SAMPLE,
    years: tuple[int, ...] = (2025,),
    question: str = "What do the reports say?",
    steps: int = 2,
) -> Turn:
    return stored_turn(
        question, p.answer_event(checked, found, ticker=ticker, years=years, steps=steps)
    )


# --- Reading the page -----------------------------------------------------------------------


def walk(block: Any) -> Iterator[Any]:
    """Every block and element under a block, in the order of the page."""
    for child in block.children.values():
        yield child
        if hasattr(child, "children"):
            yield from walk(child)


def nodes(at: AppTest) -> list[Any]:
    return [*walk(at.main), *walk(at.sidebar)]


def area(at: AppTest, key: str) -> Any:
    """The container of the page that has this key."""
    found = [node for node in nodes(at) if hasattr(node, "children") and node.key == key]
    assert len(found) == 1, (key, len(found))
    return found[0]


def has_area(at: AppTest, key: str) -> bool:
    return any(hasattr(node, "children") and node.key == key for node in nodes(at))


def parent_of(at: AppTest, node: Any) -> Any:
    """The block that holds a block or an element directly."""
    for block in (at.main, at.sidebar, *nodes(at)):
        if hasattr(block, "children") and any(child is node for child in block.children.values()):
            return block
    raise AssertionError("the node is not on the page")


def main_areas(at: AppTest) -> tuple[Any, Any]:
    """The two columns of the main part, found from the area of the assistant."""
    row = parent_of(at, parent_of(at, area(at, theme.KEY_ASSISTANT)))
    columns = list(row.children.values())
    assert [column.type for column in columns] == ["column", "column"]
    return columns[0], columns[1]


def text_of(body: str) -> str:
    """The text of a piece of markup: tags removed, entities read."""
    return html.unescape(re.sub(r"<[^>]+>", "", body))


def pieces(body: str) -> list[str]:
    """The texts between the tags of a piece of markup."""
    return [html.unescape(part) for part in re.split(r"<[^>]+>", body) if part.strip()]


def bodies(where: Any) -> list[str]:
    """The markup of every ``st.html`` element under a block, without the style block."""
    return [item.body for item in where.html if not item.body.lstrip().startswith("<style")]


def shown(where: Any) -> list[str]:
    """What every ``st.html`` element under a block (or on the whole page) says."""
    return [text_of(body) for body in bodies(where)]


def with_class(where: Any, name: str) -> list[str]:
    """The texts of the ``st.html`` elements whose outer element has this style class."""
    wanted = re.compile(rf'^<(?:div|span) class="[^"]*\b{re.escape(name)}\b[^"]*">')
    return [text_of(body) for body in bodies(where) if wanted.match(body)]


def messages(at: AppTest) -> list[Any]:
    """The chat messages of the turns, in order: a question, then what came back for it."""
    return list(area(at, theme.KEY_TURNS).chat_message)


def parts(message: Any) -> dict[str, list[str]]:
    """The texts of an answer by the heading that they stand under; what stands before the
    first heading has the key ``""``."""
    found: dict[str, list[str]] = {"": []}
    current = ""
    for body in bodies(message):
        if body.startswith('<div class="rt-eyebrow">'):
            current = text_of(body)
            found[current] = []
        else:
            found[current].append(text_of(body))
    return found


def table_rows(where: Any, columns: int) -> list[list[Any]]:
    """The rows of a table that the page drew with columns: every row of this many cells."""
    return [
        list(node.children.values())
        for node in walk(where)
        if hasattr(node, "children")
        and len(node.children) == columns
        and all(child.type == "column" for child in node.children.values())
    ]


def cells(row: Sequence[Any]) -> list[list[str]]:
    """What each cell of a row says."""
    return [shown(cell) for cell in row]


def plain(label: str) -> str:
    """The text that a label shows: ``theme.label`` read backwards."""
    return re.sub(r"\\(.)", r"\1", label)


def keys(at: AppTest) -> list[str]:
    """The keys of every control on the page, in the order of the page."""
    return [node.key for node in nodes(at) if getattr(node, "key", None)]


def keyed(at: AppTest, key: str) -> Any:
    found = [node for node in nodes(at) if getattr(node, "key", None) == key]
    assert len(found) == 1, (key, len(found))
    return found[0]


def cite_keys(at: AppTest) -> list[str]:
    return [key for key in keys(at) if key.startswith("cite-")]


def boxes(at: AppTest, kind: str) -> list[str]:
    """The texts of the message boxes of one kind (``error`` or ``warning``)."""
    return [plain(item.value) for item in at.get(kind)]


def address(url: str) -> tuple[str, dict[str, str], str]:
    """The path, the parameters, and the fragment of an address of the document page."""
    split = urlsplit(url)
    return split.path, dict(parse_qsl(split.query)), split.fragment


def frames(at: AppTest) -> list[str]:
    """The address of every frame that the page drew."""
    return [item.proto.src for item in at.get("iframe")]


def links(at: AppTest) -> dict[str, str]:
    """The address of every link button, by its key."""
    return {item.key: item.proto.url for item in at.get("link_button")}


def card_title(at: AppTest) -> str:
    return plain(area(at, "card").label)


def company_headings(at: AppTest) -> list[str]:
    """The headings of the company groups of the Report Library."""
    return [plain(item.label) for item in at.sidebar.expander]


def expanders(where: Any, title: str) -> list[Any]:
    return [item for item in where.expander if plain(item.label) == title]


def drawn(at: AppTest) -> list[str]:
    """Every string that the page drew, wherever a reader can see it: texts, labels, help
    texts, placeholders, options, message boxes, and code blocks."""
    found: list[str] = []
    for node in nodes(at):
        kind = node.type
        if kind == "html":
            if node.body.lstrip().startswith("<style"):
                continue
            passage = 'class="rt-passage' in node.body
            found += [text_of(node.body)] if passage else pieces(node.body)
        elif kind in ("button", "checkbox", "toggle", "text_input"):
            found += [plain(node.label), plain(node.help or "")]
            found.append(getattr(node, "placeholder", "") or "")
        elif kind == "chat_input":
            found.append(node.placeholder)
        elif kind == "selectbox":
            found += [plain(node.label), *node.options]
        elif kind == "radio":
            found += [plain(node.label), *(plain(option) for option in node.options)]
        elif kind in ("expander", "status"):
            found.append(plain(node.label))
        elif kind == "popover":
            found.append(plain(node.proto.popover.label))
        elif kind == "link_button":
            found += [plain(node.proto.label), plain(node.proto.help)]
        elif kind in ("error", "warning", "code"):
            found.append(plain(node.value) if kind != "code" else node.value)
    return [item for item in found if item.strip()]
