"""The questions endpoint and the conversations (U4): IT-A-06 to IT-A-19.

The app runs with the real question service of U3 on the sample library. The scripted
model stands for the chat model; nothing leaves the process.
"""

from __future__ import annotations

import dataclasses
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from reporttrace.agent.answer_schema import AgentQuote
from reporttrace.api.dependencies import require_library, require_questions
from reporttrace.api.routers import questions as questions_router
from reporttrace.api.routers.questions import question_lines
from reporttrace.domain import AnswerEvent, QuestionRequest, Selection
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.library import SampleLibrary, build_sample_library
from tests.fakes.question_service import (
    GOOD,
    NETINC25,
    REV25,
    SUPPORTED,
    PausingStore,
    calc,
    lookup,
    one_good_question,
    read,
    read_log,
    sentence,
)
from tests.fakes.recording_model import answer_message, tool_calls
from tests.fakes.u4 import Backend, lines_of, make_backend, runtime_on

ITEM7_25 = "AAPL-FY2025-ITEM7-0000"
ASK = {"question": "What was revenue?", "ticker": "AAPL", "fiscal_years": [2025]}


@pytest.fixture(scope="module")
def library(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SampleLibrary]:
    lib = build_sample_library(Path(tmp_path_factory.mktemp("library")))
    yield lib
    lib.close()


def backend(library: SampleLibrary, tmp_path: Path, items: Any, **options: Any) -> Backend:
    """An app around the real question service, with the scripted model."""
    runtime, model, log_dir = runtime_on(library, tmp_path, items, **options)
    return make_backend(runtime, model, log_dir=log_dir)


def ask(kit: Backend, **changes: Any) -> Any:
    return kit.client.post("/api/questions", json={**ASK, **changes})


def rich_question(library: SampleLibrary) -> tuple[list[Any], str]:
    """A script with a passage, two figures, a calculation, and a quote; and the quote."""
    passage = library.passages.get(ITEM7_25)
    assert passage is not None
    quote = " ".join(passage.text.split()[:6])
    script = [
        tool_calls(read("Item 7", 2025)),
        tool_calls(lookup("revenue", 2025), lookup("net_income", 2025)),
        tool_calls(calc("percent_of", ["101050000000", "414530000000"], [NETINC25, REV25])),
        answer_message(
            make_answer(
                answer=[
                    SUPPORTED,
                    sentence("Net income was 24.4% of revenue in FY2025.", "CALC-001"),
                ],
                figures=[
                    make_figure("Revenue", REV25),
                    make_figure("Net income share", "CALC-001"),
                ],
                quotes=[AgentQuote(text=quote, evidence_id=ITEM7_25, topic="the business")],
            )
        ),
    ]
    return script, quote


# --- IT-A-06, IT-A-07 -----------------------------------------------------------------------


