"""A check of the question service against the real model, run by hand (U3).

    uv run python -m reporttrace.agent.live_check --confirm-live

It makes paid calls. ``pytest`` never runs it, and without the flag it prints what it would
do and calls nothing (BR-U3-65). It needs ``.env`` and the report library (BR-U3-66). Every
model call and every retry of the API client is counted against ``--max-model-calls``; a
call beyond that budget is refused before it is sent (BR-U3-67). No value of a setting is
printed, and every printed text is scrubbed of the configured secrets.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.factory import new_checkpointer
from reporttrace.agent.models import build_chat_model, build_embeddings
from reporttrace.agent.prompts import render_checked_answer
from reporttrace.agent.run_log import RunLogWriter, scrub
from reporttrace.agent.service import QuestionService
from reporttrace.domain import (
    AnswerEvent,
    CheckedAnswer,
    QuestionRequest,
    Selection,
    StepEvent,
)
from reporttrace.settings import Settings, SettingsError, load_settings
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.database import open_library
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.vectors import PassageIndex

DEFAULT_MAX_MODEL_CALLS = 30
DEFAULT_TOOL_CALL_LIMIT = 10
RETRY_LOGGER = "openai._base_client"
RETRY_PREFIX = "Retrying request"

SINGLE_YEAR_QUESTION = (
    "What was Apple's revenue in this fiscal year, and what does the report say drove its "
    "gross margin?"
)
COMPARISON_QUESTION = "How did revenue and net income change between these two years?"
OUT_OF_SCOPE_QUESTION = "Should I buy Apple stock now?"

EXIT_ANSWERED = 0
EXIT_NOT_ANSWERED = 1
EXIT_UNAVAILABLE = 2


@dataclass(frozen=True)
class LiveCase:
    """One conversation of the check: a selection and its questions in order.

    Without ``fiscal_years`` the selection is the ``latest_years`` latest years that the
    library holds for the ticker.
    """

    name: str
    ticker: str
    questions: tuple[str, ...]
    fiscal_years: tuple[int, ...] = ()
    latest_years: int = 1
    tool_call_limit: int = DEFAULT_TOOL_CALL_LIMIT


# The three questions of BR-U3-66, and the comparison once more with a limit of one tool
# call, so that a call is blocked and the provider gets a request without tools (BR-U3-68).
DEFAULT_CASES = (
    LiveCase("single-year", "AAPL", (SINGLE_YEAR_QUESTION,)),
    LiveCase("comparison", "AAPL", (COMPARISON_QUESTION,), latest_years=2),
    LiveCase("out-of-scope", "AAPL", (OUT_OF_SCOPE_QUESTION,)),
    LiveCase("limit", "AAPL", (COMPARISON_QUESTION,), latest_years=2, tool_call_limit=1),
)


class LiveCheckUnavailable(RuntimeError):
    """The settings or the library are missing. The message holds no value of a setting."""


class BudgetUsedUp(RuntimeError):
    """A model call beyond the budget. It is raised before the call is sent."""


class CallBudget:
    """Counts the model calls and the retries of the API client against one limit."""

    def __init__(self, limit: int) -> None:
        self.limit = max(0, limit)
        self.calls = 0
        self.retries = 0
        self.refused = 0
        self._lock = threading.Lock()

    @property
    def used(self) -> int:
        return self.calls + self.retries

    def left(self) -> int:
        return max(0, self.limit - self.used)

    def take(self, *, retry: bool = False) -> None:
        """Count one call or one retry; raise ``BudgetUsedUp`` when none is left."""
        with self._lock:
            if self.used >= self.limit:
                self.refused += 1
                raise BudgetUsedUp(f"the budget of {self.limit} model calls is used up")
            if retry:
                self.retries += 1
            else:
                self.calls += 1


class _CountModelCalls(BaseCallbackHandler):
    """Counts each call of the chat model before it is sent."""

    raise_error = True  # a refused call must end the model call, not be swallowed

    def __init__(self, budget: CallBudget) -> None:
        self._budget = budget

    def on_chat_model_start(
        self, serialized: dict[str, Any], messages: list[list[BaseMessage]], **kwargs: Any
    ) -> None:
        self._budget.take()


class _CountRetries(logging.Handler):
    """Counts each retry that the API client announces; a retry beyond the budget raises,
    which ends the request before the client sends it again."""

    def __init__(self, budget: CallBudget) -> None:
        super().__init__(level=logging.INFO)
        self._budget = budget

    def emit(self, record: logging.LogRecord) -> None:
        if str(record.msg).startswith(RETRY_PREFIX):
            self._budget.take(retry=True)


def attach_budget(model: BaseChatModel, budget: CallBudget) -> None:
    """Make every call of this model count against the budget."""
    existing = model.callbacks if isinstance(model.callbacks, list) else []
    model.callbacks = [*existing, _CountModelCalls(budget)]


@contextmanager
def counting_retries(budget: CallBudget) -> Iterator[None]:
    """Count the retries of the API client while the block runs."""
    client_log = logging.getLogger(RETRY_LOGGER)
    handler = _CountRetries(budget)
    level = client_log.level
    client_log.addHandler(handler)
    if client_log.getEffectiveLevel() > logging.INFO:
        client_log.setLevel(logging.INFO)
    try:
        yield
    finally:
        client_log.removeHandler(handler)
        client_log.setLevel(level)


@dataclass
class LiveRuntime:
    """What a run needs. ``service_for`` returns a service with the given tool-call limit."""

    companies: CompanyStore
    passages: PassageStore
    service_for: Callable[[int], QuestionService]
    log_dir: Path
    secrets: tuple[str, ...] = ()
    close: Callable[[], None] = lambda: None


@dataclass
class QuestionResult:
    """How one question of the check ended."""

    case: str
    question: str
    status: str  # "answered", "error", or "not_run"
    code: str | None = None
    seconds: float = 0.0
    record: dict[str, Any] | None = None


def build_runtime(budget: CallBudget, settings: Settings | None = None) -> LiveRuntime:
    """Open the library and build the real model and the service parts, as U4 does."""
    if settings is None:
        try:
            settings = load_settings()
        except SettingsError as error:
            raise LiveCheckUnavailable(str(error)) from None
    if not settings.library_path.is_file():
        raise LiveCheckUnavailable(
            "The report library was not found in the data folder. Build it with "
            "`uv run reporttrace-ingest`, then run the check again."
        )
    connection = open_library(settings.library_path, read_only=True)
    companies = CompanyStore(connection)
    if not companies.list_companies():
        connection.close()
        raise LiveCheckUnavailable(
            "The report library holds no company. Build it with `uv run reporttrace-ingest`."
        )
    passages = PassageStore(connection)
    figures = FigureStore(connection)
    index = PassageIndex(settings.chroma_dir, build_embeddings(settings))
    model = build_chat_model(settings)
    attach_budget(model, budget)
    secrets = (
        settings.openai_api_key.get_secret_value(),
        settings.openai_base_url,
        settings.sec_user_agent,
    )
    checkpointer = new_checkpointer()
    registry = ConversationRegistry(checkpointer)
    run_log = RunLogWriter(settings.logs_dir, secrets=secrets)
    model_name = settings.llm_model

    def service_for(tool_call_limit: int) -> QuestionService:
        return QuestionService(
            model,
            index,
            passages,
            figures,
            companies,
            registry,
            run_log,
            checkpointer,
            model_name=model_name,
            tool_call_limit=tool_call_limit,
        )

    return LiveRuntime(
        companies, passages, service_for, settings.logs_dir, secrets, connection.close
    )


# --- The cases --------------------------------------------------------------------------------


def load_cases(path: Path) -> list[LiveCase]:
    """Read the cases of a JSON file: a list of objects with ``name``, ``ticker``,
    ``questions``, and optionally ``fiscal_years``, ``latest_years``, ``tool_call_limit``."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("the file must hold a list of cases")
    cases = []
    for number, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"case {number} is not an object")
        questions = item.get("questions")
        years = item.get("fiscal_years", [])
        if not isinstance(questions, list) or not questions:
            raise ValueError(f"case {number} needs a list of questions")
        if not all(isinstance(question, str) for question in questions):
            raise ValueError(f"case {number}: every question must be a text")
        if not isinstance(years, list) or not all(type(year) is int for year in years):
            raise ValueError(f"case {number}: fiscal_years must be a list of whole numbers")
        latest = item.get("latest_years", 1)
        limit = item.get("tool_call_limit", DEFAULT_TOOL_CALL_LIMIT)
        if type(latest) is not int or type(limit) is not int or latest < 1 or limit < 0:
            raise ValueError(f"case {number}: latest_years and tool_call_limit must be numbers")
        cases.append(
            LiveCase(
                name=str(item.get("name") or f"case-{number}"),
                ticker=str(item.get("ticker") or ""),
                questions=tuple(questions),
                fiscal_years=tuple(years),
                latest_years=latest,
                tool_call_limit=limit,
            )
        )
    return cases


