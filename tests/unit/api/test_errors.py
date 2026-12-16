"""The one error shape of the API (U4): UT-A-08 to UT-A-11 and UT-A-58."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi import APIRouter
from starlette.testclient import TestClient

from reporttrace.api import errors
from reporttrace.api.app import create_app
from reporttrace.api.errors import ERRORS, ApiError, error_response, validation_message
from reporttrace.runtime import LIBRARY_MISSING, PROBLEMS, Runtime
from reporttrace.settings import SettingsError
from tests.conftest import TEST_KEY, make_settings

EXPECTED = {
    "VALIDATION_ERROR": 422,
    "TICKER_NOT_FOUND": 404,
    "YEAR_NOT_AVAILABLE": 404,
    "EVIDENCE_NOT_FOUND": 404,
    "FIGURE_NOT_FOUND": 404,
    "LIBRARY_NOT_READY": 503,
    "NOT_FOUND": 404,
    "METHOD_NOT_ALLOWED": 405,
    "INTERNAL_ERROR": 500,
}
SECRET_TEXT = "C:\\Users\\someone\\secret-folder sk-live-value-9876"


def _client(tmp_path: Path, runtime: Runtime | None = None) -> TestClient:
    """An app without a library: every request is refused before any store is read."""
    runtime = runtime or Runtime(make_settings(tmp_path), problems=(PROBLEMS[LIBRARY_MISSING],))
    app = create_app(runtime=runtime)
    probe = APIRouter()

    @probe.get("/probe/{code}")
    def raise_code(code: str) -> None:
        raise ApiError(code)

    @probe.get("/broken")
    def broken() -> None:
        raise RuntimeError(SECRET_TEXT)

    app.include_router(probe)
    return TestClient(app, raise_server_exceptions=False)


def _shape(body: Any) -> tuple[str, str]:
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    return body["error"]["code"], body["error"]["message"]


# --- UT-A-08 --------------------------------------------------------------------------------


def test_ut_a_08_the_table_of_codes_is_the_table_of_the_rules() -> None:
    """UT-A-08: each code has one HTTP status."""
    assert {code: status for code, (status, _message) in ERRORS.items()} == EXPECTED
    for _status, message in ERRORS.values():
        assert message.isascii() and message.endswith(".")


@pytest.mark.parametrize("code", sorted(EXPECTED))
def test_ut_a_08_each_code_gives_its_status_and_the_one_shape(tmp_path: Path, code: str) -> None:
    """UT-A-08: through the handler of the app and through ``error_response``."""
    answer = _client(tmp_path).get(f"/probe/{code}")
    assert answer.status_code == EXPECTED[code]
    assert _shape(answer.json()) == (code, ERRORS[code][1])

    direct = error_response(code)
    assert direct.status_code == EXPECTED[code]
    assert _shape(json.loads(bytes(direct.body))) == (code, ERRORS[code][1])


def test_ut_a_08_library_not_ready_gives_the_problem_and_its_way_to_recover(
    tmp_path: Path,
) -> None:
    """BR-U4-11: the message of the first problem and its recovery."""
    answer = _client(tmp_path).get("/api/companies")
    problem = PROBLEMS[LIBRARY_MISSING]
    assert answer.status_code == 503
    assert _shape(answer.json()) == (
        "LIBRARY_NOT_READY",
        f"The report library is not ready. {problem.message} {problem.recovery}",
    )


# --- UT-A-09 --------------------------------------------------------------------------------

_BAD_BODIES = [
    ({"question": "q", "ticker": "not-a-ticker-9", "fiscal_years": [2030]}, "ticker"),
    ({"question": "   ", "ticker": "ABC", "fiscal_years": [2030]}, "question"),
    ({"question": "x" * 1001, "ticker": "ABC", "fiscal_years": [2030]}, "question"),
    ({"question": "q", "ticker": "ABC", "fiscal_years": []}, "fiscal_years"),
    ({"question": "q", "ticker": "ABC", "fiscal_years": [2030, 2030]}, "fiscal_years"),
    ({"question": "q", "ticker": "ABC", "fiscal_years": ["twenty-thirty"]}, "fiscal_years"),
    ({"question": "q", "ticker": "ABC", "fiscal_years": [1800]}, "fiscal_years"),
    ({"ticker": "ABC", "fiscal_years": [2030]}, "question"),
    (
        {"question": "q", "ticker": "ABC", "fiscal_years": [2030], "conversation_id": "a b/c"},
        "conversation_id",
    ),
    ({"question": "q", "ticker": "ABC", "fiscal_years": [2030], "surprise_field_77": 1}, "body"),
]


@pytest.mark.parametrize(("body", "field"), _BAD_BODIES)
def test_ut_a_09_a_validation_error_names_the_field_and_never_the_value(
    tmp_path: Path, body: dict[str, Any], field: str
) -> None:
    """UT-A-09: the field and a fixed reason; the value that was sent is not repeated."""
    answer = _client(tmp_path).post("/api/questions", json=body)
    code, message = _shape(answer.json())

    assert (answer.status_code, code) == (422, "VALIDATION_ERROR")
    assert message.startswith(f"The request is not valid: {field}: ")
    assert message.endswith(".")
    for sent in ("not-a-ticker-9", "x" * 20, "twenty-thirty", "1800", "a b/c", "surprise_field_77"):
        assert sent not in message


def test_ut_a_09_a_body_that_is_not_json_is_refused_without_its_text(tmp_path: Path) -> None:
    """UT-A-09: the body itself is named, not what it held."""
    answer = _client(tmp_path).post(
        "/api/questions",
        content=b"{this is not json 12345",
        headers={"Content-Type": "application/json"},
    )
    code, message = _shape(answer.json())
    assert (answer.status_code, code) == (422, "VALIDATION_ERROR")
    assert message == "The request is not valid: body: must be valid JSON."


def test_ut_a_09_a_path_or_query_value_of_the_wrong_form_is_named_by_its_field(
    tmp_path: Path,
) -> None:
    """UT-A-09: the same shape for the path and the query."""
    client = _client(tmp_path)
    cases = [
        ("/api/evidence/not-an-evidence-id", "evidence_id"),
        ("/api/figures/not-a-figure-id", "figure_id"),
        ("/api/reports/abc/2030", "ticker"),
        ("/api/reports/ABC/20x0", "fiscal_year"),
        ("/api/reports/ABC/2030/document?mark=7", "mark"),
        ("/api/reports/ABC/2030/document?n=-1", "n"),
    ]
    for path, field in cases:
        answer = client.get(path)
        code, message = _shape(answer.json())
        assert (answer.status_code, code) == (422, "VALIDATION_ERROR"), path
        assert message.startswith(f"The request is not valid: {field}: "), message
        assert "not-a" not in message and "20x0" not in message


def test_ut_a_09_the_message_of_an_unknown_error_type_is_general() -> None:
    """A type of Pydantic that the table does not know gets the general reason."""
    message = validation_message(
        [{"type": "a_new_type", "loc": ("body", "ticker"), "msg": "value was sk-123"}]
    )
    assert message == "The request is not valid: ticker: is not valid."
    assert validation_message([]) == ERRORS["VALIDATION_ERROR"][1]


# --- UT-A-10 --------------------------------------------------------------------------------


def test_ut_a_10_an_unexpected_exception_gives_internal_error_without_its_text(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """UT-A-10: the fixed message; the answer and the log hold no text of the exception."""
    with caplog.at_level(logging.DEBUG):
        answer = _client(tmp_path).get("/broken")

    assert answer.status_code == 500
    assert _shape(answer.json()) == ("INTERNAL_ERROR", ERRORS["INTERNAL_ERROR"][1])
    logged = "\n".join(record.getMessage() for record in caplog.records)
    for text in (answer.text, logged):
        assert "secret-folder" not in text and "sk-live-value" not in text
        assert "Traceback" not in text
    assert "RuntimeError" in logged
    own = [record for record in caplog.records if record.name == errors.logger.name]
    assert own and all(record.exc_info is None for record in own)


def test_ut_a_10_no_error_answer_holds_a_setting(tmp_path: Path) -> None:
    """BR-U4-100: the key, the base URL, the SEC string, and the data folder."""
    settings = make_settings(tmp_path)
    client = _client(tmp_path)
    answers = [
        client.get("/broken"),
        client.get("/api/companies"),
        client.get("/api/health"),
        client.get("/nothing-here"),
        client.post("/api/questions", json={}),
    ]
    for answer in answers:
        for secret in (TEST_KEY, settings.openai_base_url, settings.sec_user_agent, str(tmp_path)):
            assert secret not in answer.text


# --- UT-A-11 --------------------------------------------------------------------------------


def test_ut_a_11_an_unknown_path_and_a_wrong_method_have_the_one_shape(tmp_path: Path) -> None:
    """UT-A-11: ``NOT_FOUND`` and ``METHOD_NOT_ALLOWED``."""
    client = _client(tmp_path)

    unknown = client.get("/api/does-not-exist")
    assert unknown.status_code == 404
    assert _shape(unknown.json()) == ("NOT_FOUND", "This address does not exist.")

    wrong = client.put("/api/health")
    assert wrong.status_code == 405
    assert _shape(wrong.json()) == (
        "METHOD_NOT_ALLOWED",
        "This method is not allowed for this address.",
    )
    assert _shape(client.get("/api/questions").json())[0] == "METHOD_NOT_ALLOWED"


# --- UT-A-58 --------------------------------------------------------------------------------


def test_ut_a_58_create_app_with_wrong_settings_raises_the_settings_error_of_u0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UT-A-58: the error names the variables and no value."""
    monkeypatch.chdir(tmp_path)  # no .env file here
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setenv("BACKEND_HOST", "0.0.0.0")

    with pytest.raises(SettingsError) as caught:
        create_app()

    message = str(caught.value)
    assert "OPENAI_API_KEY is missing" in message
    assert "SEC_USER_AGENT is missing" in message
    assert "BACKEND_HOST" in message
    assert "gateway.example.test" not in message
