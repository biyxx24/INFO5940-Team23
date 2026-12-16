"""The run log (UT-L1 to UT-L5)."""

from __future__ import annotations

import json
import logging
import threading
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from reporttrace.agent.run_log import RunLogWriter, encode, scrub
from reporttrace.domain import (
    AnswerSentence,
    CheckedAnswer,
    CheckFailure,
    CheckResult,
    RemovedItem,
    RunRecord,
    Selection,
    Step,
    StepKind,
    TokenUsage,
    ToolCallRecord,
)
from tests.conftest import TEST_KEY

BASE_URL = "https://api.example.test"
SEC = "ReportTrace tests test@example.test"
SELECTION = Selection("AAPL", [2024, 2025])


def record(started_at: str = "2026-12-15T23:59:59+00:00", **changes: Any) -> RunRecord:
    values: dict[str, Any] = {
        "started_at": started_at,
        "question": "What was revenue?",
        "selection": SELECTION,
        "conversation_id": "c" * 32,
    }
    values.update(changes)
    return RunRecord(**values)


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# UT-L1 ---------------------------------------------------------------------------------


def test_one_line_for_each_question_in_the_file_of_its_utc_day(tmp_path: Path) -> None:
    writer = RunLogWriter(tmp_path / "logs")
    assert writer.path_for(date(2026, 12, 15)) == tmp_path / "logs" / "runs-2026-12-15.jsonl"

    writer.write(record("2026-12-15T23:59:59+00:00", question="first"))
    writer.write(record("2026-12-15T10:00:00+00:00", question="second"))
    # 01:30 at UTC+2 is still the day before in UTC
    writer.write(record("2026-12-16T01:30:00+02:00", question="third"))
    writer.write(record("2026-12-16T00:00:01+00:00", question="fourth"))

    day_one = lines(tmp_path / "logs" / "runs-2026-12-15.jsonl")
    day_two = lines(tmp_path / "logs" / "runs-2026-12-16.jsonl")
    assert [line["question"] for line in day_one] == ["first", "second", "third"]
    assert [line["question"] for line in day_two] == ["fourth"]
    assert sorted(path.name for path in (tmp_path / "logs").iterdir()) == [
        "runs-2026-12-15.jsonl",
        "runs-2026-12-16.jsonl",
    ]


def test_a_start_time_that_cannot_be_read_gives_the_file_of_today(tmp_path: Path) -> None:
    writer = RunLogWriter(tmp_path)
    writer.write(record("not a time"))
    today = datetime.now(UTC).date()
    assert len(lines(writer.path_for(today))) == 1


# UT-L2 ---------------------------------------------------------------------------------


def test_encoding_reads_back_with_json(tmp_path: Path) -> None:
    answer = CheckedAnswer(
        sentences=[
            AnswerSentence("Revenue was $414.5 billion — up 6%.", ["AAPL-FIG-REV"], "revenue")
        ],
        figures=[],
        quotes=[],
        comparison=[],
        gaps=[],
        notes=["a note"],
        scope="answered",
        suggestions=[],
    )
    full = record(
        steps=[
            Step(1, StepKind.FIGURE_LOOKUP, "Retrieving reported revenue for FY2025.", 2025, 12)
        ],
        tool_calls=[
            ToolCallRecord(
                "calculate",
                {
                    "operands": [Decimal("414530000000"), Decimal("0.10")],
                    "by_year": {2024: "a", 2025: "b"},
                    "day": date(2025, 9, 27),
                    "kind": StepKind.CALCULATION,
                    "pair": (1, 2),
                },
                ["CALC-001"],
                None,
            )
        ],
        check_results=[CheckResult([CheckFailure("answer", 0, "unsupported_number", "t", "x")])],
        removed=[RemovedItem("answer", "removed text", "unsupported_number", 2)],
        final_answer=answer,
        token_usage_per_call=[TokenUsage(10, 5, 15)],
        token_usage_total=TokenUsage(10, 5, 15),
    )
    writer = RunLogWriter(tmp_path)
    writer.write(full)

    (line,) = lines(writer.path_for(date(2026, 12, 15)))
    assert line["selection"] == {"ticker": "AAPL", "fiscal_years": [2024, 2025]}
    assert line["steps"][0] == {
        "index": 1,
        "kind": "figure_lookup",
        "description": "Retrieving reported revenue for FY2025.",
        "fiscal_year": 2025,
        "elapsed_ms": 12,
    }
    arguments = line["tool_calls"][0]["arguments"]
    assert arguments == {
        "operands": ["414530000000", "0.10"],
        "by_year": {"2024": "a", "2025": "b"},
        "day": "2025-09-27",
        "kind": "calculation",
        "pair": [1, 2],
    }
    assert line["check_results"][0]["failures"][0]["reason"] == "unsupported_number"
    assert line["removed"][0] == {
        "part": "answer",
        "text": "removed text",
        "reason": "unsupported_number",
        "attempt": 2,
    }
    assert line["final_answer"]["sentences"][0]["text"] == "Revenue was $414.5 billion — up 6%."
    assert line["token_usage_total"] == {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}
    assert line["final_answer"]["notes"] == ["a note"] and line["error"] is None
    # UTF-8 text is written as it is, on one line
    raw = writer.path_for(date(2026, 12, 15)).read_bytes()
    assert "—".encode() in raw and raw.count(b"\n") == 1