def test_it_a_06_a_question_is_answered_as_lines_of_json(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-06: status 200, ``application/x-ndjson``, step lines first, one answer line last."""
    kit = backend(library, tmp_path, one_good_question())
    answer = ask(kit)

    assert answer.status_code == 200
    assert answer.headers["content-type"].startswith("application/x-ndjson")
    assert answer.headers["cache-control"] == "no-store"
    assert answer.text.endswith("\n") and "\n\n" not in answer.text
    lines = lines_of(answer)
    assert all(isinstance(line, dict) for line in lines)
    assert [line["type"] for line in lines] == ["step", "step", "answer"]
    final = lines[-1]
    assert set(final) == {
        "type",
        "conversation_id",
        "selection",
        "answer",
        "steps",
        "limit_reached",
        "sources",
    }
    assert final["selection"] == {"ticker": "AAPL", "fiscal_years": [2025]}
    assert all(set(line) == {"type", "conversation_id", "step"} for line in lines[:-1])
    assert {line["conversation_id"] for line in lines} == {final["conversation_id"]}


def test_it_a_07_the_step_lines_are_the_steps_of_the_final_line(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-07: the same steps in the same order, and no line that U3 did not yield."""
    script, _quote = rich_question(library)
    kit = backend(library, tmp_path, script)
    lines = lines_of(ask(kit, question="How much of revenue was net income?"))

    steps = [line["step"] for line in lines if line["type"] == "step"]
    assert steps == lines[-1]["steps"]
    assert [step["index"] for step in steps] == list(range(1, len(steps) + 1))
    assert [step["kind"] for step in steps] == [
        "read_section",
        "figure_lookup",
        "figure_lookup",
        "calculation",
        "answer_check",
    ]
    assert {line["type"] for line in lines} == {"step", "answer"}
    assert len(kit.model.calls) == 4


# --- IT-A-08 to IT-A-11 ---------------------------------------------------------------------

_REFUSED = [
    {"question": ""},
    {"question": "   "},
    {"question": "q" * 1001},
    {"fiscal_years": []},
    {"fiscal_years": [2022, 2023, 2024, 2025]},
    {"fiscal_years": [2025, 2025]},
    {"ticker": "aapl"},
    {"ticker": "TOOLONG"},
    {"conversation_id": "not a valid id"},
]


@pytest.mark.parametrize("changes", _REFUSED)
def test_it_a_08_a_request_that_is_not_valid_gets_422_and_no_stream(
    library: SampleLibrary, tmp_path: Path, changes: dict[str, Any]
) -> None:
    """IT-A-08: wrong length, no year, four years, a repeated year, a ticker of the wrong
    form. The model is not called."""
    kit = backend(library, tmp_path, [])
    answer = ask(kit, **changes)

    assert answer.status_code == 422
    assert answer.headers["content-type"].startswith("application/json")
    assert answer.json()["error"]["code"] == "VALIDATION_ERROR"
    assert kit.model.calls == []
    assert read_log(kit.log_dir or tmp_path) == []


def test_it_a_09_a_company_that_is_not_in_the_library_gets_404(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-09."""
    kit = backend(library, tmp_path, [])
    answer = ask(kit, ticker="ZZZZ")

    assert answer.status_code == 404
    assert answer.json() == {
        "error": {"code": "TICKER_NOT_FOUND", "message": "This company is not in the library."}
    }
    assert kit.model.calls == []


def test_it_a_10_a_year_that_the_company_does_not_have_gets_404(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-10: also when only one of the years is missing."""
    kit = backend(library, tmp_path, [])
    for years in ([2023], [2024, 2026], [2020, 2024, 2025]):
        answer = ask(kit, fiscal_years=years)
        assert answer.status_code == 404
        assert answer.json()["error"]["code"] == "YEAR_NOT_AVAILABLE"
    assert kit.model.calls == []


def test_it_a_11_with_a_problem_of_the_library_a_question_gets_503(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-11: the message names the problem and the way to recover."""
    from reporttrace.runtime import EMBEDDING_MODEL_MISMATCH, INDEX_MISSING, PROBLEMS

    for code in (INDEX_MISSING, EMBEDDING_MODEL_MISMATCH):
        kit = backend(library, tmp_path / code, [], problems=(PROBLEMS[code],))
        answer = ask(kit)
        assert answer.status_code == 503
        body = answer.json()["error"]
        assert body["code"] == "LIBRARY_NOT_READY"
        assert PROBLEMS[code].message in body["message"]
        assert PROBLEMS[code].recovery in body["message"]
        assert kit.model.calls == []
        # A request that is not valid is still answered with 422 (BR-U4-15).
        assert ask(kit, ticker="bad").status_code == 422


# --- IT-A-12 --------------------------------------------------------------------------------


def test_it_a_12_a_model_failure_is_the_last_line_with_the_steps_so_far(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-12: status 200, a last line ``error``, and no answer line."""
    kit = backend(
        library,
        tmp_path,
        [tool_calls(lookup("revenue", 2025)), RuntimeError("the gateway is down")],
    )
    answer = ask(kit)
    lines = lines_of(answer)

    assert answer.status_code == 200
    assert [line["type"] for line in lines] == ["step", "error"]
    final = lines[-1]
    assert set(final) == {"type", "conversation_id", "code", "message", "steps"}
    assert final["code"] == "MODEL_ERROR"
    assert final["message"].startswith("The AI service did not respond")
    assert final["steps"] == [lines[0]["step"]]
    assert "gateway is down" not in answer.text
    assert "answer" not in final and "sources" not in final


# --- IT-A-13, IT-A-19 -----------------------------------------------------------------------


def test_it_a_13_a_follow_up_continues_and_another_selection_starts_anew(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-13: the evidence of one conversation never reaches another."""
    kit = backend(
        library, tmp_path, [*one_good_question(), answer_message(GOOD), *one_good_question()]
    )
    first = lines_of(ask(kit))[-1]
    # The follow-up cites the figure of the first question without a tool call: it passes
    # the answer check only because the conversation and its evidence are the same.
    second = lines_of(
        ask(kit, question="Say that again.", conversation_id=first["conversation_id"])
    )[-1]
    assert second["type"] == "answer"
    assert second["conversation_id"] == first["conversation_id"]
    assert [step["kind"] for step in second["steps"]] == ["answer_check"]

    third = lines_of(ask(kit, fiscal_years=[2024, 2025], conversation_id=first["conversation_id"]))[
        -1
    ]
    assert third["type"] == "answer"
    assert third["conversation_id"] != first["conversation_id"]
    assert third["selection"]["fiscal_years"] == [2024, 2025]
    # The conversation that was left is closed: its ID starts a new one.
    assert kit.runtime.registry is not None
    assert kit.runtime.registry.get(first["conversation_id"]) is None


def test_it_a_13_a_new_conversation_cannot_use_the_evidence_of_another(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-13: without its own lookup, a citation of the other conversation is not
    supported, so the checked answer does not state it."""
    kit = backend(
        library, tmp_path, [*one_good_question(), answer_message(GOOD), answer_message(GOOD)]
    )
    first = lines_of(ask(kit))[-1]
    assert first["answer"]["sentences"]

    other = lines_of(ask(kit, question="Say that again."))[-1]  # no conversation ID

    assert other["conversation_id"] != first["conversation_id"]
    assert other["type"] == "answer"
    assert other["answer"]["sentences"] == [] and other["answer"]["figures"] == []
    assert other["sources"]["items"] == {}


def test_it_a_19_delete_answers_204_and_the_old_id_starts_a_new_conversation(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-19: for a known and for an unknown ID."""
    kit = backend(library, tmp_path, [*one_good_question(), *one_good_question()])
    first = lines_of(ask(kit))[-1]
    known = first["conversation_id"]

    cleared = kit.client.delete(f"/api/conversations/{known}")
    assert (cleared.status_code, cleared.content) == (204, b"")
    assert kit.client.delete("/api/conversations/never-seen-before").status_code == 204
    assert kit.client.delete(f"/api/conversations/{known}").status_code == 204
    bad = kit.client.delete("/api/conversations/not%20valid")
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "VALIDATION_ERROR")

    again = lines_of(ask(kit, conversation_id=known))[-1]
    assert again["type"] == "answer" and again["conversation_id"] != known
    # The cleared conversation is started again from nothing: it needed its own lookup.
    assert [step["kind"] for step in again["steps"]] == ["figure_lookup", "answer_check"]


# --- IT-A-14 --------------------------------------------------------------------------------


def test_it_a_14_a_second_request_for_a_busy_conversation_is_refused_in_its_stream(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-14: ``CONVERSATION_BUSY``, and the first question still gets its answer."""
    held = PausingStore(library.figures, "find", pause_on=2)
    kit = backend(
        library,
        tmp_path,
        [*one_good_question(), tool_calls(lookup("net_income", 2025)), answer_message(GOOD)],
        figures=held,
    )
    conversation_id = lines_of(ask(kit))[-1]["conversation_id"]
    results: dict[str, Any] = {}

    def slow_question() -> None:
        results["slow"] = ask(kit, question="And net income?", conversation_id=conversation_id)

    worker = threading.Thread(target=slow_question)
    worker.start()
    try:
        assert held.entered.wait(timeout=20)
        early = ask(kit, question="Too early", conversation_id=conversation_id)
    finally:
        held.release.set()
        worker.join(timeout=30)
    assert not worker.is_alive()

    busy = lines_of(early)
    assert early.status_code == 200
    assert [line["type"] for line in busy] == ["error"]
    assert busy[0]["code"] == "CONVERSATION_BUSY" and busy[0]["steps"] == []
    slow = lines_of(results["slow"])
    assert slow[-1]["type"] == "answer"
    assert slow[-1]["conversation_id"] == conversation_id


# --- IT-A-15, IT-A-16 -----------------------------------------------------------------------


def test_it_a_15_the_answer_line_carries_the_sources(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-15: the kind of each citation, the positions of a quote, and the details of a
    calculation."""
    script, quote = rich_question(library)
    kit = backend(library, tmp_path, script)
    final = lines_of(ask(kit, question="How much of revenue was net income?"))[-1]
    sources = final["sources"]

    assert sources["complete"] is True
    assert {key: item["kind"] for key, item in sources["items"].items()} == {
        REV25: "figure",
        "CALC-001": "calculation",
        NETINC25: "figure",
        ITEM7_25: "passage",
    }
    assert all(item["found"] for item in sources["items"].values())
    passage = library.passages.get(ITEM7_25)
    assert passage is not None
    (mark,) = sources["quote_marks"]
    assert mark["found"] is True
    cut = passage.text[mark["span"]["start"] : mark["span"]["end"]]
    assert " ".join(cut.split()) == quote
    assert sources["items"][ITEM7_25]["section"] == "Item 7"
    assert sources["items"][ITEM7_25]["report_year"] == 2025
    assert [m["level"] for m in sources["figure_marks"]] == ["none", "none"]
    calculation = sources["calculations"]["CALC-001"]
    assert calculation["operation"] == "percent_of"
    assert [operand["source_id"] for operand in calculation["operands"]] == [NETINC25, REV25]
    assert [operand["value"] for operand in calculation["operands"]] == [
        "101050000000",
        "414530000000",
    ]
    assert calculation["operands"][1]["value_text"] == "414,530,000,000"
    assert calculation["formula"] and calculation["result"]


def test_it_a_16_the_answer_of_the_line_is_the_checked_answer_of_the_service(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-16: field for field. The API adds no sentence and removes none."""
    script, _quote = rich_question(library)
    kit = backend(library, tmp_path, [*script, *script])
    assert kit.runtime.service is not None
    request = QuestionRequest("How much of revenue was net income?", Selection("AAPL", (2025,)))
    direct = list(kit.runtime.service.ask(request))[-1]
    assert isinstance(direct, AnswerEvent)

    final = lines_of(ask(kit, question="How much of revenue was net income?"))[-1]

    expected = dataclasses.asdict(direct.answer)
    assert final["answer"] == expected
    assert final["limit_reached"] == direct.limit_reached
    assert [step["description"] for step in final["steps"]] == [
        step.description for step in direct.steps
    ]


# --- IT-A-17, IT-A-18 -----------------------------------------------------------------------


def test_it_a_17_closing_the_stream_cancels_the_question_and_frees_the_conversation(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """IT-A-17: the run log has one line with the status cancelled."""
    kit = backend(library, tmp_path, [*one_good_question(), *one_good_question()])
    runtime = kit.runtime
    request_scope: Any = type("Scope", (), {"app": kit.app})()
    questions = require_questions(runtime, require_library(request_scope, runtime))
    stream = question_lines(
        questions, QuestionRequest("What was revenue?", Selection("AAPL", (2025,)))
    )

    first_line = next(stream)
    assert '"type":"step"' in first_line
    stream.close()

    log = read_log(kit.log_dir or tmp_path)
    assert [line["status"] for line in log] == ["cancelled"]
    conversation_id = log[0]["conversation_id"]
    # The conversation is free: the next question with its ID is answered, not busy.
    final = lines_of(ask(kit, conversation_id=conversation_id))[-1]
    assert final["type"] == "answer"
    assert [line["status"] for line in read_log(kit.log_dir or tmp_path)] == [
        "cancelled",
        "answered",
    ]


def test_it_a_18_a_failure_of_the_api_code_ends_the_stream_with_internal_error(
    library: SampleLibrary, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """IT-A-18, first half: the steps that were sent are in the error line."""
    real = questions_router.step_event_schema
    seen = {"steps": 0}

    def failing(event: Any) -> Any:
        seen["steps"] += 1
        if seen["steps"] == 2:
            raise RuntimeError("a failure with a path C:\\secret\\folder")
        return real(event)

    monkeypatch.setattr(questions_router, "step_event_schema", failing)
    kit = backend(library, tmp_path, [*one_good_question(), *one_good_question()])
    answer = ask(kit)
    lines = lines_of(answer)

    assert answer.status_code == 200
    assert [line["type"] for line in lines] == ["step", "error"]
    assert lines[-1]["code"] == "INTERNAL_ERROR"
    assert lines[-1]["message"] == "ReportTrace could not complete the request. Try again."
    assert lines[-1]["steps"] == [lines[0]["step"]]
    assert "secret" not in answer.text
    # The question was closed in U3 and the service works for the next one.
    monkeypatch.setattr(questions_router, "step_event_schema", real)
    assert lines_of(ask(kit))[-1]["type"] == "answer"


def test_it_a_18_a_failure_of_the_sources_still_delivers_the_checked_answer(
    library: SampleLibrary, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """IT-A-18, second half: ``complete`` is false and the answer is unchanged."""
    kit = backend(library, tmp_path, [*one_good_question(), *one_good_question()])
    good = lines_of(ask(kit))[-1]

    def broken(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("the sources failed")

    monkeypatch.setattr(questions_router, "build_sources", broken)
    final = lines_of(ask(kit))[-1]

    assert final["type"] == "answer"
    assert final["answer"] == good["answer"] and final["answer"]["sentences"]
    assert final["sources"] == {
        "complete": False,
        "items": {},
        "quote_marks": [],
        "figure_marks": [],
        "calculations": {},
    }
    assert good["sources"]["complete"] is True
