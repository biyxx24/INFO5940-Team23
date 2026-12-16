"""The HTTP client of the page (BR-U4-92 to BR-U4-101).

The page reaches the product through this client only. It reads two variables of the
environment, the address of the backend and the mode of the viewer, and nothing else: no
settings, no ``.env``, no secret. Every failure becomes one of two exceptions with a fixed
English message, so that the page never shows an exception of Python.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Mapping
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from reporttrace.api.schemas import (
    AnswerEventSchema,
    CompaniesResponse,
    CompanySchema,
    ErrorEventSchema,
    EvidenceContextResponse,
    EvidenceResponse,
    FigureLocationResponse,
    FigureResponse,
    HealthResponse,
    QuestionEventSchema,
    ReportResponse,
    SearchResponse,
    Span,
    StepEventSchema,
)
from reporttrace.ui import texts

BACKEND_URL_VARIABLE = "REPORTTRACE_BACKEND_URL"
VIEWER_MODE_VARIABLE = "REPORTTRACE_VIEWER_MODE"
DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"
LOCAL_HOSTS = ("127.0.0.1", "localhost")

VIEWER_FRAME = "frame"
VIEWER_TEXT = "text"

CONNECT_SECONDS = 5.0
SHORT_SECONDS = 30.0
LINE_SECONDS = 300.0
# A short request: 5 seconds to connect, 30 seconds for the rest (BR-U4-97).
SHORT_TIMEOUT = httpx.Timeout(SHORT_SECONDS, connect=CONNECT_SECONDS)
# A stream has no overall limit; only the wait between two lines is limited. The limits are
# written as connect, read, write, pool, the form that every client of this interface reads.
STREAM_LIMITS = (CONNECT_SECONDS, LINE_SECONDS, SHORT_SECONDS, CONNECT_SECONDS)
STREAM_TIMEOUT = httpx.Timeout(STREAM_LIMITS)

BAD_RESPONSE = "BAD_RESPONSE"
EVIDENCE_NOT_FOUND = "EVIDENCE_NOT_FOUND"
FIGURE_NOT_FOUND = "FIGURE_NOT_FOUND"

# The anchors of the document page of the backend (a test compares them with its code).
PASSAGE_ANCHOR = "p-"
SECTION_ANCHOR = "s-"
DEFAULT_ZOOM = 100
WIDTH_FIT = "fit"

QuestionEvent = StepEventSchema | AnswerEventSchema | ErrorEventSchema
_EVENT: TypeAdapter[QuestionEvent] = TypeAdapter(QuestionEventSchema)
Model = TypeVar("Model", bound=BaseModel)


class BackendAddressError(Exception):
    """The address of the backend is not on this laptop (BR-U4-101)."""


class BackendUnavailable(Exception):
    """The backend did not answer: it is not running, or a time limit passed."""

    def __init__(self) -> None:
        super().__init__(texts.BACKEND_DOWN)
        self.message = texts.BACKEND_DOWN


class BackendError(Exception):
    """The backend answered with an error, or with something the page cannot read."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def backend_address(environ: Mapping[str, str] | None = None) -> str:
    """The address of the backend: ``http://127.0.0.1`` or ``http://localhost`` with a
    port. Any other address is refused (BR-U4-101)."""
    env = os.environ if environ is None else environ
    address = (env.get(BACKEND_URL_VARIABLE) or DEFAULT_BACKEND_URL).strip().rstrip("/")
    try:
        parts = httpx.URL(address)
    except (httpx.InvalidURL, TypeError):
        raise BackendAddressError(texts.BAD_ADDRESS) from None
    plain = parts.path in ("", "/") and not (parts.query or parts.fragment or parts.userinfo)
    if parts.scheme != "http" or parts.host not in LOCAL_HOSTS or parts.port is None or not plain:
        raise BackendAddressError(texts.BAD_ADDRESS)
    return f"http://{parts.host}:{parts.port}"


def viewer_mode(environ: Mapping[str, str] | None = None) -> str:
    """``frame``, or ``text`` when the variable says so (BR-U4-98)."""
    env = os.environ if environ is None else environ
    wanted = (env.get(VIEWER_MODE_VARIABLE) or "").strip().lower()
    return VIEWER_TEXT if wanted == VIEWER_TEXT else VIEWER_FRAME


def _span(value: Span) -> str:
    return f"{value.start}-{value.end}"


def quote(value: str) -> str:
    """One segment of a path: letters, digits, hyphen, and underscore stay; every other
    character is written as its bytes in percent form."""
    return "".join(
        character
        if (character.isascii() and character.isalnum()) or character in "-_"
        else "".join(f"%{byte:02X}" for byte in character.encode("utf-8"))
        for character in value
    )