def test_encode_handles_every_kind_of_value() -> None:
    moment = datetime(2026, 12, 15, 22, 0, tzinfo=UTC)
    assert encode(moment) == "2026-12-15T22:00:00+00:00"
    assert encode({StepKind.SEARCH: {3}, 1.5: None, True: Decimal("1E+2")}) == {
        "search": [3],
        "1.5": None,
        "True": "1E+2",
    }
    assert encode(TokenUsage(1, 2, 3)) == {"input_tokens": 1, "output_tokens": 2, "total_tokens": 3}
    assert encode(Path("a")) == "a" and encode(b"x") == "b'x'"


# UT-L3 ---------------------------------------------------------------------------------


def test_secrets_are_replaced_in_every_string(tmp_path: Path) -> None:
    writer = RunLogWriter(tmp_path, secrets=[TEST_KEY, BASE_URL, SEC, "", "   "])
    leaking = record(
        question=f"my key is {TEST_KEY}",
        error=f"APIConnectionError at {BASE_URL}/v1/chat: Authorization: Bearer abc.DEF-123",
        drafts=[f"User-Agent {SEC}", "header Bearer zzz999 was sent"],
        tool_calls=[
            ToolCallRecord("search_report", {TEST_KEY: f"{BASE_URL}?x=1", "q": [SEC]}, [], SEC)
        ],
        steps=[Step(1, StepKind.SEARCH, f"Searching for {TEST_KEY}.", None, 0)],
    )
    writer.write(leaking)

    text = writer.path_for(date(2026, 12, 15)).read_text(encoding="utf-8")
    for secret in (TEST_KEY, BASE_URL, "example.test", "abc.DEF-123", "zzz999"):
        assert secret not in text
    (line,) = lines(writer.path_for(date(2026, 12, 15)))
    assert line["question"] == "my key is ***"
    assert line["error"] == "APIConnectionError at ***/v1/chat: Authorization: ***"
    assert line["drafts"] == ["User-Agent ***", "header Bearer *** was sent"]
    assert line["tool_calls"][0]["arguments"] == {"***": "***?x=1", "q": ["***"]}
    assert line["tool_calls"][0]["error"] == "***" and line["steps"][0]["description"] == (
        "Searching for ***."
    )


def test_scrub_without_secrets_still_masks_credentials() -> None:
    assert scrub("authorization=Basic dXNlcjpwYXNz ok") == "authorization=*** ok"
    assert scrub('{"Authorization": "sk-live-1234"}') == '{"Authorization": "***"}'
    assert scrub("nothing to hide", ["", "x" * 40]) == "nothing to hide"
    # an empty secret never puts the mask between all characters
    assert RunLogWriter(Path("unused"), secrets=[""]).scrub("abc") == "abc"
    # a secret inside a longer secret: the longer one is replaced whole
    assert RunLogWriter(Path("unused"), secrets=["key", "key-long"]).scrub("a key-long b") == (
        "a *** b"
    )


# UT-L4 ---------------------------------------------------------------------------------


def test_a_failed_write_raises_nothing(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    blocker = tmp_path / "logs"
    blocker.write_text("this is a file, not a folder", encoding="utf-8")
    writer = RunLogWriter(blocker, secrets=[TEST_KEY])

    with caplog.at_level(logging.ERROR):
        writer.write(record(question=f"key {TEST_KEY}"))

    assert "could not be written" in caplog.text and TEST_KEY not in caplog.text
    assert blocker.read_text(encoding="utf-8") == "this is a file, not a folder"


def test_a_record_that_cannot_be_encoded_raises_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    class Odd:
        def __str__(self) -> str:
            raise RuntimeError(f"cannot show {TEST_KEY}")

    writer = RunLogWriter(tmp_path)
    with caplog.at_level(logging.ERROR):
        writer.write(record(tool_calls=[ToolCallRecord("x", {"odd": Odd()}, [], None)]))
    assert "RuntimeError" in caplog.text and TEST_KEY not in caplog.text
    assert list(tmp_path.iterdir()) == []


# UT-L5 ---------------------------------------------------------------------------------


def test_two_threads_write_whole_lines(tmp_path: Path) -> None:
    writer = RunLogWriter(tmp_path)
    start = threading.Barrier(2)

    def work(name: str) -> None:
        start.wait(timeout=5)
        for number in range(100):
            writer.write(record(question=f"{name}-{number} " + "x" * 2000))

    threads = [threading.Thread(target=work, args=(name,)) for name in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    written = lines(writer.path_for(date(2026, 12, 15)))
    assert len(written) == 200
    questions = [line["question"].split(" ")[0] for line in written]
    assert sorted(questions) == sorted(f"{name}-{n}" for name in "ab" for n in range(100))
    assert all(len(line["question"]) > 2000 for line in written)
