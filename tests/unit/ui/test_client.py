"""The HTTP client of the page (U4): UT-P-14 and UT-P-18 to UT-P-23."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from reporttrace.api import document
from reporttrace.api.schemas import AnswerEventSchema, ErrorEventSchema, StepEventSchema
from reporttrace.ui import client as c
from reporttrace.ui import texts
from reporttrace.ui.client import BackendClient, BackendError, BackendUnavailable
from tests.fakes import page as p
from tests.fakes.question_service import one_good_question
from tests.fakes.u4 import sample_backend

BASE = "http://127.0.0.1:8000"
ITEM7_25 = "AAPL-FY2025-ITEM7-0000"


class LineStream(httpx.SyncByteStream):
    """A body that sends its lines one by one and notes each line as it is sent."""

    def __init__(self, lines: list[str], sent: list[int], fail: Exception | None = None) -> None:
        self._lines, self._sent, self._fail = lines, sent, fail

    def __iter__(self) -> Iterator[bytes]:
        for number, line in enumerate(self._lines):
            self._sent.append(number)
            yield line.encode("utf-8")
        if self._fail is not None:
            raise self._fail


def _client(handler: Callable[[httpx.Request], httpx.Response]) -> BackendClient:
    return BackendClient(http=httpx.Client(transport=httpx.MockTransport(handler), base_url=BASE))


def _streaming(lines: list[str], sent: list[int], fail: Exception | None = None) -> BackendClient:
    return _client(lambda request: httpx.Response(200, stream=LineStream(lines, sent, fail)))


def _ask(client: BackendClient, **options: Any) -> Iterator[Any]:
    return client.ask("What was revenue?", "QQQ", (2030,), **options)


# --- UT-P-18 --------------------------------------------------------------------------------


def test_ut_p_18_each_event_is_yielded_when_its_line_arrives() -> None:
    sent: list[int] = []
    lines = p.lines(p.step_event(1), p.step_event(2), p.answer_event())
    events = _ask(_streaming(lines, sent))

    first = next(events)

    assert isinstance(first, StepEventSchema) and first.step.index == 1
    assert sent == [0]  # the last line was not sent yet
    second = next(events)
    assert isinstance(second, StepEventSchema) and sent == [0, 1]
    rest = list(events)
    assert [type(event) for event in rest] == [AnswerEventSchema] and sent == [0, 1, 2]


def test_ut_p_18_the_request_carries_the_question_and_the_conversation() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, stream=LineStream(p.lines(p.error_event()), []))

    client = _client(handler)
    first = list(_ask(client))
    list(client.ask("Next?", "QQQ", [2029, 2030], conversation_id="abc"))

    assert isinstance(first[0], ErrorEventSchema)
    assert (seen[0].method, seen[0].url.path) == ("POST", "/api/questions")
    import json

    assert json.loads(seen[0].content) == {
        "question": "What was revenue?",
        "ticker": "QQQ",
        "fiscal_years": [2030],
    }
    assert json.loads(seen[1].content) == {
        "question": "Next?",
        "ticker": "QQQ",
        "fiscal_years": [2029, 2030],
        "conversation_id": "abc",
    }


# --- UT-P-19, UT-P-23 -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "failure",
    [httpx.ConnectError("refused"), httpx.ConnectTimeout("slow"), httpx.ReadTimeout("slow")],
)
def test_ut_p_19_a_refused_connection_and_a_timeout_raise_backend_unavailable(
    failure: Exception,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise failure

    client = _client(handler)

    for call in (
        client.health,
        client.companies,
        lambda: client.report("QQQ", 2030),
        lambda: client.evidence("QQQ-FY2030-ITEM7-0000"),
        lambda: client.clear("abc"),
    ):
        with pytest.raises(BackendUnavailable) as caught:
            call()
        assert caught.value.message == texts.BACKEND_DOWN
        assert "refused" not in str(caught.value) and "slow" not in str(caught.value)


def test_ut_p_19_a_question_that_cannot_be_sent_raises_backend_unavailable() -> None:
    for failure in (httpx.ConnectError("refused"), httpx.ConnectTimeout("slow")):

        def handler(request: httpx.Request, failure: Exception = failure) -> httpx.Response:
            raise failure

        with pytest.raises(BackendUnavailable):
            list(_ask(_client(handler)))


def test_ut_p_23_a_short_limit_for_connecting_and_none_for_the_stream_as_a_whole() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen[request.url.path] = request.extensions["timeout"]
        if request.url.path == "/api/questions":
            return httpx.Response(200, stream=LineStream(p.lines(p.answer_event()), []))
        return httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "m"}})

    assert (c.SHORT_TIMEOUT.connect, c.SHORT_TIMEOUT.read) == (5.0, 30.0)
    assert (c.STREAM_TIMEOUT.connect, c.STREAM_TIMEOUT.read) == (5.0, 300.0)
    list(_ask(_client(handler)))
    assert seen["/api/questions"] == {"connect": 5.0, "read": 300.0, "write": 30.0, "pool": 5.0}
    # The client that the page builds for itself uses the short limits for every request.
    own = BackendClient(environ={})
    try:
        assert own.base_url == "http://127.0.0.1:8000"
        assert own._http.timeout == c.SHORT_TIMEOUT
        assert own._http.trust_env is False
    finally:
        own.close()


# --- UT-P-20, UT-P-21 -----------------------------------------------------------------------


def test_ut_p_20_an_error_answer_raises_backend_error_with_code_and_message() -> None:
    body = {"error": {"code": "EVIDENCE_NOT_FOUND", "message": "Evidence not found."}}
    client = _client(lambda request: httpx.Response(404, json=body))

    for call in (
        lambda: client.evidence("QQQ-FY2030-ITEM7-0000"),
        lambda: client.context("QQQ-FY2030-ITEM7-0000"),
        lambda: list(_ask(client)),
        lambda: client.clear("abc"),
    ):
        with pytest.raises(BackendError) as caught:
            call()
        assert (caught.value.code, caught.value.message) == (
            "EVIDENCE_NOT_FOUND",
            "Evidence not found.",
        )


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="<html>Internal Server Error C:\\secret</html>"),
        httpx.Response(404, json={"detail": "Not Found"}),
        httpx.Response(503, json={"error": "down"}),
        httpx.Response(422, json={"error": {"code": 7, "message": None}}),
        httpx.Response(200, json={"status": "fine"}),
        httpx.Response(200, text="not json"),
    ],
)
def test_ut_p_20_a_body_of_another_form_gives_the_general_message(
    response: httpx.Response,
) -> None:
    client = _client(lambda request: response)

    with pytest.raises(BackendError) as caught:
        client.health()

    assert (caught.value.code, caught.value.message) == ("BAD_RESPONSE", texts.BAD_RESPONSE)
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (["this is not json\n"], texts.BAD_RESPONSE),
        (['{"type": "step"}\n'], texts.BAD_RESPONSE),
        (['{"type": "unknown", "conversation_id": "c"}\n'], texts.BAD_RESPONSE),
        ([*p.lines(p.step_event(1)), "[1, 2]\n"], texts.BAD_RESPONSE),
        ([*p.lines(p.answer_event(), p.step_event(1))], texts.BAD_RESPONSE),
        ([], texts.STREAM_BROKEN),
        (p.lines(p.step_event(1), p.step_event(2)), texts.STREAM_BROKEN),
    ],
)
def test_ut_p_21_a_line_that_is_no_event_or_a_stream_without_a_final_line(
    lines: list[str], message: str
) -> None:
    received: list[Any] = []

    with pytest.raises(BackendError) as caught:
        for event in _ask(_streaming(lines, [])):
            received.append(event)

    assert (caught.value.code, caught.value.message) == ("BAD_RESPONSE", message)
    # The events before the fault were delivered.
    assert all(isinstance(event, StepEventSchema | AnswerEventSchema) for event in received)


def test_ut_p_21_a_connection_that_is_lost_in_the_stream() -> None:
    received: list[Any] = []
    lost = httpx.ReadError("connection reset")

    with pytest.raises(BackendError) as caught:
        for event in _ask(_streaming(p.lines(p.step_event(1)), [], lost)):
            received.append(event)

    assert (caught.value.code, caught.value.message) == ("BAD_RESPONSE", texts.STREAM_BROKEN)
    assert len(received) == 1 and "reset" not in str(caught.value)


def test_ut_p_21_closing_the_events_closes_the_stream() -> None:
    sent: list[int] = []
    events = _ask(_streaming(p.lines(p.step_event(1), p.step_event(2), p.answer_event()), sent))

    next(events)
    events.close()  # what Streamlit does when the run of the page is stopped

    assert sent == [0]


# --- UT-P-22 --------------------------------------------------------------------------------


def test_ut_p_22_the_address_comes_from_the_environment_and_must_be_local() -> None:
    assert c.backend_address({}) == "http://127.0.0.1:8000"
    assert c.backend_address({c.BACKEND_URL_VARIABLE: ""}) == "http://127.0.0.1:8000"
    assert c.backend_address({c.BACKEND_URL_VARIABLE: "http://127.0.0.1:9123/"}) == (
        "http://127.0.0.1:9123"
    )
    assert c.backend_address({c.BACKEND_URL_VARIABLE: "http://localhost:8001"}) == (
        "http://localhost:8001"
    )
    for address in (
        "https://127.0.0.1:8000",
        "http://example.com:8000",
        "http://127.0.0.1.example.com:8000",
        "http://192.168.1.5:8000",
        "http://0.0.0.0:8000",
        "http://127.0.0.1",
        "http://127.0.0.1:8000/api",
        "http://127.0.0.1:8000?x=1",
        "http://user:word@127.0.0.1:8000",
        "ftp://127.0.0.1:8000",
        "127.0.0.1:8000",
        "not an address",
    ):
        with pytest.raises(c.BackendAddressError) as caught:
            c.backend_address({c.BACKEND_URL_VARIABLE: address})
        assert str(caught.value) == texts.BAD_ADDRESS  # a fixed text: no value is repeated
        with pytest.raises(c.BackendAddressError):
            BackendClient(environ={c.BACKEND_URL_VARIABLE: address})


def test_ut_p_22_the_viewer_mode_is_frame_unless_the_variable_says_text() -> None:
    assert c.viewer_mode({}) == c.VIEWER_FRAME
    assert c.viewer_mode({c.VIEWER_MODE_VARIABLE: "text"}) == c.VIEWER_TEXT
    assert c.viewer_mode({c.VIEWER_MODE_VARIABLE: " TEXT "}) == c.VIEWER_TEXT
    assert c.viewer_mode({c.VIEWER_MODE_VARIABLE: "pdf"}) == c.VIEWER_FRAME


def test_ut_p_22_the_client_reads_no_other_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(c.BACKEND_URL_VARIABLE, "http://localhost:8765")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-must-not-be-read")
    own = BackendClient()
    try:
        assert own.base_url == "http://localhost:8765"
        assert "sk-must-not-be-read" not in repr(vars(own))
        assert "authorization" not in {name.lower() for name in own._http.headers}
    finally:
        own.close()


# --- UT-P-14 --------------------------------------------------------------------------------


def test_ut_p_14_the_document_address_is_built_from_the_target() -> None:
    client = _client(lambda request: httpx.Response(200))
    base = f"{BASE}/api/reports/QQQ/2030/document"

    assert client.document_url("QQQ", 2030) == f"{base}?n=0"
    assert client.document_url("QQQ", 2030, section_index=4, counter=2) == f"{base}?n=2#s-4"
    passage = client.document_url("QQQ", 2030, evidence_id="QQQ-FY2030-ITEM7-0003", counter=5)
    assert passage == f"{base}?evidence_id=QQQ-FY2030-ITEM7-0003&n=5#p-QQQ-FY2030-ITEM7-0003"
    marked = client.document_url(
        "QQQ",
        2030,
        evidence_id="QQQ-FY2030-ITEM7-0003",
        mark=p.span(4, 19),
        row=p.span(30, 60),
        cell=p.span(40, 45),
        counter=6,
    )
    assert marked == (
        f"{base}?evidence_id=QQQ-FY2030-ITEM7-0003&mark=4-19&row=30-60&cell=40-45&n=6"
        "#p-QQQ-FY2030-ITEM7-0003"
    )
    # A second click on the same citation gives an address that differs in its counter only.
    again = marked.replace("n=6", "n=7")
    assert again != marked and again == client.document_url(
        "QQQ",
        2030,
        evidence_id="QQQ-FY2030-ITEM7-0003",
        mark=p.span(4, 19),
        row=p.span(30, 60),
        cell=p.span(40, 45),
        counter=7,
    )
    # Marks without a passage are never sent; the tools of priority 2 add their values.
    assert client.document_url("QQQ", 2030, mark=p.span(1, 2)) == f"{base}?n=0"
    tools = client.document_url("QQQ", 2030, find="net sales & more", zoom=125, fit=True)
    assert tools == f"{base}?n=0&find=net+sales+%26+more&zoom=125&width=fit"
    assert (c.PASSAGE_ANCHOR, c.SECTION_ANCHOR) == (
        document.PASSAGE_ANCHOR,
        document.SECTION_ANCHOR,
    )
    assert c.quote("a/b ?#") == "a%2Fb%20%3F%23"


def test_ut_p_14_the_backend_accepts_the_addresses_and_the_client_reads_its_answers(
    tmp_path: Path,
) -> None:
    """The client against the real app in the same process: every short request, a
    question, and the document addresses."""
    kit = sample_backend(tmp_path, one_good_question())
    try:
        client = BackendClient(http=kit.client)
        assert client.base_url == "http://testserver"

        assert client.health().status == "ok"
        companies = client.companies()
        assert [company.ticker for company in companies] == ["AAPL"]
        report = client.report("AAPL", 2025)
        evidence = client.evidence(ITEM7_25)
        assert evidence.section == "Item 7" and report.sections[3].section == "Item 7"
        assert client.context(ITEM7_25).before is None
        figure = client.figure("AAPL-FIG-REV-FY2024-R2025")
        assert figure.source_fiscal_year == 2025
        assert client.figure_location(figure.figure_id).figure_id == figure.figure_id
        assert client.search("AAPL", 2025, "revenue").hits
        with pytest.raises(BackendError) as caught:
            client.evidence("AAPL-FY2025-ITEM7-9999")
        assert (caught.value.code, caught.value.message) == (
            c.EVIDENCE_NOT_FOUND,
            "Evidence not found.",
        )
        with pytest.raises(BackendError) as caught:
            client.figure("AAPL-FIG-REV-FY1999-R1999")
        assert caught.value.code == c.FIGURE_NOT_FOUND

        events = list(client.ask("What was revenue?", "AAPL", (2025,)))
        assert [event.type for event in events] == ["step", "step", "answer"]
        final = events[-1]
        assert isinstance(final, AnswerEventSchema)
        client.clear(final.conversation_id)
        with pytest.raises(BackendError) as caught:
            list(client.ask("What?", "ZZZZ", (2025,)))
        assert caught.value.code == "TICKER_NOT_FOUND"

        start = evidence.text.index("Net Sales")
        url = client.document_url(
            "AAPL", 2025, evidence_id=ITEM7_25, mark=p.span(start, start + 9), counter=3
        )
        page = kit.client.get(url.split("#")[0])
        assert page.status_code == 200 and "<mark>Net Sales</mark>" in page.text
        assert f'id="{url.split("#")[1]}"' in page.text
        section = client.document_url("AAPL", 2025, section_index=report.sections[3].index)
        assert f'id="{section.split("#")[1]}"' in kit.client.get(section.split("#")[0]).text
    finally:
        kit.close()