class BackendClient:
    """The requests of the page. ``http`` stands for the HTTP client in tests, where the
    client of the test framework calls the real app in the same process; it only needs the
    interface of ``httpx.Client``."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        http: httpx.Client | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        if http is not None:
            self.base_url = str(http.base_url).rstrip("/")
            self._http = http
        else:
            self.base_url = base_url or backend_address(environ)
            self._http = httpx.Client(
                base_url=self.base_url, timeout=SHORT_TIMEOUT, trust_env=False
            )

    def close(self) -> None:
        self._http.close()

    # --- Short requests ---------------------------------------------------------------------

    def health(self) -> HealthResponse:
        return self._get("/api/health", HealthResponse)

    def companies(self) -> list[CompanySchema]:
        return self._get("/api/companies", CompaniesResponse).companies

    def report(self, ticker: str, fiscal_year: int) -> ReportResponse:
        return self._get(f"/api/reports/{quote(ticker)}/{fiscal_year}", ReportResponse)

    def search(self, ticker: str, fiscal_year: int, words: str) -> SearchResponse:
        path = f"/api/reports/{quote(ticker)}/{fiscal_year}/search"
        return self._get(path, SearchResponse, params={"q": words})

    def evidence(self, evidence_id: str) -> EvidenceResponse:
        return self._get(f"/api/evidence/{quote(evidence_id)}", EvidenceResponse)

    def context(self, evidence_id: str) -> EvidenceContextResponse:
        path = f"/api/evidence/{quote(evidence_id)}/context"
        return self._get(path, EvidenceContextResponse)

    def figure(self, figure_id: str) -> FigureResponse:
        return self._get(f"/api/figures/{quote(figure_id)}", FigureResponse)

    def figure_location(self, figure_id: str) -> FigureLocationResponse:
        path = f"/api/figures/{quote(figure_id)}/location"
        return self._get(path, FigureLocationResponse)

    def clear(self, conversation_id: str) -> None:
        """Ask the backend to forget a conversation; it answers 204 for any ID."""
        response = self._send("DELETE", f"/api/conversations/{quote(conversation_id)}")
        if response.status_code != 204:
            raise _error_of(response)

    # --- The stream -------------------------------------------------------------------------

    def ask(
        self,
        question: str,
        ticker: str,
        fiscal_years: tuple[int, ...] | list[int],
        conversation_id: str | None = None,
    ) -> Iterator[QuestionEvent]:
        """Send a question and yield each event when its line arrives (BR-U4-81).

        The last event is an answer or an error. A line that is not a valid event, and a
        stream that ends without a final line, raise ``BackendError`` (BR-U4-96).
        """
        body: dict[str, Any] = {
            "question": question,
            "ticker": ticker,
            "fiscal_years": list(fiscal_years),
        }
        if conversation_id is not None:
            body["conversation_id"] = conversation_id
        final = False
        try:
            with self._http.stream(
                "POST", "/api/questions", json=body, timeout=STREAM_LIMITS
            ) as response:
                if response.status_code != 200:
                    response.read()
                    raise _error_of(response)
                for line in response.iter_lines():
                    if not line.strip():
                        continue
                    if final:
                        raise BackendError(BAD_RESPONSE, texts.BAD_RESPONSE)
                    try:
                        event = _EVENT.validate_json(line)
                    except ValidationError:
                        raise BackendError(BAD_RESPONSE, texts.BAD_RESPONSE) from None
                    final = not isinstance(event, StepEventSchema)
                    yield event
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise BackendUnavailable() from None
        except httpx.TransportError:
            # The connection was lost, or no line came within the limit.
            raise BackendError(BAD_RESPONSE, texts.STREAM_BROKEN) from None
        if not final:
            raise BackendError(BAD_RESPONSE, texts.STREAM_BROKEN)

    # --- The document -----------------------------------------------------------------------

    def document_url(
        self,
        ticker: str,
        fiscal_year: int,
        *,
        evidence_id: str | None = None,
        section_index: int | None = None,
        mark: Span | None = None,
        row: Span | None = None,
        cell: Span | None = None,
        counter: int = 0,
        find: str | None = None,
        zoom: int = DEFAULT_ZOOM,
        fit: bool = False,
    ) -> str:
        """The address of the document page for the frame (BR-U4-76).

        The fragment names the passage or the section, so the browser shows the place
        without a script. ``counter`` changes with every click on a citation, so a second
        click on the same citation loads the frame again.
        """
        params: list[tuple[str, str | int | float | bool | None]] = []
        if evidence_id is not None:
            params.append(("evidence_id", evidence_id))
            for name, value in (("mark", mark), ("row", row), ("cell", cell)):
                if value is not None:
                    params.append((name, _span(value)))
        params.append(("n", str(counter)))
        if find:
            params.append(("find", find))
        if zoom != DEFAULT_ZOOM:
            params.append(("zoom", str(zoom)))
        if fit:
            params.append(("width", WIDTH_FIT))
        fragment = ""
        if evidence_id is not None:
            fragment = f"#{PASSAGE_ANCHOR}{evidence_id}"
        elif section_index is not None:
            fragment = f"#{SECTION_ANCHOR}{section_index}"
        path = f"/api/reports/{quote(ticker)}/{fiscal_year}/document"
        return f"{self.base_url}{path}?{httpx.QueryParams(params)}{fragment}"

    # --- Helpers ----------------------------------------------------------------------------

    def _send(self, method: str, path: str, **options: Any) -> httpx.Response:
        try:
            return self._http.request(method, path, **options)
        except httpx.HTTPError:
            raise BackendUnavailable() from None

    def _get(self, path: str, model: type[Model], **options: Any) -> Model:
        response = self._send("GET", path, **options)
        if response.status_code != 200:
            raise _error_of(response)
        try:
            return model.model_validate_json(response.content)
        except ValidationError:
            raise BackendError(BAD_RESPONSE, texts.BAD_RESPONSE) from None


def _error_of(response: httpx.Response) -> BackendError:
    """The code and the message of an error answer; a body of another form gives the
    general message (BR-U4-94)."""
    try:
        error = json.loads(response.content)["error"]
        code, message = error["code"], error["message"]
    except (ValueError, KeyError, TypeError):
        return BackendError(BAD_RESPONSE, texts.BAD_RESPONSE)
    if not isinstance(code, str) or not isinstance(message, str):
        return BackendError(BAD_RESPONSE, texts.BAD_RESPONSE)
    return BackendError(code, message)