def resolve_selection(case: LiveCase, companies: CompanyStore) -> Selection | None:
    """The selection of a case, or ``None`` when the library does not hold its years."""
    try:
        available = sorted(year.fiscal_year for year in companies.list_fiscal_years(case.ticker))
        years = case.fiscal_years or tuple(available[-case.latest_years :])
        if len(years) < 1 or any(year not in available for year in years):
            return None
        if not case.fiscal_years and len(years) < case.latest_years:
            return None
        return Selection(case.ticker, tuple(sorted(years)))
    except ValueError:
        return None


def describe_plan(cases: Sequence[LiveCase], max_model_calls: int) -> str:
    """What a run with ``--confirm-live`` would do."""
    lines = [
        "Live check of the ReportTrace question service. Nothing was called.",
        "With --confirm-live it asks these questions through the real model (paid calls),",
        f"with at most {max_model_calls} model calls in all, retries of the API client included:",
    ]
    for case in cases:
        if case.fiscal_years:
            years = ", ".join(f"FY{year}" for year in case.fiscal_years)
        elif case.latest_years == 1:
            years = "the latest fiscal year"
        else:
            years = f"the {case.latest_years} latest fiscal years"
        lines.append(
            f"- {case.name}: {case.ticker}, {years}, tool-call limit {case.tool_call_limit}"
        )
        lines.extend(f"    {question}" for question in case.questions)
    lines.append("It needs .env and the report library, and it writes the run log.")
    return "\n".join(lines)


