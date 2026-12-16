"""The command ``reporttrace-eval`` (C13, U4; BR-U4-110, BR-U4-115).

    uv run reporttrace-eval check
    uv run reporttrace-eval run [--ids ...] [--kind ...]
    uv run reporttrace-eval run --confirm-real-model [...]
    uv run reporttrace-eval report <run folder>

``check`` and ``report`` call no model. ``run`` without ``--confirm-real-model`` prints what
it would send and stops before any model is built. With the flag it makes paid calls: only
the member who holds the budget starts it, by hand, and no test runs it with a real model.
Every model call and every retry of the API client counts against one budget; a call beyond
it is refused before it is sent. The embedding request that a search of the reports sends is
not a call of the chat model and is not counted; ``run`` prints how many there can be. No
value of a setting is printed.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from reporttrace.agent.live_check import CallBudget, attach_budget, counting_retries
from reporttrace.agent.middleware import QUESTION_LIMIT
from reporttrace.agent.models import build_chat_model
from reporttrace.agent.run_log import scrub
from reporttrace.evaluation.question_set import (
    KINDS,
    TEST_DATA_NOTICE,
    EvalQuestion,
    EvalSet,
    QuestionSetError,
    describe_set,
    load_question_set,
)
from reporttrace.evaluation.report import (
    ADJUDICATION_FILE,
    INCOMPLETE_BANNER,
    RESULTS_FILE,
    RUN_FILE,
    SHEET_FILES,
    RatingError,
    RunFolderError,
    RunInfo,
    append_result,
    read_run_info,
    run_log_totals,
    shown_value,
    start_results,
    write_rating_sheets,
    write_report,
    write_run_info,
)
from reporttrace.evaluation.runner import EvaluationRunner, not_sendable
from reporttrace.runtime import Runtime, build_runtime
from reporttrace.settings import Settings, SettingsError, load_settings
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.database import open_library

# The question set of the team, in the folder where the command is run: the repository root.
DEFAULT_QUESTIONS = Path("evaluation") / "questions.json"
RUNS_FOLDER = "evaluation"
# The model requests that one question may need: one for each tool call up to the limit of
# the question, one for the answer, and one for the second attempt.
REQUESTS_PER_QUESTION = QUESTION_LIMIT + 2

EXIT_DONE = 0
EXIT_INPUT = 1
EXIT_NOT_READY = 2

LIBRARY_NOT_OPEN = (
    "The report library was not found or cannot be read. Build it with "
    "`uv run reporttrace-ingest`, or set DATA_DIR to the folder that holds it."
)

RuntimeBuilder = Callable[[Settings, CallBudget], Runtime]
Emit = Callable[[str], None]


def real_runtime(settings: Settings, budget: CallBudget) -> Runtime:
    """Build the runtime as the backend builds it, with the real model under the budget."""
    model = build_chat_model(settings)
    attach_budget(model, budget)
    return build_runtime(settings, chat_model=model)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def missing_set_message(path: Path) -> str:
    """What to do when the question set of the team does not exist yet."""
    return (
        f"The evaluation question set was not found at {path}: the members of the team have "
        "to write this file by hand, in the form of "
        "tests/fixtures/evaluation/fixture_questions.json (the tool never writes a question, "
        "an author, or a checker), so nothing was run."
    )


def select_questions(
    questions: Sequence[EvalQuestion], ids: Sequence[str] | None, kinds: Sequence[str] | None
) -> tuple[list[EvalQuestion], list[str]]:
    """The questions that ``--ids`` and ``--kind`` select, in the order of the set, and the
    IDs that name no question."""
    known = {question.question_id for question in questions}
    unknown = [question_id for question_id in ids or [] if question_id not in known]
    selected = [
        question
        for question in questions
        if (ids is None or question.question_id in ids)
        and (kinds is None or question.kind in kinds)
    ]
    return selected, unknown


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reporttrace-eval",
        description="Check the evaluation question set, run it, and write the report.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    questions_help = "the question set (default: evaluation/questions.json)"

    check = commands.add_parser("check", help="validate the question set; no model call")
    check.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS, help=questions_help)

    run = commands.add_parser("run", help="run the questions; paid only with the flag")
    run.add_argument("--ids", nargs="+", metavar="ID", help="only these questions")
    run.add_argument("--kind", nargs="+", choices=KINDS, help="only these kinds")
    run.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS, help=questions_help)
    run.add_argument(
        "--max-model-calls",
        type=int,
        metavar="N",
        help="the upper bound of model requests, retries included "
        f"(default: questions to run x {REQUESTS_PER_QUESTION})",
    )
    run.add_argument(
        "--confirm-real-model",
        action="store_true",
        help="make the paid calls; without it nothing is sent",
    )

    report = commands.add_parser("report", help="compute the metrics of a run; no model call")
    report.add_argument("run_folder", type=Path, help="the folder that `run` wrote")
    return parser


def _load_set(path: Path, emit: Emit) -> EvalSet | None:
    if not path.is_file():
        emit(missing_set_message(path))
        return None
    try:
        return load_question_set(path)
    except QuestionSetError as error:
        emit(f"The question set {path} has mistakes, so nothing was run:")
        for problem in error.problems:
            emit(f"- {problem}")
        return None


def _settings(given: Settings | None) -> Settings | str:
    """The settings, or the message of U0 that names what is missing (never a value)."""
    if given is not None:
        return given
    try:
        return load_settings()
    except SettingsError as error:
        return str(error)


def _library_check(
    questions: Sequence[EvalQuestion], settings: Settings | str
) -> tuple[dict[str, str] | None, str]:
    """Which questions cannot be sent on the library in use, with the reason for each.

    Only the library file is opened, read-only; no model is built. Returns ``None`` and a
    note when the settings or the library are not there.
    """
    if isinstance(settings, str):
        return None, settings
    try:
        connection = open_library(settings.library_path, read_only=True)
    except (OSError, sqlite3.Error):
        return None, LIBRARY_NOT_OPEN
    try:
        return not_sendable(questions, CompanyStore(connection)), ""
    except sqlite3.Error:
        return None, LIBRARY_NOT_OPEN
    finally:
        connection.close()


# --- check ------------------------------------------------------------------------------------


def _check(args: argparse.Namespace, emit: Emit, given: Settings | None) -> int:
    eval_set = _load_set(args.questions, emit)
    if eval_set is None:
        return EXIT_INPUT
    for line in describe_set(eval_set):
        emit(line)
    reasons, note = _library_check(eval_set.questions, _settings(given))
    if reasons is None:
        emit(f"The library in use was not checked: {note}")
    else:
        emit(f"Questions that cannot be run on the library in use: {len(reasons)}")
        for question_id, reason in reasons.items():
            emit(f"- {question_id}: {reason}")
    emit("The question set is valid. No model was called.")
    return EXIT_DONE


# --- run --------------------------------------------------------------------------------------


def _plan_lines(
    selected: Sequence[EvalQuestion],
    total: int,
    reasons: dict[str, str] | None,
    note: str,
    limit: int,
    given_limit: bool,
    api_embeddings: bool,
) -> list[str]:
    """The number of questions a run would send and its highest number of model requests."""
    lines = [f"Questions selected: {len(selected)} of {total} in the set."]
    if reasons is None:
        lines.append(
            f"Questions that would be sent to the model: at most {len(selected)}. The library "
            f"in use was not checked: {note}"
        )
        sent = len(selected)
    else:
        sent = len(selected) - len(reasons)
        lines.append(f"Questions that would be sent to the model: {sent}.")
        lines.append(f"Questions that would not be sent: {len(reasons)}")
        lines.extend(f"- {question_id}: {reason}" for question_id, reason in reasons.items())
    how = (
        "set with --max-model-calls"
        if given_limit
        else f"{sent} questions x {REQUESTS_PER_QUESTION}"
    )
    lines.append(
        f"Highest possible number of model requests: {limit} ({how}; retries of the API "
        "client included). A request beyond this number is refused before it is sent."
    )
    if api_embeddings:
        # The budget counts the requests to the chat model. A search embeds its query first.
        lines.append(
            "Besides these, each search of the reports sends one embedding request to the "
            f"API: at most {sent * QUESTION_LIMIT} ({sent} questions x {QUESTION_LIMIT} tool "
            "calls). They are not counted against the number above."
        )
    return lines


def _new_folder(base: Path, started: datetime) -> Path:
    """Make the folder of a run, named by the UTC time of the run. Two runs never share one."""
    stamp = started.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    number = 1
    while True:
        folder = base / (stamp if number == 1 else f"{stamp}-{number}")
        try:
            folder.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            number += 1
        else:
            return folder


def _run(
    args: argparse.Namespace,
    emit: Emit,
    given: Settings | None,
    build: RuntimeBuilder,
    now: Callable[[], datetime],
    clock: Callable[[], float],
) -> int:
    eval_set = _load_set(args.questions, emit)
    if eval_set is None:
        return EXIT_INPUT
    if eval_set.test_data:
        emit(TEST_DATA_NOTICE)
    if args.max_model_calls is not None and args.max_model_calls < 1:
        emit("--max-model-calls must be at least 1.")
        return EXIT_INPUT
    selected, unknown = select_questions(eval_set.questions, args.ids, args.kind)
    if unknown:
        emit(f"These IDs name no question of the set: {', '.join(unknown)}")
        return EXIT_INPUT
    if not selected:
        emit("No question of the set is selected, so nothing was run.")
        return EXIT_INPUT

    settings = _settings(given)
    reasons, note = _library_check(selected, settings)
    sent = len(selected) - len(reasons or {})
    limit = args.max_model_calls or sent * REQUESTS_PER_QUESTION
    plan = _plan_lines(
        selected,
        len(eval_set.questions),
        reasons,
        note,
        limit,
        args.max_model_calls is not None,
        isinstance(settings, Settings) and settings.embedding_backend == "api",
    )
    for line in plan:
        emit(line)
    if not args.confirm_real_model:
        emit(
            "Nothing was sent, and no model was built. A run against the real model makes "
            "paid calls: the member who holds the budget adds --confirm-real-model."
        )
        return EXIT_DONE
    if isinstance(settings, str) or reasons is None:
        emit("The run did not start: the settings and the report library are needed.")
        return EXIT_NOT_READY
    if sent == 0:
        emit("No selected question can be sent on the library in use, so nothing was run.")
        return EXIT_INPUT
    return _run_confirmed(eval_set, selected, settings, CallBudget(limit), emit, build, now, clock)


def _run_confirmed(
    eval_set: EvalSet,
    selected: Sequence[EvalQuestion],
    settings: Settings,
    budget: CallBudget,
    emit: Emit,
    build: RuntimeBuilder,
    now: Callable[[], datetime],
    clock: Callable[[], float],
) -> int:
    secrets = (
        settings.openai_api_key.get_secret_value(),
        settings.openai_base_url,
        settings.sec_user_agent,
    )

    def say(text: str) -> None:
        emit(scrub(text, secrets))

    runtime = build(settings, budget)
    try:
        service, registry = runtime.service, runtime.registry
        passages, figures, companies = runtime.passages, runtime.figures, runtime.companies
        if (
            not runtime.questions_ready
            or service is None
            or registry is None
            or passages is None
            or figures is None
            or companies is None
        ):
            say("The run did not start, because questions cannot be answered:")
            for problem in runtime.problems:
                say(f"- {problem.message} {problem.recovery}")
            return EXIT_NOT_READY
        started = now()
        # The files of a run hold questions and answers: they go under the data folder,
        # which Git ignores, and never into the repository (BR-U4-115).
        folder = _new_folder(settings.data_dir / RUNS_FOLDER, started)
        results_path = folder / RESULTS_FILE
        start_results(results_path, test_data=eval_set.test_data)
        say(f"Running {len(selected)} questions. The results are written to {folder}.")
        runner = EvaluationRunner(
            service, registry, passages, figures, companies, clock=clock, budget=budget
        )
        with counting_retries(budget):
            # Each result is written as soon as its question has ended.
            results = runner.run(selected, lambda result: append_result(results_path, result))
        built_at = runtime.library_built_at
    finally:
        runtime.close()

    conversations = {result.conversation_id for result in results if result.conversation_id}
    info = RunInfo(
        notice=TEST_DATA_NOTICE if eval_set.test_data else "",
        started_at=started.astimezone(UTC).isoformat(),
        model=settings.llm_model,
        library_built_at=built_at,
        question_count=len(selected),
        test_data=eval_set.test_data,
        set_version=eval_set.version,
        max_model_calls=budget.limit,
        model_calls=budget.calls,
        retries=budget.retries,
        refused=budget.refused,
        run_log=run_log_totals(settings.logs_dir, conversations),
        questions=list(selected),
    )
    write_run_info(info, folder / RUN_FILE)
    write_rating_sheets(results, selected, folder, test_data=eval_set.test_data)

    states = [result.status for result in results]
    say(
        f"Run finished: {states.count('answered')} answered, {states.count('error')} ended "
        f"with an error, {states.count('not_run')} not run."
    )
    say(
        f"Model calls: {budget.calls}; retries of the API client: {budget.retries}; in all "
        f"{budget.used} of {budget.limit}; refused beyond the budget: {budget.refused}."
    )
    say(f"Files: {RESULTS_FILE}, {RUN_FILE}, {SHEET_FILES[0]}, {SHEET_FILES[1]} in {folder}")
    say(
        "Next: each of two members fills in one rating sheet (correct, partly, or wrong); "
        f"then run `uv run reporttrace-eval report {folder}`."
    )
    return EXIT_DONE


# --- report -----------------------------------------------------------------------------------


def _is_test_data(folder: Path) -> bool:
    """True when the run of a folder is known to be one of a test-data set."""
    try:
        return read_run_info(folder / RUN_FILE).test_data
    except RunFolderError:
        return False


def _report(args: argparse.Namespace, emit: Emit) -> int:
    folder: Path = args.run_folder
    if not folder.is_dir():
        emit(f"The run folder {folder} was not found.")
        return EXIT_INPUT
    try:
        outcome = write_report(folder)
    except (RunFolderError, RatingError) as error:
        if _is_test_data(folder):
            emit(TEST_DATA_NOTICE)
        emit(f"The report was not written: {error}")
        return EXIT_INPUT
    if outcome.test_data:
        emit(TEST_DATA_NOTICE)
    if outcome.problems:
        emit(f"{INCOMPLETE_BANNER}. This run is not complete:")
        for problem in outcome.problems:
            emit(f"- {problem}")
    emit("Metrics:")
    for metric in outcome.summary.metrics:
        emit(
            f"- {metric.name}: {shown_value(metric)} (target {metric.target}; {metric.state}; "
            f"{metric.reason})"
        )
    summary = outcome.summary
    emit(
        f"Missed entries: {len(summary.missed)}; questions not run: {len(summary.not_run)}; "
        f"disputed ratings: {len(summary.disputed)}."
    )
    if outcome.adjudication_open:
        emit(
            f"Two ratings of an answer differ: the two raters write the rating they agree on "
            f"into {ADJUDICATION_FILE}, then the report is run again."
        )
    emit(f"The report is in {outcome.report_path}.")
    return EXIT_DONE


# --- The command ------------------------------------------------------------------------------


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    build: RuntimeBuilder = real_runtime,
    now: Callable[[], datetime] = _utc_now,
    clock: Callable[[], float] = time.monotonic,
    out: TextIO | None = None,
) -> int:
    """Run ``reporttrace-eval``. Exit code 0 when the command did its work, 1 when the
    question set, the arguments, the run folder, or a rating sheet cannot be used, and 2
    when the settings or the report library are not ready.

    The keyword arguments exist for tests, which pass settings on a test library, a builder
    with the scripted model, and a fixed time. The command line passes none.
    """
    stream = out if out is not None else sys.stdout
    if out is None:
        # A name with a character that the terminal cannot show must not end the command.
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")

    def emit(text: str) -> None:
        print(text, file=stream, flush=True)

    args = _parser().parse_args(argv)
    if args.command == "check":
        return _check(args, emit, settings)
    if args.command == "run":
        return _run(args, emit, settings, build, now, clock)
    return _report(args, emit)


if __name__ == "__main__":  # pragma: no cover - the command line
    sys.exit(main())
