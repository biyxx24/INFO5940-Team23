"""The backend as a whole (U4): IT-A-01 to IT-A-05 and IT-A-30 to IT-A-33.

Health, the list of companies, the reduced states, and the rules that hold for every answer:
no secret, no path, no CORS header, no documentation address, and no write to the library.
"""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from reporttrace.runtime import (
    EMBEDDING_MODEL_MISMATCH,
    INDEX_MISSING,
    LIBRARY_EMPTY,
    LIBRARY_MISSING,
    PROBLEMS,
    Runtime,
    build_runtime,
)
from tests.conftest import TEST_KEY, make_settings
from tests.fakes.embeddings import make_fake_embeddings
from tests.fakes.question_service import one_good_question
from tests.fakes.recording_model import recording_model
from tests.fakes.u4 import (
    Backend,
    ReportSpec,
    lines_of,
    make_backend,
    sample_backend,
    write_library,
    written_backend,
)

ASK = {"question": "What was revenue?", "ticker": "AAPL", "fiscal_years": [2025]}
ITEM7_25 = "AAPL-FY2025-ITEM7-0000"
REV_24_IN_25 = "AAPL-FIG-REV-FY2024-R2025"

_SECTIONS = (
    ("Item 1", "Business", ("The company sells goods.", "It also sells services.")),
    ("Item 7", "Discussion", ("Sales rose in the year.",)),
)


def _report(ticker: str = "QQQ", name: str = "Test Company", year: int = 2030) -> ReportSpec:
    return ReportSpec(ticker, name, year, sections=_SECTIONS)


@pytest.fixture(scope="module")
def sample(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Backend]:
    """The real ``build_runtime`` on the ingested sample library. The tests that share it
    only read, apart from questions, which never change the library."""
    kit = sample_backend(Path(tmp_path_factory.mktemp("sample")), [*one_good_question()] * 3)
    yield kit
    kit.close()


def _degraded(tmp_path: Path, code: str) -> Backend:
    """An app whose runtime the real ``build_runtime`` built on a library with one problem."""
    if code == LIBRARY_MISSING:
        settings = make_settings(tmp_path)
    else:
        other_model = "another-embedding-model" if code == EMBEDDING_MODEL_MISMATCH else None
        reports = [] if code == LIBRARY_EMPTY else [_report()]
        library = write_library(tmp_path, reports, embedding_model=other_model)
        library.close()
        settings = library.settings
        if code == EMBEDDING_MODEL_MISMATCH:
            settings.chroma_dir.mkdir(parents=True)
    model = recording_model([])
    runtime = build_runtime(settings, chat_model=model, embeddings=make_fake_embeddings())
    assert [problem.code for problem in runtime.problems] == [code]
    return make_backend(runtime, model)


# --- IT-A-01, IT-A-02 -----------------------------------------------------------------------


def test_it_a_01_health_reports_a_library_that_is_ready(sample: Backend) -> None:
    """IT-A-01: status ``ok``, the numbers, and the date of the library; no model call."""
    calls_before = len(sample.model.calls)
    answer = sample.client.get("/api/health")

    assert answer.status_code == 200
    body = answer.json()
    assert body["status"] == "ok" and body["problems"] == []
    assert body["library_loaded"] and body["index_ready"] and body["questions_enabled"]
    assert body["embedding_model_matches"] is True
    companies = sample.library.companies.list_companies()
    reports = sum(len(sample.library.companies.list_fiscal_years(c.ticker)) for c in companies)
    assert (body["companies"], body["reports"]) == (len(companies), reports)
    assert body["library_built_at"] == sample.runtime.library_built_at
    assert date.fromisoformat(body["library_built_at"][:10])
    assert body["library_embedding_model"] == body["configured_embedding_model"]
    assert len(sample.model.calls) == calls_before


@pytest.mark.parametrize(
    "code", [LIBRARY_MISSING, LIBRARY_EMPTY, INDEX_MISSING, EMBEDDING_MODEL_MISMATCH]
)
def test_it_a_02_each_problem_of_the_start_is_in_the_health_answer(
    tmp_path: Path, code: str
) -> None:
    """IT-A-02: status ``degraded`` with the code, the message, and the way to recover."""
    kit = _degraded(tmp_path, code)
    try:
        answer = kit.client.get("/api/health")
        body = answer.json()

        assert answer.status_code == 200
        assert body["status"] == "degraded"
        assert body["questions_enabled"] is False and body["index_ready"] is False
        assert body["problems"] == [
            {
                "code": code,
                "message": PROBLEMS[code].message,
                "recovery": PROBLEMS[code].recovery,
            }
        ]
        assert body["library_loaded"] is (code != LIBRARY_MISSING)
        assert body["embedding_model_matches"] is (
            code not in (LIBRARY_MISSING, EMBEDDING_MODEL_MISMATCH)
        )
        assert kit.model.calls == []
    finally:
        kit.close()