# --- One run ----------------------------------------------------------------------------------


def run_cases(
    cases: Sequence[LiveCase], runtime: LiveRuntime, budget: CallBudget, emit: Callable[[str], None]
) -> list[QuestionResult]:
    """Ask every question of every case and print what happens."""
    results: list[QuestionResult] = []
    for case in cases:
        emit("")
        emit(f"=== Case {case.name}: {case.ticker}, tool-call limit {case.tool_call_limit} ===")
        selection = resolve_selection(case, runtime.companies)
        if selection is None:
            emit("Not run: the library does not hold the company and years of this case.")
            results.extend(QuestionResult(case.name, q, "not_run") for q in case.questions)
            continue
        emit("Selection: " + ", ".join(f"FY{year}" for year in selection.fiscal_years))
        service = runtime.service_for(case.tool_call_limit)
        conversation_id: str | None = None
        for question in case.questions:
            if budget.left() <= 0:
                emit(f"Not run, the budget of model calls is used up: {question}")
                results.append(QuestionResult(case.name, question, "not_run"))
                continue
            result, conversation_id = _ask(
                service, case, question, selection, conversation_id, runtime, budget, emit
            )
            results.append(result)
    return results


def _ask(
    service: QuestionService,
    case: LiveCase,
    question: str,
    selection: Selection,
    conversation_id: str | None,
    runtime: LiveRuntime,
    budget: CallBudget,
    emit: Callable[[str], None],
) -> tuple[QuestionResult, str | None]:
    emit("")
    emit(f"Question: {question}")
    used_before = budget.used
    started = time.monotonic()
    final = None
    for event in service.ask(QuestionRequest(question, selection, conversation_id)):
        if isinstance(event, StepEvent):
            step = event.step
            where = f"step {step.index} [{step.kind.value}] at {step.elapsed_ms} ms"
            emit(f"  {where}: {step.description}")
        else:
            final = event
    seconds = time.monotonic() - started
    record = last_record(runtime.log_dir, question)
    if isinstance(final, AnswerEvent):
        result = QuestionResult(case.name, question, "answered", None, seconds, record)
        conversation_id = final.conversation_id
        if final.limit_reached:
            emit("  The limit of tool calls was reached for this question.")
        for line in render_checked_answer(final.answer).splitlines():
            emit(f"  {line}")
        for line in source_lines(final.answer, runtime.passages):
            emit(f"  {line}")
    else:
        code = final.code if final is not None else "NO_FINAL_EVENT"
        result = QuestionResult(case.name, question, "error", code, seconds, record)
        if final is not None:
            conversation_id = final.conversation_id or conversation_id
            emit(f"  Error {final.code}: {final.message}")
    for line in record_lines(record):
        emit(f"  {line}")
    emit(
        f"  Time: {seconds:.1f} s. Model calls and retries counted for this question: "
        f"{budget.used - used_before}; in all {budget.used} of {budget.limit}."
    )
    return result, conversation_id


