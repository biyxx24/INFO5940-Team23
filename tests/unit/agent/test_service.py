"""The question service (UT-Q1 to UT-Q13)."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from reporttrace.agent import prompts
from reporttrace.agent.answer_schema import AgentAnswer
from reporttrace.agent.middleware import ContextWindowMiddleware
from reporttrace.agent.prompts import render_checked_answer
from reporttrace.agent.service import ERROR_MESSAGES, QuestionRun, QuestionService
from reporttrace.domain import (
    AnswerEvent,
    ErrorEvent,
    QuestionEvent,
    StepEvent,
    StepKind,
)
from tests.conftest import TEST_KEY
from tests.fakes.fake_index import FakePassageIndex, sample_passages
from tests.fakes.library import SampleLibrary
from tests.fakes.question_service import (
    BAD,
    BOTH_YEARS,
    GOOD,
    NETINC25,
    ONE_YEAR,
    OUTSIDE,
    REV24,
    REV25,
    SUPPORTED,
    UNSUPPORTED,
    FailingStore,
    PausingStore,
    ServiceKit,
    answered,
    failed,
    kinds,
    lookup,
    make_service,
    one_good_question,
    search,
)
from tests.fakes.recording_model import answer_message, text_message, tool_calls

SECRET = f"secret detail {TEST_KEY}"


def release_when_stopped(monkeypatch: pytest.MonkeyPatch, store: PausingStore) -> list[bool]:
    """Let the held tool call go on as soon as the service has set the stop flag.

    The returned list gets the value of the stop flag at the moment the stream is closed.
    """
    flags: list[bool] = []
    original = QuestionService._close_stream

    def hooked(self: QuestionService, run: QuestionRun) -> None:
        flags.append(bool(run.gate and run.gate.stop))
        store.release.set()
        original(self, run)

    monkeypatch.setattr(QuestionService, "_close_stream", hooked)
    return flags


# UT-Q1 ---------------------------------------------------------------------------------


def test_steps_come_first_then_exactly_one_final_event(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025), search("net sales", 2023)),
            tool_calls(lookup("revenue", 2024)),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    events = kit.ask()

    answer = answered(events)
    steps = [event.step for event in events if isinstance(event, StepEvent)]
    assert [(step.index, step.kind) for step in steps] == [
        (1, StepKind.FIGURE_LOOKUP),
        (2, StepKind.SEARCH),
        (3, StepKind.TOOL_ERROR),
        (4, StepKind.FIGURE_LOOKUP),
        (5, StepKind.ANSWER_CHECK),
    ]
    assert [step.description for step in steps] == [
        "Retrieving reported revenue for FY2025.",
        'Searching the FY2023 annual report for information on "net sales".',
        "FY2023 is not one of the selected years.",
        "Retrieving reported revenue for FY2024.",
        "Verifying citations and financial figures against the evidence.",
    ]
    assert [step.fiscal_year for step in steps] == [2025, 2023, 2023, 2024, None]
    elapsed = [step.elapsed_ms for step in steps]
    assert elapsed == sorted(elapsed) and elapsed[0] >= 0
    # the final event carries every step, and all events name the same conversation
    assert answer.steps == steps and not answer.limit_reached
    assert answer.selection == BOTH_YEARS
    assert {event.conversation_id for event in events} == {answer.conversation_id}
    assert [sentence.text for sentence in answer.answer.sentences] == [SUPPORTED.text]
    assert kit.registry.get(answer.conversation_id) is not None


# UT-Q2 ---------------------------------------------------------------------------------


def test_the_thread_is_cleaned_after_an_answer(library: SampleLibrary, tmp_path: Path) -> None:
    kit = make_service(
        library,
        [
            # a runs, a2 repeats it, b runs, c is blocked by the limit of 3
            tool_calls(
                lookup("revenue", 2025, "a"),
                lookup("revenue", 2025, "a2"),
                lookup("revenue", 2024, "b"),
                lookup("net_income", 2025, "c"),
            ),
            answer_message(BAD),
            answer_message(GOOD),
        ],
        tmp_path,
        tool_call_limit=3,
    )
    events = kit.ask()

    answer = answered(events)
    assert sorted(kinds(events)[:4]) == [
        "figure_lookup",
        "figure_lookup",
        "limit_reached",
        "tool_error",
    ]
    assert kinds(events)[4:] == ["answer_check", "second_attempt", "answer_check"]
    (line,) = kit.lines()
    run_id = line["run_id"]
    thread = kit.thread(answer.conversation_id)
    question, calls, result_a, result_b, shown = thread
    assert isinstance(question, HumanMessage) and question.id == f"q-{run_id}"
    assert question.content == "What was revenue?"
    # the model message keeps its ID and only the calls that ran
    assert isinstance(calls, AIMessage)
    assert [call["id"] for call in calls.tool_calls] == ["a", "b"]
    assert isinstance(result_a, ToolMessage) and isinstance(result_b, ToolMessage)
    assert (result_a.tool_call_id, result_b.tool_call_id) == ("a", "b")
    assert REV25 in str(result_a.content) and REV24 in str(result_b.content)
    # the compact checked answer stands for the drafts and the retry message
    assert isinstance(shown, AIMessage) and shown.id == f"ans-{run_id}"
    assert shown.content == render_checked_answer(answer.answer)
    assert "{" not in str(shown.content) and not shown.tool_calls
    text = " ".join(str(message.content) for message in thread)
    for gone in ("[Answer check]", "REPEATED_CALL", "Tool call limit exceeded", "12.5%"):
        assert gone not in text
    assert not any(str(message.id).startswith("retry-") for message in thread)
    # the second attempt saw the retry message; the drafts are in the log only
    retry = [m for m in kit.model.calls[2].messages if str(m.id) == f"retry-{run_id}"]
    assert len(retry) == 1 and str(retry[0].content).startswith("[Answer check]")
    assert len(line["drafts"]) == 2 and "12.5%" in line["drafts"][0]


# UT-Q3 ---------------------------------------------------------------------------------


def test_a_failure_in_the_first_question_leaves_the_conversation_empty(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """The failure comes in the second call of a batch, when the first result is pending."""
    broken = FailingStore(library.figures, "find", sqlite3.OperationalError(SECRET), fail_from=2)
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a"), lookup("revenue", 2024, "b")),
            *one_good_question(),
        ],
        tmp_path,
        figures=broken,
    )
    events = kit.ask()

    error = failed(events, "TOOL_FAILURE")
    assert kinds(events) == ["figure_lookup", "figure_lookup"] and len(error.steps) == 2
    cid = str(error.conversation_id)
    conversation = kit.registry.get(cid)
    assert conversation is not None and conversation.active_run_id is None
    assert kit.thread(cid) == [] and kit.evidence_ids(cid) == []
    assert conversation.evidence.faults() == [] and conversation.evidence.anomalies() == []
    (line,) = kit.lines()
    assert [(c["call_id"], c["status"], c["error_code"]) for c in line["tool_calls"]] == [
        ("a", "ok", None),
        ("b", "failed", "TOOL_FAILURE"),
    ]
    assert line["budget_used"] == 2 and not line["conversation_reset"]

    # the next question goes on normally and sees nothing of the failed one
    broken._fail_from = 99
    again = answered(kit.ask(conversation_id=cid))
    assert again.conversation_id == cid
    assert [message.type for message in kit.model.calls[-2].messages] == ["system", "human"]


def test_a_failure_in_a_later_question_restores_the_thread_and_the_evidence(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [
            *one_good_question(),
            tool_calls(lookup("net_income", 2025), search("net sales", 2025)),
            RuntimeError(SECRET),
            answer_message(GOOD),
        ],
        tmp_path,
    )
    cid = answered(kit.ask()).conversation_id
    thread_before, evidence_before = kit.message_ids(cid), kit.evidence_ids(cid)
    assert evidence_before == [REV25] and len(thread_before) == 4

    error = failed(kit.ask("And net income?", conversation_id=cid), "MODEL_ERROR")

    assert error.conversation_id == cid
    assert [step.kind.value for step in error.steps] == ["figure_lookup", "search"]
    assert kit.message_ids(cid) == thread_before
    assert kit.evidence_ids(cid) == evidence_before
    conversation = kit.registry.get(cid)
    assert conversation is not None and conversation.active_run_id is None
    assert conversation.questions == 1
    # a follow-up sees the first turn only, and nothing of the failed question
    answered(kit.ask("Again?", conversation_id=cid))
    sent = " ".join(str(message.content) for message in kit.model.calls[-1].messages)
    assert "And net income?" not in sent and NETINC25 not in sent
    assert "What was revenue?" in sent and "Again?" in sent


def test_a_library_fault_is_rolled_back_with_its_faults(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [*one_good_question(), tool_calls(search("net sales", 2025)), answer_message(GOOD)],
        tmp_path,
        index=FakePassageIndex(),
    )
    cid = answered(kit.ask()).conversation_id
    thread_before = kit.message_ids(cid)

    error = failed(kit.ask("What drove it?", conversation_id=cid), "LIBRARY_FAULT")

    assert error.message == ERROR_MESSAGES["LIBRARY_FAULT"].format(year="FY2025")
    conversation = kit.registry.get(cid)
    assert conversation is not None and conversation.evidence.faults() == []
    assert kit.message_ids(cid) == thread_before and kit.evidence_ids(cid) == [REV25]
    line = kit.lines()[-1]
    assert (line["status"], line["error_code"]) == ("error", "LIBRARY_FAULT")
    assert len(line["faults"]) == 1 and "FY2025" in line["faults"][0]
    (call,) = line["tool_calls"]
    assert (call["status"], call["error_code"]) == ("failed", "LIBRARY_FAULT")
    # a later question is accepted, and it is answered when it does not meet the fault
    assert answered(kit.ask("And now?", conversation_id=cid)).conversation_id == cid


# UT-Q4 ---------------------------------------------------------------------------------


@pytest.mark.parametrize("earlier_question", [False, True])
def test_a_generator_closed_during_a_batch_cancels_the_question(
    library: SampleLibrary,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    earlier_question: bool,
) -> None:
    held = PausingStore(library.figures, "find", pause_on=2 if earlier_question else 1)
    batch = tool_calls(
        lookup("net_income", 2025, "a"), lookup("revenue", 2024, "b"), search("x", 2025, "c")
    )
    items = [*one_good_question(), batch] if earlier_question else [batch]
    kit = make_service(library, [*items, answer_message(OUTSIDE)], tmp_path, figures=held)
    cid = answered(kit.ask()).conversation_id if earlier_question else None
    thread_before = kit.message_ids(cid) if cid else []
    flags = release_when_stopped(monkeypatch, held)

    events = kit.start("And net income?", conversation_id=cid)
    first = next(events)
    assert isinstance(first, StepEvent) and first.step.kind is StepKind.FIGURE_LOOKUP
    assert held.entered.wait(timeout=10)
    events.close()

    # the stop flag was set before the stream was closed, so b and c never ran
    assert flags == [True] and held.calls == (2 if earlier_question else 1)
    conversation = kit.registry.get(first.conversation_id)
    assert conversation is not None and conversation.active_run_id is None
    assert kit.message_ids(first.conversation_id) == thread_before
    assert kit.evidence_ids(first.conversation_id) == ([REV25] if earlier_question else [])
    lines = kit.lines()
    line = lines[-1]
    assert len(lines) == (2 if earlier_question else 1)
    assert (line["status"], line["error_code"]) == ("cancelled", "CANCELLED")
    assert [call["call_id"] for call in line["tool_calls"]] == ["a"]
    assert line["budget_used"] == 1 and line["final_answer"] is None
    assert [step["kind"] for step in line["steps"]] == ["figure_lookup"]
    # nothing more is sent, and the conversation answers the next question
    assert list(events) == []
    again = answered(kit.ask(conversation_id=first.conversation_id))
    assert again.conversation_id == first.conversation_id
    assert len(kit.lines()) == len(lines) + 1


def test_a_generator_that_was_never_read_does_nothing(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(library, [], tmp_path)
    kit.start().close()
    assert kit.lines() == [] and kit.model.calls == []


# UT-Q5 ---------------------------------------------------------------------------------


def failing_service(code: str, library: SampleLibrary, tmp_path: Path) -> ServiceKit:
    if code == "MODEL_ERROR":
        return make_service(library, [RuntimeError(SECRET)], tmp_path)
    if code == "ANSWER_FORMAT_ERROR":
        twice = [text_message(f"not JSON {SECRET}"), text_message('{"scope": "answered"}')]
        return make_service(library, twice, tmp_path)
    if code == "LIBRARY_FAULT":
        items = [tool_calls(search("net sales", 2024))]
        return make_service(library, items, tmp_path, index=FakePassageIndex())
    if code == "TOOL_FAILURE":
        broken = FailingStore(library.figures, "find", sqlite3.OperationalError(SECRET))
        items = [tool_calls(lookup("revenue", 2025))]
        return make_service(library, items, tmp_path, figures=broken)
    return make_service(library, [], tmp_path)


@pytest.mark.parametrize(
    "code",
    ["MODEL_ERROR", "ANSWER_FORMAT_ERROR", "LIBRARY_FAULT", "TOOL_FAILURE", "INTERNAL_ERROR"],
)
def test_each_failure_gets_its_code_and_no_exception_text(
    code: str, library: SampleLibrary, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = failing_service(code, library, tmp_path)
    if code == "INTERNAL_ERROR":

        def defect(*_args: object) -> None:
            raise ValueError(SECRET)

        monkeypatch.setattr("reporttrace.agent.service.build_facts", defect)
    events = kit.ask()

    error = failed(events, code)
    expected = ERROR_MESSAGES[code]
    if code == "LIBRARY_FAULT":
        expected = expected.format(year="FY2024")
    assert error.message == expected
    # the user sees the fixed text only: nothing of the exception, no key, no path
    shown = " ".join([error.message, *(step.description for step in error.steps)])
    assert "secret detail" not in shown and TEST_KEY not in shown
    assert not any(word in shown for word in ("Traceback", "Error:", "C:\\", ".py"))
    (line,) = kit.lines()
    assert (line["status"], line["error_code"]) == ("error", code)
    assert line["final_answer"] is None and line["error"]
    # the text of the exception is in the log only, and the key is not in the log at all
    assert TEST_KEY not in str(line)
    if code in ("MODEL_ERROR", "TOOL_FAILURE", "INTERNAL_ERROR"):
        assert "secret detail ***" in line["error"]
    if code == "ANSWER_FORMAT_ERROR":
        assert line["second_attempt_reason"] == "invalid_answer"
        assert line["output_errors"][0].startswith("the answer is not valid JSON")
        assert line["output_errors"][1].startswith("answer: Field required")
        assert "secret detail" not in " ".join(line["output_errors"])
        assert kinds(events) == ["second_attempt"] and len(line["drafts"]) == 2
        assert line["model_calls"] == 2
    conversation = kit.registry.get(str(error.conversation_id))
    assert conversation is not None and conversation.active_run_id is None


# UT-Q6 ---------------------------------------------------------------------------------


@pytest.mark.parametrize("question", ["", "   \n\t ", "x" * 1001])
def test_an_empty_or_too_long_question_is_invalid(
    question: str, library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(library, [], tmp_path)
    (event,) = kit.ask(question, conversation_id="an-id-that-was-sent")
    assert isinstance(event, ErrorEvent) and event.code == "INVALID_QUESTION"
    assert event.message == "A question must have 1 to 1,000 characters."
    assert event.conversation_id == "an-id-that-was-sent" and event.steps == []
    (line,) = kit.lines()
    assert (line["status"], line["error_code"]) == ("error", "INVALID_QUESTION")
    assert line["question_length"] == len(question) and len(line["question"]) <= 1000
    assert line["conversation_id"] == "an-id-that-was-sent" and line["steps"] == []
    assert line["tool_calls"] == [] and line["model_calls"] == 0 and kit.model.calls == []


def test_a_question_of_1000_characters_is_valid_and_is_stripped(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(library, [answer_message(OUTSIDE)], tmp_path)
    answer = answered(kit.ask("  " + "x" * 1000 + "  "))
    assert answer.answer.scope == "outside_reports"
    assert kit.model.calls[0].messages[-1].content == "x" * 1000
    (invalid,) = kit.ask("", conversation_id=None)
    assert isinstance(invalid, ErrorEvent) and invalid.conversation_id is None
    assert kit.lines()[-1]["conversation_id"] == ""


# UT-Q7 ---------------------------------------------------------------------------------


def test_the_run_record_has_the_four_counts(library: SampleLibrary, tmp_path: Path) -> None:
    # an index whose texts differ from the library: every hit is recorded as an anomaly
    changed = FakePassageIndex([replace(p, text=p.text + " changed") for p in sample_passages()])
    kit = make_service(
        library,
        [
            tool_calls(
                lookup("revenue", 2025, "a"),
                lookup("revenue", 2025, "a2"),
                search("Total net sales increased", 2025, "b"),
                lookup("net_income", 2025, "c"),
                lookup("revenue", 2024, "d"),
            ),
            answer_message(BAD, tokens=(1000, 100)),
            answer_message(BAD, tokens=(1200, 80)),
        ],
        tmp_path,
        tool_call_limit=3,
        index=changed,
    )
    answer = answered(kit.ask("  What was revenue?  "))

    (line,) = kit.lines()
    assert line["log_version"] == 1 and line["model"] == "fake-model"
    assert (line["status"], line["error_code"], line["error"]) == ("answered", None, None)
    calls = {call["call_id"]: call for call in line["tool_calls"]}
    assert {key: (c["status"], c["error_code"], c["attempt"]) for key, c in calls.items()} == {
        "a": ("ok", None, 1),
        "a2": ("repeated", "REPEATED_CALL", 1),
        "b": ("ok", None, 1),
        "c": ("blocked", None, 1),
        "d": ("blocked", None, 1),
    }
    assert line["executed_tool_calls"] == 2 and line["repeated_tool_calls"] == 1
    assert line["blocked_tool_calls"] == 2 and line["budget_used"] == 3
    assert line["budget_used"] == line["executed_tool_calls"] + line["repeated_tool_calls"]
    assert calls["a"]["returned_ids"] == [REV25] and calls["a2"]["returned_ids"] == []
    assert calls["b"]["returned_ids"] and calls["c"]["returned_ids"] == []
    assert calls["a2"]["duration_ms"] == 0 and calls["c"]["duration_ms"] == 0
    assert calls["a"]["arguments"] == {"line_item": "revenue", "fiscal_year": 2025}
    assert calls["a"]["name"] == "find_financial_data" and calls["b"]["name"] == "search_report"
    # the check: one failure in each attempt, and one statement removed from what is shown
    assert line["failures_per_attempt"] == [1, 1] and line["removed_statement_count"] == 1
    assert line["second_attempt_used"] and line["second_attempt_reason"] == "check_failed"
    (removed,) = line["removed"]
    assert removed["text"] == UNSUPPORTED.text and removed["attempt"] == 2
    assert removed["part"] == "answer" and removed["reason"]
    assert len(line["check_results"]) == 2 and len(line["drafts"]) == 2
    assert line["output_errors"] == []
    assert line["limit_reached"] and answer.limit_reached
    # tokens of each model call and of the question
    assert line["model_calls"] == 3 and len(line["token_usage_per_call"]) == 3
    assert line["token_usage_total"] == {
        "input_tokens": 2200,
        "output_tokens": 180,
        "total_tokens": 2380,
    }
    # what the tools recorded during the question
    assert line["anomalies"] and line["faults"] == [] and not line["conversation_reset"]
    assert all("another text than the library" in text for text in line["anomalies"])
    # the question as it was sent, the steps, and the answer as it was shown
    assert line["question"] == "  What was revenue?  " and line["question_length"] == 21
    assert [step["kind"] for step in line["steps"]] == [step.kind.value for step in answer.steps]
    assert line["step_ms"] == [step.elapsed_ms for step in answer.steps]
    assert line["total_ms"] >= line["step_ms"][-1]
    assert [s["text"] for s in line["final_answer"]["sentences"]] == [SUPPORTED.text]
    assert line["conversation_id"] == answer.conversation_id
    assert line["selection"] == {"ticker": "AAPL", "fiscal_years": [2024, 2025]}


# UT-Q8 and UT-Q9 -----------------------------------------------------------------------


def test_every_request_has_its_own_run_and_exactly_one_line(
    library: SampleLibrary, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = PausingStore(library.figures, "find", pause_on=2)
    kit = make_service(
        library,
        [
            *one_good_question(),  # answered
            tool_calls(lookup("revenue", 2024)),  # held, then cancelled
            RuntimeError("down"),  # MODEL_ERROR
            text_message("no"),
            text_message("no"),  # ANSWER_FORMAT_ERROR
        ],
        tmp_path,
        figures=held,
    )
    cid = answered(kit.ask()).conversation_id
    before = kit.message_ids(cid)

    # INVALID_QUESTION touches no conversation, also with another selection or an unknown ID
    for sent in (cid, "unknown-id", None):
        (invalid,) = kit.ask("", selection=ONE_YEAR, conversation_id=sent)
        assert isinstance(invalid, ErrorEvent) and invalid.conversation_id == sent
    conversation = kit.registry.get(cid)
    assert conversation is not None and not conversation.closed
    assert conversation.selection == BOTH_YEARS and kit.message_ids(cid) == before

    # CONVERSATION_BUSY releases nothing: the running question keeps the conversation
    running = kit.start("And FY2024?", conversation_id=cid)
    assert isinstance(next(running), StepEvent) and held.entered.wait(timeout=10)
    holder = conversation.active_run_id
    during = kit.message_ids(cid)
    assert during[: len(before)] == before
    for _ in range(2):
        (busy,) = kit.ask("Too early", conversation_id=cid)
        assert isinstance(busy, ErrorEvent) and busy.code == "CONVERSATION_BUSY"
        assert busy.conversation_id == cid and busy.steps == []
        assert busy.message == ERROR_MESSAGES["CONVERSATION_BUSY"]
    assert conversation.active_run_id == holder and holder is not None
    assert kit.message_ids(cid) == during and not conversation.closed

    release_when_stopped(monkeypatch, held)
    running.close()  # cancelled
    assert conversation.active_run_id is None

    failed(kit.ask(conversation_id=cid), "MODEL_ERROR")
    failed(kit.ask(conversation_id=cid), "ANSWER_FORMAT_ERROR")

    lines = kit.lines()
    assert [(line["status"], line["error_code"]) for line in lines] == [
        ("answered", None),
        ("error", "INVALID_QUESTION"),
        ("error", "INVALID_QUESTION"),
        ("error", "INVALID_QUESTION"),
        ("error", "CONVERSATION_BUSY"),
        ("error", "CONVERSATION_BUSY"),
        ("cancelled", "CANCELLED"),
        ("error", "MODEL_ERROR"),
        ("error", "ANSWER_FORMAT_ERROR"),
    ]
    assert len({line["run_id"] for line in lines}) == 9
    for line in lines:
        assert len(line["run_id"]) == 32 and line["started_at"] <= line["finished_at"]
        assert line["started_at"].endswith("+00:00") and line["total_ms"] >= 0
        assert line["question_length"] == len(line["question"])
    # the run that held the conversation is the cancelled one, not a refused one
    assert lines[6]["run_id"] == holder
    # a refused request holds what was sent and nothing else
    assert [line["conversation_id"] for line in lines[1:6]] == [cid, "unknown-id", "", cid, cid]
    assert all(line["steps"] == [] and line["tool_calls"] == [] for line in lines[1:6])
    assert all(line["model_calls"] == 0 and line["budget_used"] == 0 for line in lines[1:6])
    assert lines[1]["selection"] == {"ticker": "AAPL", "fiscal_years": [2025]}
    assert lines[4]["question"] == "Too early"
    # after all of this the conversation still holds its first turn only
    assert kit.message_ids(cid) == before and conversation.questions == 1


# UT-Q10 --------------------------------------------------------------------------------


def test_at_the_final_event_the_line_is_written_and_the_conversation_is_free(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(library, [*one_good_question(), RuntimeError("down")], tmp_path)

    events = kit.start()
    seen: list[QuestionEvent] = []
    for event in events:
        seen.append(event)
        if isinstance(event, AnswerEvent):
            break
    answer = answered(seen)
    # the generator is still open here: nothing depends on reading on
    conversation = kit.registry.get(answer.conversation_id)
    assert conversation is not None and conversation.active_run_id is None
    assert [line["status"] for line in kit.lines()] == ["answered"]
    assert conversation.questions == 1
    assert kit.message_ids(answer.conversation_id)[-1] == f"ans-{kit.lines()[0]['run_id']}"
    events.close()
    assert [line["status"] for line in kit.lines()] == ["answered"]

    # a request that ended with an error is not logged again as cancelled
    failing = kit.start(conversation_id=answer.conversation_id)
    error = next(failing)
    assert isinstance(error, ErrorEvent) and error.code == "MODEL_ERROR"
    assert conversation.active_run_id is None and len(kit.lines()) == 2
    failing.close()
    assert [(line["status"], line["error_code"]) for line in kit.lines()] == [
        ("answered", None),
        ("error", "MODEL_ERROR"),
    ]
    assert list(failing) == []


# UT-Q11 --------------------------------------------------------------------------------


def test_a_roll_back_that_fails_deletes_the_conversation(
    library: SampleLibrary, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = make_service(
        library, [*one_good_question(), RuntimeError("down"), *one_good_question()], tmp_path
    )
    cid = answered(kit.ask()).conversation_id
    conversation = kit.registry.get(cid)
    assert conversation is not None

    def broken(self: QuestionService, run: QuestionRun) -> None:
        raise RuntimeError(SECRET)

    with monkeypatch.context() as patch:
        patch.setattr(QuestionService, "_roll_back", broken)
        error = failed(kit.ask(conversation_id=cid), "MODEL_ERROR")

    # the error that started the roll-back is shown, and the conversation is gone
    assert error.conversation_id == cid and error.message == ERROR_MESSAGES["MODEL_ERROR"]
    assert kit.registry.get(cid) is None and conversation.closed
    assert conversation.active_run_id is None and kit.thread_of(conversation.thread_id) == []
    line = kit.lines()[-1]
    assert line["conversation_reset"] is True and line["error_code"] == "MODEL_ERROR"
    assert TEST_KEY not in str(line)

    # the same ID now starts a new, empty conversation
    again = answered(kit.ask(conversation_id=cid))
    assert again.conversation_id != cid
    assert [message.type for message in kit.model.calls[-2].messages] == ["system", "human"]
    assert not kit.lines()[-1]["conversation_reset"]


def test_a_cleaning_that_fails_still_shows_the_checked_answer(
    library: SampleLibrary, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = make_service(library, [*one_good_question(), *one_good_question()], tmp_path)

    def broken(self: QuestionService, run: QuestionRun, checked: object) -> None:
        raise RuntimeError(SECRET)

    with monkeypatch.context() as patch:
        patch.setattr(QuestionService, "_clean_thread", broken)
        answer = answered(kit.ask())

    assert [sentence.text for sentence in answer.answer.sentences] == [SUPPORTED.text]
    (line,) = kit.lines()
    assert (line["status"], line["conversation_reset"]) == ("answered", True)
    assert line["final_answer"] is not None
    # the conversation was closed, and it was deleted when the question released it
    assert kit.registry.get(answer.conversation_id) is None
    again = answered(kit.ask(conversation_id=answer.conversation_id))
    assert again.conversation_id != answer.conversation_id


# UT-Q12 --------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["clear", "selection"])
def test_a_conversation_closed_while_its_question_runs(
    how: str, library: SampleLibrary, tmp_path: Path
) -> None:
    held = PausingStore(library.figures, "find", pause_on=1)
    kit = make_service(
        library,
        [
            tool_calls(lookup("revenue", 2025, "a"), lookup("revenue", 2024, "b")),
            answer_message(OUTSIDE),
        ],
        tmp_path,
        figures=held,
    )
    running = kit.start()
    first = next(running)
    assert isinstance(first, StepEvent) and held.entered.wait(timeout=10)
    cid = first.conversation_id
    conversation = kit.registry.get(cid)
    assert conversation is not None

    if how == "clear":
        kit.service.clear(cid)
    else:
        other = answered(kit.ask("Another selection", selection=ONE_YEAR, conversation_id=cid))
        assert other.conversation_id != cid and other.selection == ONE_YEAR
    # unknown at once, but still held by its question
    assert kit.registry.get(cid) is None and conversation.closed
    assert conversation.active_run_id is not None

    held.release.set()
    rest = list(running)

    # never an answer, and no further tool ran
    error = failed([first, *rest], "CONVERSATION_CLOSED")
    assert error.message == ERROR_MESSAGES["CONVERSATION_CLOSED"]
    assert error.conversation_id == cid and held.calls == 1
    assert conversation.active_run_id is None
    assert kit.thread_of(conversation.thread_id) == []
    assert conversation.evidence.figures() == []
    line = [line for line in kit.lines() if line["conversation_id"] == cid][-1]
    assert (line["status"], line["error_code"]) == ("cancelled", "CONVERSATION_CLOSED")
    assert line["final_answer"] is None and not line["conversation_reset"]
    assert len(kit.lines()) == (1 if how == "clear" else 2)


# UT-Q13 --------------------------------------------------------------------------------


def test_a_defect_in_another_middleware_is_an_internal_error(
    library: SampleLibrary, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def defect(self: object, request: object, handler: object) -> None:
        raise ValueError(SECRET)

    monkeypatch.setattr(ContextWindowMiddleware, "wrap_model_call", defect)
    kit = make_service(library, [answer_message(GOOD)], tmp_path)
    error = failed(kit.ask(), "INTERNAL_ERROR")
    assert error.message == ERROR_MESSAGES["INTERNAL_ERROR"] and kit.model.calls == []
    (line,) = kit.lines()
    assert line["error_code"] == "INTERNAL_ERROR" and line["error"].startswith("ValueError:")
    assert TEST_KEY not in str(line)


def test_a_model_that_never_answers_ends_with_the_recursion_guard(
    library: SampleLibrary, tmp_path: Path
) -> None:
    """Every call is blocked and the model keeps calling: the recursion limit ends it."""
    forever = [tool_calls(lookup("revenue", 2025)) for _ in range(120)]
    kit = make_service(library, forever, tmp_path, tool_call_limit=0)
    error = failed(kit.ask(), "INTERNAL_ERROR")
    assert [step.kind.value for step in error.steps] == ["limit_reached"]
    (line,) = kit.lines()
    assert line["error"].startswith("GraphRecursionError")
    assert line["budget_used"] == 0 and line["executed_tool_calls"] == 0
    assert line["model_calls"] >= 20
    assert abs(line["blocked_tool_calls"] - line["model_calls"]) <= 1
    assert not kit.model.overrun


def test_the_facts_block_follows_the_budget_of_each_attempt(
    library: SampleLibrary, tmp_path: Path
) -> None:
    kit = make_service(
        library,
        [tool_calls(lookup("revenue", 2025)), answer_message(BAD), answer_message(GOOD)],
        tmp_path,
        tool_call_limit=1,
    )
    answered(kit.ask())
    first, second, third = (str(call.messages[0].content) for call in kit.model.calls)
    assert first.startswith(prompts.SYSTEM_PROMPT) and second.startswith(prompts.SYSTEM_PROMPT)
    assert "Tool calls you may make now: 1." in first
    assert "Sample Company Inc. (AAPL)" in first
    # the one call was made: the next request of the same attempt says so (BR-U3-99). No call
    # was blocked, so the tools stay bound and the limit is not reached (BR-U3-9, BR-U3-10)
    assert "Tool calls you may make now: none" in second and first != second
    assert kit.model.calls[1].tools != [] and kit.last()["limit_reached"] is False
    assert "Tool calls you may make now: none" in third
    # the second attempt has no call left: no tools are bound, and the retry message says so
    last = kit.model.calls[2]
    assert last.tools == [] and isinstance(last.messages[-1], HumanMessage)
    assert "You cannot make any more tool calls" in str(last.messages[-1].content)
    assert AgentAnswer.model_validate_json(kit.lines()[0]["drafts"][1]) == GOOD