# --- IT-A-03 --------------------------------------------------------------------------------


def _forbidden(kit: Backend, *folders: Path) -> list[str]:
    settings = kit.runtime.settings
    words = [TEST_KEY, settings.openai_base_url, settings.sec_user_agent, "Traceback"]
    for folder in folders:
        words += [str(folder), folder.as_posix(), str(folder).replace("\\", "\\\\")]
    return words


def test_it_a_03_no_answer_holds_a_secret_or_a_path(
    sample: Backend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """IT-A-03: with and without an error, also when the code behind an endpoint fails with
    a message that holds a path and the key."""
    client = sample.client
    answers = [
        client.get("/api/health"),
        client.get("/api/companies"),
        client.get("/api/reports/AAPL/2025"),
        client.get("/api/reports/AAPL/2025/document"),
        client.get("/api/reports/AAPL/2025/search", params={"q": "revenue"}),
        client.get(f"/api/evidence/{ITEM7_25}"),
        client.get(f"/api/evidence/{ITEM7_25}/context"),
        client.get(f"/api/figures/{REV_24_IN_25}"),
        client.get(f"/api/figures/{REV_24_IN_25}/location"),
        client.post("/api/questions", json=ASK),
        client.delete("/api/conversations/some-conversation"),
        # Errors of every kind.
        client.get("/api/reports/ZZZZ/2025"),
        client.get("/api/reports/AAPL/1999"),
        client.get("/api/reports/aapl/2025"),
        client.get("/api/evidence/AAPL-FY2025-ITEM7-9999"),
        client.get("/api/evidence/not-an-id"),
        client.get("/api/figures/AAPL-FIG-REV-FY1999-R1999"),
        client.get("/api/nothing/here"),
        client.put("/api/health"),
        client.post("/api/questions", json={"question": TEST_KEY, "ticker": "bad", "x": 1}),
        client.post("/api/questions", content=b"{not json", headers={"content-type": "json"}),
        client.get(f"/api/{TEST_KEY}"),
    ]
    assert [answer.status_code for answer in answers[:11]] == [200] * 10 + [204]

    secret_place = f"{sample.runtime.settings.library_path} {TEST_KEY}"

    def failing(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError(f"cannot read {secret_place}")

    monkeypatch.setattr(sample.runtime.passages, "get", failing)
    failed = client.get(f"/api/evidence/{ITEM7_25}")
    monkeypatch.undo()
    assert failed.status_code == 500
    assert failed.json() == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "ReportTrace could not complete the request. Try again.",
        }
    }
    answers.append(failed)

    data_dir = sample.runtime.settings.data_dir
    for answer in answers:
        text = answer.text + " ".join(f"{k}: {v}" for k, v in answer.headers.items())
        for word in _forbidden(sample, data_dir, data_dir.parent, Path.home()):
            assert word not in text, (answer.request.url, word)
        if answer.status_code >= 400:
            assert set(answer.json()) == {"error"}
            assert set(answer.json()["error"]) == {"code", "message"}
            assert answer.headers["cache-control"] == "no-store"


# --- IT-A-04, IT-A-05 -----------------------------------------------------------------------