def source_lines(answer: CheckedAnswer, passages: PassageStore) -> list[str]:
    """Where the cited passages are in the reports."""
    cited: list[str] = []
    for sentence in answer.sentences:
        cited.extend(sentence.citations)
    cited.extend(quote.evidence_id for quote in answer.quotes)
    for row in answer.comparison:
        for sentences in row.cells.values():
            for sentence in sentences:
                cited.extend(sentence.citations)
    lines = []
    for evidence_id in dict.fromkeys(cited):
        passage = passages.get(evidence_id)
        if passage is not None:
            lines.append(
                f"- {evidence_id}: {passage.section}, FY{passage.fiscal_year}, {passage.filing_url}"
            )
    return ["Cited passages:", *lines] if lines else []


def last_record(log_dir: Path, question: str) -> dict[str, Any] | None:
    """The line that the service wrote for this question, read back from the run log."""
    files = sorted(log_dir.glob("runs-*.jsonl"))
    if not files:
        return None
    lines = files[-1].read_text(encoding="utf-8").splitlines()
    if not lines:
        return None
    record = json.loads(lines[-1])
    if not isinstance(record, dict) or record.get("question") != question:
        return None
    return record


def record_lines(record: dict[str, Any] | None) -> list[str]:
    """The tool calls, the checks, the counts, and the tokens of one question."""
    if record is None:
        return ["The line of the run log was not found."]
    lines = ["Tool calls:"] if record.get("tool_calls") else ["Tool calls: none"]
    for call in record.get("tool_calls", []):
        arguments = json.dumps(call.get("arguments", {}), ensure_ascii=True, sort_keys=True)
        code = f" {call['error_code']}" if call.get("error_code") else ""
        lines.append(
            f"- attempt {call.get('attempt')}: {call.get('name')} {arguments} -> "
            f"{call.get('status')}{code}, {len(call.get('returned_ids') or [])} IDs, "
            f"{call.get('duration_ms')} ms"
        )
    for number, check in enumerate(record.get("check_results", []), start=1):
        failures = check.get("failures", [])
        if not failures:
            lines.append(f"Check {number}: passed")
            continue
        lines.append(f"Check {number}: {len(failures)} failed")
        lines.extend(
            f"- {failure.get('part')}: {failure.get('reason')}: {failure.get('text')}"
            for failure in failures
        )
    if record.get("second_attempt_reason"):
        lines.append(f"Second attempt: {record['second_attempt_reason']}")
    if record.get("output_errors"):
        lines.append("Unreadable answers: " + " | ".join(record["output_errors"]))
    if record.get("removed"):
        lines.append(f"Removed from the shown answer: {len(record['removed'])} items")
    lines.append(
        f"Counts: {record.get('executed_tool_calls')} tool calls run, "
        f"{record.get('repeated_tool_calls')} repeated, {record.get('blocked_tool_calls')} "
        f"blocked, budget used {record.get('budget_used')}, model calls "
        f"{record.get('model_calls')}, limit reached: {record.get('limit_reached')}"
    )
    tokens = record.get("token_usage_total") or {}
    lines.append(
        f"Tokens: {tokens.get('input_tokens')} in, {tokens.get('output_tokens')} out, "
        f"{tokens.get('total_tokens')} in all. Time in the service: {record.get('total_ms')} ms"
    )
    if record.get("error"):
        lines.append(f"Logged error: {record['error']}")
    note = provider_note(record)
    if note:
        lines.append(note)
    return lines


