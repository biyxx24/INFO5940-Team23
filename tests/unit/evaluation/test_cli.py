"""The command ``reporttrace-eval`` (U4): UT-E-17 and UT-E-18, and the outputs of UT-E-05.

No test reaches a real model. The confirmed path of ``run`` is exercised with the scripted
fake model on the sample library, in a data folder under ``tmp_path``.
"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import reporttrace.evaluation.cli as cli
from reporttrace.agent.live_check import CallBudget
from reporttrace.evaluation.cli import (
    DEFAULT_QUESTIONS,
    EXIT_DONE,
    EXIT_INPUT,
    EXIT_NOT_READY,
    LIBRARY_NOT_OPEN,
    REQUESTS_PER_QUESTION,
    main,
    missing_set_message,
    select_questions,
)
from reporttrace.evaluation.question_set import TEST_DATA_NOTICE, load_question_set
from reporttrace.evaluation.report import (
    ADJUDICATION_FILE,
    INCOMPLETE_BANNER,
    REPORT_FILE,
    RESULTS_FILE,
    RUN_FILE,
    SHEET_FILES,
    read_results,
    read_run_info,
)
from reporttrace.runtime import RuntimeProblem
from reporttrace.settings import Settings
from tests.conftest import TEST_KEY, make_settings
from tests.fakes.evaluation import FIXTURE, FakeClock, ScriptedBuilder, fixture_script
from tests.fakes.library import build_sample_library

STAMP = "20310102T030405Z"
NO_COMPANY = "the library in use does not hold the company ZZZZ"
REPO = Path(__file__).resolve().parents[3]


def _now() -> datetime:
    return datetime(2031, 1, 2, 3, 4, 5, tzinfo=UTC)


def _never(settings: Settings, budget: CallBudget) -> Any:
    raise AssertionError("no runtime and no model may be built here")


def _call(argv: list[str], **kwargs: Any) -> tuple[int, list[str]]:
    """Run the command; return its exit code and the lines it printed."""
    out = io.StringIO()
    kwargs.setdefault("build", _never)
    code = main([str(item) for item in argv], out=out, **kwargs)
    return code, out.getvalue().splitlines()


def _tree(folder: Path) -> set[str]:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*")}


def _rate(path: Path, rating: str) -> None:
    """Write one rating into every row of a sheet, as a member would in a spreadsheet."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    start = next(index for index, row in enumerate(rows) if row and row[0] == "question_id")
    column = rows[start].index("rating")
    for row in rows[start + 1 :]:
        row[column] = rating
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        csv.writer(handle).writerows(rows)


@pytest.fixture
def library_settings(tmp_path: Path) -> Settings:
    """Settings on the sample library, built under ``tmp_path / "data"``."""
    library = build_sample_library(tmp_path)
    library.close()
    return library.settings


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty folder as the current folder, so that a file written by mistake shows."""
    folder = tmp_path / "work"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return folder


def _confirmed(settings: Settings, *extra: str, items: list[Any] | None = None) -> Any:
    """Run the fixture set with the flag and the scripted model."""
    builder = ScriptedBuilder(fixture_script() if items is None else items)
    code, lines = _call(
        ["run", "--questions", FIXTURE, "--confirm-real-model", *extra],
        settings=settings,
        build=builder,
        now=_now,
        clock=FakeClock(),
    )
    return SimpleNamespace(code=code, lines=lines, builder=builder)


# --- UT-E-17 ----------------------------------------------------------------------------------


def test_ut_e_17_run_without_the_flag_prints_the_numbers_and_stops(
    library_settings: Settings, workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UT-E-17: without ``--confirm-real-model`` the command prints the number of questions
    and the highest possible number of model requests, and stops before any model is built."""

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("no model and no runtime may be built without the flag")

    # The command is called with its own builder, as the command line calls it.
    monkeypatch.setattr(cli, "build_chat_model", forbidden)
    monkeypatch.setattr(cli, "build_runtime", forbidden)
    before = _tree(library_settings.data_dir)
    out = io.StringIO()

    code = main(["run", "--questions", str(FIXTURE)], settings=library_settings, out=out)

    assert code == EXIT_DONE
    assert REQUESTS_PER_QUESTION == 12
    assert out.getvalue().splitlines() == [
        TEST_DATA_NOTICE,
        "Questions selected: 7 of 7 in the set.",
        "Questions that would be sent to the model: 6.",
        "Questions that would not be sent: 1",
        f"- FX-07: {NO_COMPANY}",
        "Highest possible number of model requests: 72 (6 questions x 12; retries of the API "
        "client included). A request beyond this number is refused before it is sent.",
        "Besides these, each search of the reports sends one embedding request to the API: at "
        "most 60 (6 questions x 10 tool calls). They are not counted against the number above.",
        "Nothing was sent, and no model was built. A run against the real model makes paid "
        "calls: the member who holds the budget adds --confirm-real-model.",
    ]
    # Nothing was written: no folder of a run, no log, and nothing in the current folder.
    assert _tree(library_settings.data_dir) == before
    assert not (library_settings.data_dir / "evaluation").exists()
    assert list(workdir.iterdir()) == []