def test_it_a_04_companies_come_by_name_with_their_years_newest_first(tmp_path: Path) -> None:
    """IT-A-04: every company of the library, each year with its label and end date."""
    reports = [
        ReportSpec("ZED", "alpha Holdings", 2029, _SECTIONS, period_end=date(2029, 6, 30)),
        ReportSpec("ZED", "alpha Holdings", 2031, _SECTIONS, label="Fiscal 2031"),
        ReportSpec("ZED", "alpha Holdings", 2030, _SECTIONS),
        ReportSpec("ABC", "Zulu Corp", 2030, _SECTIONS),
        ReportSpec("MID", "Beta Limited", 2028, _SECTIONS),
    ]
    kit = written_backend(write_library(tmp_path, reports), tmp_path)
    try:
        answer = kit.client.get("/api/companies")

        assert answer.status_code == 200
        companies = answer.json()["companies"]
        assert [(c["ticker"], c["name"]) for c in companies] == [
            ("ZED", "alpha Holdings"),
            ("MID", "Beta Limited"),
            ("ABC", "Zulu Corp"),
        ]
        assert companies[0]["fiscal_years"] == [
            {"fiscal_year": 2031, "label": "Fiscal 2031", "period_end": "2031-12-31"},
            {"fiscal_year": 2030, "label": "FY2030", "period_end": "2030-12-31"},
            {"fiscal_year": 2029, "label": "FY2029", "period_end": "2029-06-30"},
        ]
        assert [len(c["fiscal_years"]) for c in companies] == [3, 1, 1]
        assert kit.model.calls == []
    finally:
        kit.close()


def test_it_a_05_without_a_library_the_endpoints_answer_503_with_the_command(
    tmp_path: Path,
) -> None:
    """IT-A-05: ``LIBRARY_NOT_READY`` with the command that builds the library."""
    kit = _degraded(tmp_path, LIBRARY_MISSING)
    try:
        for path in (
            "/api/companies",
            "/api/reports/QQQ/2030",
            "/api/reports/QQQ/2030/document",
            "/api/reports/QQQ/2030/search?q=sales",
            "/api/evidence/QQQ-FY2030-ITEM1-0000",
            "/api/evidence/QQQ-FY2030-ITEM1-0000/context",
            "/api/figures/QQQ-FIG-REV-FY2030-R2030",
            "/api/figures/QQQ-FIG-REV-FY2030-R2030/location",
        ):
            answer = kit.client.get(path)
            assert answer.status_code == 503, path
            error = answer.json()["error"]
            assert error["code"] == "LIBRARY_NOT_READY"
            assert "uv run reporttrace-ingest" in error["message"]
            assert PROBLEMS[LIBRARY_MISSING].message in error["message"]
        asked = kit.client.post("/api/questions", json={**ASK, "ticker": "QQQ"})
        assert (asked.status_code, asked.json()["error"]["code"]) == (503, "LIBRARY_NOT_READY")
        # A request that is not valid is refused as such, also without a library (BR-U4-15).
        assert kit.client.get("/api/reports/qqq/2030").status_code == 422
        assert kit.client.get("/api/health").status_code == 200
        assert kit.client.delete("/api/conversations/any-conversation").status_code == 204
    finally:
        kit.close()


def test_it_a_05_an_empty_library_lists_no_company_and_refuses_questions(
    tmp_path: Path,
) -> None:
    """The library opens and holds nothing: reading answers, questions are refused."""
    kit = _degraded(tmp_path, LIBRARY_EMPTY)
    try:
        assert kit.client.get("/api/companies").json() == {"companies": []}
        asked = kit.client.post("/api/questions", json=ASK)
        assert asked.status_code == 503
        assert PROBLEMS[LIBRARY_EMPTY].recovery in asked.json()["error"]["message"]
    finally:
        kit.close()


# --- IT-A-30 --------------------------------------------------------------------------------


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_it_a_30_no_request_changes_the_library_and_the_backend_cannot_write(
    tmp_path: Path,
) -> None:
    """IT-A-30: the hash of the library file is the same after all requests."""
    kit = sample_backend(tmp_path, [*one_good_question(), *one_good_question()])
    try:
        path = kit.runtime.settings.library_path
        before = _hash(path)
        client = kit.client

        final = lines_of(client.post("/api/questions", json=ASK))[-1]
        assert final["type"] == "answer"
        again = client.post(
            "/api/questions", json={**ASK, "conversation_id": final["conversation_id"]}
        )
        assert lines_of(again)[-1]["type"] == "answer"
        for request in (
            "/api/health",
            "/api/companies",
            "/api/reports/AAPL/2025",
            "/api/reports/AAPL/2024/document",
            f"/api/reports/AAPL/2025/document?evidence_id={ITEM7_25}&mark=0-10",
            "/api/reports/AAPL/2025/search?q=revenue",
            f"/api/evidence/{ITEM7_25}",
            f"/api/evidence/{ITEM7_25}/context",
            f"/api/figures/{REV_24_IN_25}",
            f"/api/figures/{REV_24_IN_25}/location",
        ):
            assert client.get(request).status_code == 200, request
        assert client.delete(f"/api/conversations/{final['conversation_id']}").status_code == 204
        for method in ("post", "put", "patch", "delete"):
            assert getattr(client, method)("/api/companies").status_code == 405

        assert _hash(path) == before
        connection = kit.runtime.connection
        assert connection is not None
        for statement in (
            "DELETE FROM companies",
            "UPDATE companies SET name = 'changed'",
            "CREATE TABLE extra (x)",
        ):
            with pytest.raises(sqlite3.OperationalError):
                connection.execute(statement)
        assert _hash(path) == before
    finally:
        kit.close()