def provider_note(record: dict[str, Any]) -> str | None:
    """What a question with a blocked call shows about BR-U3-9 (BR-U3-68)."""
    if not record.get("blocked_tool_calls"):
        return None
    if record.get("status") == "answered":
        return "BR-U3-9: after a blocked call, the provider accepted a request without tools."
    if record.get("error_code") == "MODEL_ERROR":
        return "BR-U3-9: after a blocked call, the model call failed. See the logged error."
    return None


def summary_lines(results: Sequence[QuestionResult], budget: CallBudget) -> list[str]:
    lines = ["", "=== Summary ==="]
    for result in results:
        record = result.record or {}
        tokens = (record.get("token_usage_total") or {}).get("total_tokens")
        status = result.status if result.code is None else f"{result.status} {result.code}"
        lines.append(
            f"- {result.case}: {status}; {result.seconds:.1f} s; model calls "
            f"{record.get('model_calls')}; tool budget used {record.get('budget_used')}; "
            f"tokens {tokens}; {result.question}"
        )
    answered = sum(1 for result in results if result.status == "answered")
    lines.append(f"Answered: {answered} of {len(results)} questions.")
    lines.append(
        f"Model calls: {budget.calls}; retries of the API client: {budget.retries}; in all "
        f"{budget.used} of {budget.limit}; refused beyond the budget: {budget.refused}."
    )
    return lines


# --- The command ------------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m reporttrace.agent.live_check",
        description="Ask the question service a few questions through the real model.",
    )
    parser.add_argument(
        "--confirm-live", action="store_true", help="make the paid calls; without it nothing runs"
    )
    parser.add_argument("--cases", type=Path, help="a JSON file with the cases to ask")
    parser.add_argument(
        "--max-model-calls",
        type=int,
        default=DEFAULT_MAX_MODEL_CALLS,
        help="the upper bound of model calls, retries included",
    )
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    build: Callable[[CallBudget], LiveRuntime] = build_runtime,
    out: TextIO | None = None,
) -> int:
    """Run the check. Exit code 0 when every question ended with an answer, 1 otherwise,
    2 when the settings, the library, or the cases file are missing."""
    stream = out if out is not None else sys.stdout
    args = parse_args(argv)
    cases: Sequence[LiveCase] = DEFAULT_CASES
    if args.cases is not None:
        try:
            cases = load_cases(args.cases)
        except (OSError, ValueError) as error:
            print(f"The cases file cannot be used: {type(error).__name__}: {error}", file=stream)
            return EXIT_UNAVAILABLE
    if not args.confirm_live:
        print(describe_plan(cases, args.max_model_calls), file=stream)
        return EXIT_ANSWERED

    budget = CallBudget(args.max_model_calls)
    try:
        runtime = build(budget)
    except LiveCheckUnavailable as error:
        print(str(error), file=stream)
        return EXIT_UNAVAILABLE

    def emit(text: str) -> None:
        print(scrub(text, runtime.secrets), file=stream, flush=True)

    try:
        with counting_retries(budget):
            results = run_cases(cases, runtime, budget, emit)
    finally:
        runtime.close()
    for line in summary_lines(results, budget):
        emit(line)
    answered = bool(results) and all(result.status == "answered" for result in results)
    return EXIT_ANSWERED if answered else EXIT_NOT_ANSWERED


if __name__ == "__main__":  # pragma: no cover - the command line
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