def test_ut_e_17_ids_and_kind_select_a_part_of_the_set(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-17: with ``--ids`` or ``--kind`` only that part is selected."""
    run = ["run", "--questions", FIXTURE]

    code, lines = _call([*run, "--ids", "FX-06", "FX-03"], settings=library_settings)
    assert code == EXIT_DONE
    assert lines[1:3] == [
        "Questions selected: 2 of 7 in the set.",
        "Questions that would be sent to the model: 2.",
    ]
    assert lines[4].startswith("Highest possible number of model requests: 24 (2 questions x 12;")

    code, lines = _call([*run, "--kind", "text"], settings=library_settings)
    assert lines[1:5] == [
        "Questions selected: 3 of 7 in the set.",
        "Questions that would be sent to the model: 2.",
        "Questions that would not be sent: 1",
        f"- FX-07: {NO_COMPANY}",
    ]

    code, lines = _call([*run, "--kind", "figure", "comparison"], settings=library_settings)
    assert lines[1] == "Questions selected: 3 of 7 in the set."

    code, lines = _call(
        [*run, "--kind", "figure", "--ids", "FX-01", "FX-03"], settings=library_settings
    )
    assert lines[1] == "Questions selected: 1 of 7 in the set."

    # A follow-up needs the conversation of its parent: alone it would not be sent.
    code, lines = _call([*run, "--ids", "FX-02"], settings=library_settings)
    assert code == EXIT_DONE
    assert lines[2:5] == [
        "Questions that would be sent to the model: 0.",
        "Questions that would not be sent: 1",
        "- FX-02: the question it follows (FX-01) is not part of this run",
    ]
    assert lines[5].startswith("Highest possible number of model requests: 0 (0 questions x 12;")

    code, lines = _call([*run, "--ids", "FX-03", "FX-99", "NOPE"], settings=library_settings)
    assert code == EXIT_INPUT
    assert lines == [TEST_DATA_NOTICE, "These IDs name no question of the set: FX-99, NOPE"]

    code, lines = _call([*run, "--kind", "figure", "--ids", "FX-01"], settings=library_settings)
    assert code == EXIT_INPUT
    assert lines[-1] == "No question of the set is selected, so nothing was run."
    assert list(workdir.iterdir()) == []


def test_ut_e_17_select_questions_keeps_the_order_of_the_set() -> None:
    """UT-E-17: the selection is in the order of the set, whatever the order of the IDs."""
    questions = load_question_set(FIXTURE).questions

    selected, unknown = select_questions(questions, ["FX-05", "FX-01", "FX-00"], None)
    assert ([item.question_id for item in selected], unknown) == (["FX-01", "FX-05"], ["FX-00"])
    selected, unknown = select_questions(questions, None, ["unanswerable", "comparison"])
    assert ([item.question_id for item in selected], unknown) == (["FX-05", "FX-06"], [])
    selected, unknown = select_questions(questions, None, None)
    assert (len(selected), unknown) == (7, [])


def test_ut_e_17_the_bound_of_model_requests_can_be_set(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-17: ``--max-model-calls`` replaces the default bound; it must be at least 1."""
    run = ["run", "--questions", FIXTURE, "--max-model-calls"]

    code, lines = _call([*run, "5"], settings=library_settings)
    assert code == EXIT_DONE
    assert lines[5] == (
        "Highest possible number of model requests: 5 (set with --max-model-calls; retries of "
        "the API client included). A request beyond this number is refused before it is sent."
    )
    for bad in ("0", "-3"):
        code, lines = _call([*run, bad], settings=library_settings)
        assert code == EXIT_INPUT
        assert lines == [TEST_DATA_NOTICE, "--max-model-calls must be at least 1."]
    code, lines = _call([*run, "0", "--confirm-real-model"], settings=library_settings)
    assert code == EXIT_INPUT


def test_ut_e_17_the_embedding_requests_of_the_searches_are_named(
    tmp_path: Path, library_settings: Settings, workdir: Path
) -> None:
    """UT-E-17 (BR-U4-110): the bound counts the requests to the chat model. When the
    embeddings come from the API, the command also says how many embedding requests the
    searches can add; with the local embedding model there are none."""
    run = ["run", "--questions", FIXTURE, "--ids", "FX-03", "FX-06"]

    code, lines = _call(run, settings=library_settings)

    assert code == EXIT_DONE and library_settings.embedding_backend == "api"
    assert lines[5] == (
        "Besides these, each search of the reports sends one embedding request to the API: at "
        "most 20 (2 questions x 10 tool calls). They are not counted against the number above."
    )

    local = make_settings(tmp_path, embedding_backend="local")
    code, lines = _call(run, settings=local)

    assert code == EXIT_DONE and len(lines) == 6
    assert "embedding request" not in "\n".join(lines)


def test_ut_e_17_without_settings_nothing_is_built_and_no_value_is_printed(
    tmp_path: Path, workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UT-E-17: when the settings are missing, the command says which names are missing,
    and a run with the flag does not start."""
    for name in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "SEC_USER_AGENT", "DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    # The current folder is empty: there is no .env file to read.

    code, lines = _call(["run", "--questions", FIXTURE])

    assert code == EXIT_DONE
    assert lines[1] == "Questions selected: 7 of 7 in the set."
    assert lines[2].startswith(
        "Questions that would be sent to the model: at most 7. The library in use was not "
        "checked: Invalid settings: OPENAI_API_KEY is missing; OPENAI_BASE_URL is missing; "
        "SEC_USER_AGENT is missing."
    )
    assert lines[3].startswith("Highest possible number of model requests: 84 (7 questions x 12;")
    # Without settings the command does not know where the embeddings come from.
    assert len(lines) == 5 and "embedding request" not in "\n".join(lines)

    code, lines = _call(["run", "--questions", FIXTURE, "--confirm-real-model"])

    assert code == EXIT_NOT_READY
    assert lines[-1] == "The run did not start: the settings and the report library are needed."
    assert list(workdir.iterdir()) == []


def test_ut_e_17_without_a_library_nothing_is_built(tmp_path: Path, workdir: Path) -> None:
    """UT-E-17: when the library is not there, a run with the flag does not start, and the
    data folder is not created."""
    settings = make_settings(tmp_path / "empty")

    code, lines = _call(["run", "--questions", FIXTURE, "--confirm-real-model"], settings=settings)

    assert code == EXIT_NOT_READY
    assert lines[2] == (
        "Questions that would be sent to the model: at most 7. The library in use was not "
        f"checked: {LIBRARY_NOT_OPEN}"
    )
    assert lines[-1] == "The run did not start: the settings and the report library are needed."
    assert not (tmp_path / "empty").exists()

    not_a_library = make_settings(tmp_path / "broken")
    not_a_library.data_dir.mkdir(parents=True)
    not_a_library.library_path.write_bytes(b"this is not a database")
    code, lines = _call(["run", "--questions", FIXTURE], settings=not_a_library)
    assert code == EXIT_DONE
    assert LIBRARY_NOT_OPEN in lines[2]


def test_ut_e_17_with_the_flag_nothing_runs_when_no_question_can_be_sent(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-17: a selection that the library cannot answer builds no model, also with the
    flag."""
    code, lines = _call(
        ["run", "--questions", FIXTURE, "--ids", "FX-07", "--confirm-real-model"],
        settings=library_settings,
    )

    assert code == EXIT_INPUT
    assert lines[-1] == (
        "No selected question can be sent on the library in use, so nothing was run."
    )
    assert not (library_settings.data_dir / "evaluation").exists()


def test_ut_e_17_the_real_runtime_puts_the_model_under_the_budget(
    library_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UT-E-17 (BR-U4-110): the builder of the command attaches the call budget to the model
    before the runtime gets it. The model here is a fake: no real model is built."""
    from tests.fakes.recording_model import recording_model

    fake = recording_model([])
    seen: dict[str, Any] = {}

    def chat_model(settings: Settings) -> Any:
        seen["settings"] = settings
        return fake

    def runtime(settings: Settings, *, chat_model: Any) -> str:
        seen["runtime"] = (settings, chat_model, list(chat_model.callbacks))
        return "the runtime"

    monkeypatch.setattr(cli, "build_chat_model", chat_model)
    monkeypatch.setattr(cli, "build_runtime", runtime)
    budget = CallBudget(1)

    built = cli.real_runtime(library_settings, budget)

    assert built == "the runtime"
    assert seen["settings"] is library_settings
    settings, model, callbacks = seen["runtime"]
    assert settings is library_settings and model is fake
    assert len(callbacks) == 1  # the counter of the budget, attached before the runtime
    # A call beyond the budget is refused by that counter before it is sent.
    callbacks[0].on_chat_model_start({}, [[]])
    with pytest.raises(RuntimeError, match="the budget of 1 model calls is used up"):
        callbacks[0].on_chat_model_start({}, [[]])
    assert (budget.calls, budget.refused) == (1, 1)
    assert fake.calls == []


# --- UT-E-18 ----------------------------------------------------------------------------------


def test_ut_e_18_the_files_of_a_run_go_under_the_data_folder(
    library_settings: Settings, workdir: Path, tmp_path: Path
) -> None:
    """UT-E-18: the files of a run are written under the data folder, in a folder named by
    the time of the run, and no file of the repository is changed."""
    fixture_before = FIXTURE.read_bytes()
    before = _tree(tmp_path)

    done = _confirmed(library_settings)

    assert done.code == EXIT_DONE
    folder = library_settings.data_dir / "evaluation" / STAMP
    assert sorted(path.name for path in folder.iterdir()) == sorted(
        [RESULTS_FILE, RUN_FILE, *SHEET_FILES]
    )
    # Everything new is in the folder of the run or in the log folder of the service.
    new = _tree(tmp_path) - before
    assert new and all(path.startswith(("data/evaluation", "data/logs")) for path in new)
    assert {path for path in new if path.startswith("data/evaluation")} == {
        "data/evaluation",
        f"data/evaluation/{STAMP}",
        *(f"data/evaluation/{STAMP}/{name}" for name in (RESULTS_FILE, RUN_FILE, *SHEET_FILES)),
    }
    # The repository: the current folder got no file, the question set was only read, and
    # the question set of the team was not created.
    assert list(workdir.iterdir()) == []
    assert FIXTURE.read_bytes() == fixture_before
    assert not (REPO / DEFAULT_QUESTIONS).exists()

    assert done.lines == [
        TEST_DATA_NOTICE,
        "Questions selected: 7 of 7 in the set.",
        "Questions that would be sent to the model: 6.",
        "Questions that would not be sent: 1",
        f"- FX-07: {NO_COMPANY}",
        "Highest possible number of model requests: 72 (6 questions x 12; retries of the API "
        "client included). A request beyond this number is refused before it is sent.",
        "Besides these, each search of the reports sends one embedding request to the API: at "
        "most 60 (6 questions x 10 tool calls). They are not counted against the number above.",
        f"Running 7 questions. The results are written to {folder}.",
        "Run finished: 6 answered, 0 ended with an error, 1 not run.",
        "Model calls: 13; retries of the API client: 0; in all 13 of 72; refused beyond the "
        "budget: 0.",
        f"Files: results.jsonl, run.json, ratings_rater1.csv, ratings_rater2.csv in {folder}",
        "Next: each of two members fills in one rating sheet (correct, partly, or wrong); then "
        f"run `uv run reporttrace-eval report {folder}`.",
    ]

    # The files hold what the run did.
    results = read_results(folder / RESULTS_FILE)
    assert [result.status for result in results] == [*["answered"] * 6, "not_run"]
    assert all(result.seconds == 1.5 for result in results[:6])
    info = read_run_info(folder / RUN_FILE)
    assert info.started_at == "2031-01-02T03:04:05+00:00"
    assert (info.model, info.question_count) == (library_settings.llm_model, 7)
    assert (info.test_data, info.notice, info.set_version) == (True, TEST_DATA_NOTICE, 1)
    assert (info.max_model_calls, info.model_calls, info.retries, info.refused) == (72, 13, 0, 0)
    assert info.library_built_at is not None
    assert info.questions == load_question_set(FIXTURE).questions
    assert info.run_log is not None
    assert (info.run_log.lines, info.run_log.model_requests) == (6, 13)
    # The budget was the one of the command, and the library was closed after the run.
    assert done.builder.budget.limit == 72
    assert done.builder.runtime.connection is None
    assert len(done.builder.model.calls) == 13
    # The rating sheets were written empty: no rating exists before a member writes one.
    for name in SHEET_FILES:
        text = (folder / name).read_text("utf-8-sig")
        assert text.splitlines()[0] == TEST_DATA_NOTICE
        assert text.count("\nFX-0") == 6
        assert all(word not in text.split(",") for word in ("correct", "partly", "wrong"))


def test_ut_e_18_the_folder_is_named_by_the_utc_time_of_the_run(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-18: called as the command line calls it, the folder carries the time of the run
    in UTC, and the seconds are measured with the real clock."""
    before = datetime.now(UTC).replace(microsecond=0)

    code, lines = _call(
        ["run", "--questions", FIXTURE, "--ids", "FX-06", "--confirm-real-model"],
        settings=library_settings,
        build=ScriptedBuilder(fixture_script("FX-06")),
    )

    after = datetime.now(UTC)
    assert code == EXIT_DONE
    (folder,) = (library_settings.data_dir / "evaluation").iterdir()
    assert re.fullmatch(r"\d{8}T\d{6}Z", folder.name)
    named = datetime.strptime(folder.name, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    assert before <= named <= after
    info = read_run_info(folder / RUN_FILE)
    started = datetime.fromisoformat(info.started_at)
    assert started.utcoffset() == timedelta(0) and before <= started <= after
    (result,) = read_results(folder / RESULTS_FILE)
    assert result.status == "answered"
    assert result.seconds is not None and 0 <= result.seconds < 60


def test_ut_e_18_two_runs_never_share_a_folder(library_settings: Settings, workdir: Path) -> None:
    """UT-E-18: a second run that starts in the same second gets a folder of its own."""
    first = _confirmed(library_settings, "--ids", "FX-06", items=fixture_script("FX-06"))
    second = _confirmed(library_settings, "--ids", "FX-03", items=fixture_script("FX-03"))
    third = _confirmed(library_settings, "--ids", "FX-06", items=fixture_script("FX-06"))

    assert (first.code, second.code, third.code) == (EXIT_DONE, EXIT_DONE, EXIT_DONE)
    base = library_settings.data_dir / "evaluation"
    assert sorted(path.name for path in base.iterdir()) == [STAMP, f"{STAMP}-2", f"{STAMP}-3"]
    assert [item.question_id for item in read_results(base / STAMP / RESULTS_FILE)] == ["FX-06"]
    assert [item.question_id for item in read_results(base / f"{STAMP}-2" / RESULTS_FILE)] == [
        "FX-03"
    ]
    assert list(workdir.iterdir()) == []


def test_ut_e_18_the_budget_ends_the_run_before_a_call_beyond_it(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-18 (BR-U4-110): with a bound of three requests, the fourth is refused before it
    is sent; what was not answered is "not run", and the files say so."""
    done = _confirmed(
        library_settings,
        "--ids",
        "FX-03",
        "FX-05",
        "FX-06",
        "--max-model-calls",
        "3",
        items=fixture_script("FX-03", "FX-05", "FX-06"),
    )

    assert done.code == EXIT_DONE
    assert done.lines[-4:-2] == [
        "Run finished: 1 answered, 0 ended with an error, 2 not run.",
        "Model calls: 3; retries of the API client: 0; in all 3 of 3; refused beyond the "
        "budget: 1.",
    ]
    assert len(done.builder.model.calls) == 3  # the refused call never reached the model
    folder = library_settings.data_dir / "evaluation" / STAMP
    results = read_results(folder / RESULTS_FILE)
    assert [(result.question_id, result.status) for result in results] == [
        ("FX-03", "answered"),
        ("FX-05", "not_run"),
        ("FX-06", "not_run"),
    ]
    assert "used up during this question" in results[1].reason
    assert "used up before this question" in results[2].reason
    info = read_run_info(folder / RUN_FILE)
    assert (info.max_model_calls, info.model_calls, info.refused) == (3, 3, 1)

    code, lines = _call(["report", folder])

    assert code == EXIT_DONE
    assert "- questions that were not run: 2" in lines


def test_ut_e_18_a_runtime_that_cannot_answer_questions_starts_no_run(
    tmp_path: Path, library_settings: Settings, workdir: Path
) -> None:
    """UT-E-18: when questions cannot be answered, the command names the fixed reason, makes
    no folder, closes the library, and prints no value of a setting."""
    other_model = make_settings(tmp_path, embedding_model="another-embedding-model")
    builder = ScriptedBuilder([])

    code, lines = _call(
        ["run", "--questions", FIXTURE, "--confirm-real-model"],
        settings=other_model,
        build=builder,
        now=_now,
    )

    assert code == EXIT_NOT_READY
    assert lines[-2] == "The run did not start, because questions cannot be answered:"
    assert lines[-1].startswith(
        "- The search index was built with another embedding model than the one in the "
        "settings. Set `EMBEDDING_BACKEND` and `EMBEDDING_MODEL`"
    )
    assert not (library_settings.data_dir / "evaluation").exists()
    assert builder.runtime is not None and builder.runtime.connection is None
    assert builder.model.calls == []


def test_ut_e_18_no_secret_is_printed(library_settings: Settings, workdir: Path) -> None:
    """UT-E-18: a text that the command prints during a run never holds the key, the base
    URL, or the SEC string."""
    closed: list[bool] = []
    leak = f"key {TEST_KEY} at {library_settings.openai_base_url}"
    problem = RuntimeProblem("X", leak, f"and {library_settings.sec_user_agent}")
    not_ready = SimpleNamespace(
        service=None,
        registry=None,
        passages=None,
        figures=None,
        companies=None,
        questions_ready=False,
        problems=(problem,),
        close=lambda: closed.append(True),
    )

    code, lines = _call(
        ["run", "--questions", FIXTURE, "--confirm-real-model"],
        settings=library_settings,
        build=lambda settings, budget: not_ready,
    )

    assert code == EXIT_NOT_READY and closed == [True]
    printed = "\n".join(lines)
    for secret in (TEST_KEY, library_settings.openai_base_url, library_settings.sec_user_agent):
        assert secret not in printed
    assert lines[-1].startswith("- key ")


# --- check ------------------------------------------------------------------------------------


def test_ut_e_04_check_reports_the_set_and_calls_no_model(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-04, UT-E-05: ``check`` prints the report of the loader, with the test-data notice
    first, and what the library in use cannot run; it builds no model."""
    before = _tree(library_settings.data_dir)

    code, lines = _call(["check", "--questions", FIXTURE], settings=library_settings)

    assert code == EXIT_DONE
    assert lines[:3] == [
        TEST_DATA_NOTICE,
        "Question set, version 1: 7 questions.",
        "Questions by kind, against FR-11.1:",
    ]
    assert "- text: 3 of 10 (short by 7)" in lines
    assert "- Test Author A: 4" in lines and "- Test Checker B: 4" in lines
    at = lines.index("Not verified (no checker yet): 1")
    assert lines[at + 1] == "- FX-04"
    assert lines[-3:] == [
        "Questions that cannot be run on the library in use: 1",
        f"- FX-07: {NO_COMPANY}",
        "The question set is valid. No model was called.",
    ]
    assert _tree(library_settings.data_dir) == before
    assert list(workdir.iterdir()) == []


def test_ut_e_02_check_names_the_mistakes_and_runs_nothing(
    tmp_path: Path, library_settings: Settings, workdir: Path
) -> None:
    """UT-E-02: a set with a mistake stops ``check`` and ``run`` with the question and the
    field; nothing runs."""
    data = json.loads(FIXTURE.read_text("utf-8"))
    data["questions"][2]["checked_by"] = data["questions"][2]["author"]
    data["questions"][5]["kind"] = "essay"
    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps(data), encoding="utf-8")

    for argv in (["check"], ["run"], ["run", "--confirm-real-model"]):
        code, lines = _call([*argv, "--questions", broken], settings=library_settings)

        assert code == EXIT_INPUT
        assert lines[0] == f"The question set {broken} has mistakes, so nothing was run:"
        assert lines[1] == (
            "- question FX-03 (number 3 in the file): checked_by: the checker must be another "
            "member than the author"
        )
        assert lines[2].startswith("- question FX-06 (number 6 in the file): kind: ")
        assert len(lines) == 3
    assert not (library_settings.data_dir / "evaluation").exists()


def test_check_without_settings_still_validates_the_set(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UT-E-01: the set can be checked on a machine without settings and without a library."""
    for name in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "SEC_USER_AGENT", "DATA_DIR"):
        monkeypatch.delenv(name, raising=False)

    code, lines = _call(["check", "--questions", FIXTURE])

    assert code == EXIT_DONE
    assert lines[-2].startswith("The library in use was not checked: Invalid settings: ")
    assert lines[-1] == "The question set is valid. No model was called."
    assert list(workdir.iterdir()) == []


def test_the_question_set_of_the_team_is_missing_and_is_never_created(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-17 (BR-U4-105, BR-U4-106): the default file is ``evaluation/questions.json``.
    When it is missing, each command says in one sentence that the team must write it and
    where, ends with an error code, and creates nothing."""
    assert Path("evaluation") / "questions.json" == DEFAULT_QUESTIONS
    message = missing_set_message(DEFAULT_QUESTIONS)
    assert message == (
        f"The evaluation question set was not found at {DEFAULT_QUESTIONS}: the members of the "
        "team have to write this file by hand, in the form of "
        "tests/fixtures/evaluation/fixture_questions.json (the tool never writes a question, an "
        "author, or a checker), so nothing was run."
    )
    assert message.count(". ") == 0 and message.endswith(".")  # one sentence

    for argv in (["check"], ["run"], ["run", "--confirm-real-model"]):
        code, lines = _call(argv, settings=library_settings)

        assert code == EXIT_INPUT
        assert lines == [message]
    assert list(workdir.iterdir()) == []
    assert not (library_settings.data_dir / "evaluation").exists()
    # The repository itself holds no question set of the team that a tool could have made.
    assert not (REPO / DEFAULT_QUESTIONS).exists()


# --- report -----------------------------------------------------------------------------------


def test_ut_e_05_report_prints_the_metrics_and_says_test_data(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-05, UT-E-15: ``report`` on the run of the fixture set says that it is test data
    and not a final result, prints every metric, and writes ``report.md``."""
    done = _confirmed(library_settings)
    folder = library_settings.data_dir / "evaluation" / STAMP
    sheets = [(folder / name).read_bytes() for name in SHEET_FILES]

    code, lines = _call(["report", folder])

    assert code == EXIT_DONE and done.code == EXIT_DONE
    assert lines[:8] == [
        TEST_DATA_NOTICE,
        f"{INCOMPLETE_BANNER}. This run is not complete:",
        "- the question set is marked as test data",
        "- kinds below the numbers of FR-11.1: text 3 of 10, figure 2 of 8, comparison 1 of 6, "
        "unanswerable 1 of 6",
        "- questions not verified by another member: 1",
        "- questions that were not run: 1",
        "- answers without a final rating: 6",
        "Metrics:",
    ]
    assert lines[8:15] == [
        "- Quote accuracy: 100.00% (target 100%; met; 1 of 1 quotes shown are in the stored "
        "passage of their evidence ID)",
        "- Figure accuracy: 100.00% (target at least 95%; met; 4 of 4 expected figures are "
        "given with the right label, year, unit, and amount)",
        "- Retrieval: 100.00% (target at least 85%; met; 3 of 3 questions have a retrieved "
        "passage from an expected section)",
        "- Honest gaps: 100.00% (target at least 90%; met; 1 of 1 unanswerable questions got "
        "an answer that states nothing and names the gap)",
        "- Answer quality: not available (target at least 80%; not available; ratings missing: "
        "12; disagreements open: 0)",
        "- Speed, one fiscal year: 1.50 s (target at most 30 s; met; median of the seconds of "
        "5 answered questions)",
        "- Speed, comparison: 1.50 s (target at most 60 s; met; median of the seconds of 1 "
        "answered questions)",
    ]
    assert lines[15:] == [
        "Missed entries: 0; questions not run: 1; disputed ratings: 0.",
        f"The report is in {folder / REPORT_FILE}.",
    ]
    text = (folder / REPORT_FILE).read_text("utf-8")
    assert text.splitlines()[2] == f"**{TEST_DATA_NOTICE}**"
    assert INCOMPLETE_BANNER in text
    assert "| follow-up | A follow-up that uses the earlier turn | FX-02 | Answered; nothing" in (
        text
    )
    assert f"| FX-07 | Not run: {NO_COMPANY} |" in text
    assert "- Not verified by another member: 1 (FX-04)" in text
    assert "- Model calls counted against the budget of 72: 13 calls and 0 retries" in text
    # The command wrote the report and nothing else; no rating was written by the tool.
    assert [(folder / name).read_bytes() for name in SHEET_FILES] == sheets
    assert sorted(path.name for path in folder.iterdir()) == sorted(
        [RESULTS_FILE, RUN_FILE, *SHEET_FILES, REPORT_FILE]
    )
    assert list(workdir.iterdir()) == []


def test_report_tells_the_raters_when_two_ratings_differ(
    library_settings: Settings, workdir: Path
) -> None:
    """UT-E-14: the command points the two raters to the adjudication sheet."""
    _confirmed(library_settings, "--ids", "FX-06", items=fixture_script("FX-06"))
    folder = library_settings.data_dir / "evaluation" / STAMP
    for name, rating in zip(SHEET_FILES, ("correct", "wrong"), strict=True):
        _rate(folder / name, rating)

    code, lines = _call(["report", folder])

    assert code == EXIT_DONE
    assert lines[-3:] == [
        "Missed entries: 0; questions not run: 0; disputed ratings: 1.",
        "Two ratings of an answer differ: the two raters write the rating they agree on into "
        f"{ADJUDICATION_FILE}, then the report is run again.",
        f"The report is in {folder / REPORT_FILE}.",
    ]
    assert (folder / ADJUDICATION_FILE).is_file()


def test_report_refuses_a_folder_or_a_sheet_that_cannot_be_used(
    library_settings: Settings, workdir: Path, tmp_path: Path
) -> None:
    """UT-E-13: a missing folder, a folder that is not a run, and a rating that is not one of
    the three words end the command with an error code and no report."""
    code, lines = _call(["report", tmp_path / "missing"])
    assert code == EXIT_INPUT
    assert lines == [f"The run folder {tmp_path / 'missing'} was not found."]

    code, lines = _call(["report", workdir])
    assert code == EXIT_INPUT
    assert lines == ["The report was not written: run.json was not found in the run folder"]

    _confirmed(library_settings, "--ids", "FX-06", items=fixture_script("FX-06"))
    folder = library_settings.data_dir / "evaluation" / STAMP
    _rate(folder / SHEET_FILES[0], "excellent")

    code, lines = _call(["report", folder])

    assert code == EXIT_INPUT
    # The run is one of the fixture set: also the refusal says that it is test data.
    assert lines == [
        TEST_DATA_NOTICE,
        "The report was not written: ratings_rater1.csv: question FX-06: the rating "
        "'excellent' is not one of correct, partly, wrong",
    ]
    assert not (folder / REPORT_FILE).exists()


# --- The command line itself ------------------------------------------------------------------


def test_the_command_prints_to_the_terminal_by_default(
    library_settings: Settings, workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """UT-E-17: called as the command line calls it, the command prints to standard output."""
    code = main(["check", "--questions", str(FIXTURE)], settings=library_settings)

    printed = capsys.readouterr().out.splitlines()
    assert code == EXIT_DONE
    assert printed[0] == TEST_DATA_NOTICE
    assert printed[-1] == "The question set is valid. No model was called."


def test_the_command_refuses_arguments_it_does_not_know(capsys: pytest.CaptureFixture[str]) -> None:
    """UT-E-17: no command, an unknown kind, and a report without a folder are usage errors."""
    for argv in ([], ["run", "--kind", "essay"], ["report"], ["run", "--max-model-calls", "x"]):
        with pytest.raises(SystemExit) as caught:
            main(argv)
        assert caught.value.code == 2
    assert "usage: reporttrace-eval" in capsys.readouterr().err