# --- IT-A-31, IT-A-32 -----------------------------------------------------------------------


def test_it_a_31_no_answer_carries_a_cors_header(sample: Backend) -> None:
    """IT-A-31: also for a request with an ``Origin`` and for a preflight."""
    origin = {"Origin": "http://127.0.0.1:8501"}
    preflight = {
        **origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    client = sample.client
    answers = [
        client.get("/api/health", headers=origin),
        client.get("/api/companies", headers=origin),
        client.get("/api/reports/AAPL/2025/document", headers=origin),
        client.post("/api/questions", json=ASK, headers=origin),
        client.get("/api/reports/ZZZZ/2025", headers=origin),
        client.options("/api/questions", headers=preflight),
        client.options("/api/companies", headers=preflight),
        client.options("/api/health", headers={"Origin": "https://elsewhere.example"}),
    ]
    for answer in answers:
        cors = [name for name in answer.headers if name.lower().startswith("access-control-")]
        assert cors == [], answer.request.url
    for answer in answers[5:]:
        assert answer.status_code == 405
        assert answer.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_it_a_32_the_documentation_addresses_do_not_exist(sample: Backend, path: str) -> None:
    """IT-A-32: ``NOT_FOUND`` in the one error shape."""
    answer = sample.client.get(path)

    assert answer.status_code == 404
    assert answer.json() == {
        "error": {"code": "NOT_FOUND", "message": "This address does not exist."}
    }


# --- IT-A-33 --------------------------------------------------------------------------------


@pytest.mark.parametrize("code", [INDEX_MISSING, EMBEDDING_MODEL_MISMATCH])
def test_it_a_33_with_a_problem_of_the_index_only_reading_works_and_questions_do_not(
    tmp_path: Path, code: str
) -> None:
    """IT-A-33: the reading endpoints answer; a question gets 503 with the way to recover."""
    kit = _degraded(tmp_path, code)
    try:
        client = kit.client
        first = "QQQ-FY2030-ITEM1-0000"

        companies = client.get("/api/companies").json()["companies"]
        assert [company["ticker"] for company in companies] == ["QQQ"]
        report = client.get("/api/reports/QQQ/2030").json()
        assert [section["section"] for section in report["sections"]] == ["Item 1", "Item 7"]
        page = client.get(f"/api/reports/QQQ/2030/document?evidence_id={first}&mark=4-11")
        assert page.status_code == 200 and "<mark>company</mark>" in page.text
        assert client.get(f"/api/evidence/{first}").json()["text"] == "The company sells goods."
        context = client.get(f"/api/evidence/{first}/context").json()
        assert context["before"] is None
        assert context["after"]["text"] == "It also sells services."

        asked = client.post(
            "/api/questions", json={"question": "Why?", "ticker": "QQQ", "fiscal_years": [2030]}
        )
        assert asked.status_code == 503
        error = asked.json()["error"]
        assert error["code"] == "LIBRARY_NOT_READY"
        assert PROBLEMS[code].message in error["message"]
        assert PROBLEMS[code].recovery in error["message"]
        assert kit.model.calls == []
        assert client.delete("/api/conversations/any-conversation").status_code == 204
    finally:
        kit.close()


def test_a_runtime_that_is_closed_releases_the_library(tmp_path: Path) -> None:
    """The shutdown hook of the app closes the connection of the runtime exactly once."""
    library = write_library(tmp_path, [_report()])
    library.close()
    runtime = build_runtime(library.settings, chat_model=recording_model([]))
    kit = make_backend(runtime, recording_model([]))
    assert isinstance(kit.app.state.runtime, Runtime)
    with kit.client as client:
        assert client.get("/api/health").status_code == 200
        assert runtime.connection is not None
    assert runtime.connection is None
    runtime.close()
