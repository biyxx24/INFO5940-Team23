"""The runtime that the backend and the evaluation share (U4): UT-A-56 and UT-A-57."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

import reporttrace.runtime as runtime_module
from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.service import QuestionService
from reporttrace.domain import AnswerEvent, QuestionRequest, Selection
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
from tests.fakes.library import build_sample_library
from tests.fakes.question_service import one_good_question
from tests.fakes.recording_model import recording_model
from tests.fakes.u4 import ReportSpec, write_library


def _tree(folder: Path) -> list[str]:
    """Every file and folder under a folder, so that a test can prove nothing was created."""
    return sorted(str(path.relative_to(folder)) for path in folder.rglob("*"))


def test_ut_a_56_build_runtime_builds_one_service_on_a_read_only_library(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UT-A-56: read-only library, one service with the registry that is returned,
    ``new_checkpointer``, and the three secrets given to the run log."""
    library = build_sample_library(tmp_path)
    library.close()
    seen: dict[str, Any] = {"checkpointers": 0}
    real_log, real_checkpointer = runtime_module.RunLogWriter, runtime_module.new_checkpointer

    def log_writer(log_dir: Path, secrets: Any = ()) -> Any:
        seen["log_dir"], seen["secrets"] = log_dir, list(secrets)
        return real_log(log_dir, secrets=secrets)

    def checkpointer() -> Any:
        seen["checkpointers"] += 1
        return real_checkpointer()

    monkeypatch.setattr(runtime_module, "RunLogWriter", log_writer)
    monkeypatch.setattr(runtime_module, "new_checkpointer", checkpointer)
    model = recording_model(one_good_question())

    runtime = build_runtime(library.settings, chat_model=model, embeddings=make_fake_embeddings())
    try:
        assert runtime.problems == ()
        assert runtime.library_ready and runtime.questions_ready
        assert isinstance(runtime.service, QuestionService)
        assert isinstance(runtime.registry, ConversationRegistry)
        assert seen["checkpointers"] == 1
        assert seen["log_dir"] == library.settings.logs_dir
        assert seen["secrets"] == [
            TEST_KEY,
            library.settings.openai_base_url,
            library.settings.sec_user_agent,
        ]

        # The connection of the runtime cannot write (BR-U4-102).
        assert runtime.connection is not None
        with pytest.raises(sqlite3.OperationalError):
            runtime.connection.execute("DELETE FROM companies")

        # The service answers through the registry that the runtime holds (UC-9).
        request = QuestionRequest("What was revenue?", Selection("AAPL", (2025,)))
        events = list(runtime.service.ask(request))
        final = events[-1]
        assert isinstance(final, AnswerEvent)
        conversation = runtime.registry.get(final.conversation_id)
        assert conversation is not None
        assert conversation.evidence.figures()
        assert len(model.calls) == 2
    finally:
        runtime.close()
    runtime.close()  # safe to call twice
    assert runtime.connection is None


def test_ut_a_57_a_missing_library_is_reported_and_nothing_is_created(tmp_path: Path) -> None:
    """UT-A-57: no library file."""
    settings = make_settings(tmp_path)
    before = _tree(tmp_path)

    runtime = build_runtime(settings)

    assert [problem.code for problem in runtime.problems] == [LIBRARY_MISSING]
    assert not runtime.library_ready and not runtime.questions_ready
    assert runtime.service is None and runtime.registry is None and runtime.companies is None
    assert _tree(tmp_path) == before


def test_ut_a_57_a_file_that_is_not_a_library_is_reported_as_missing(tmp_path: Path) -> None:
    """UT-A-57: the library file cannot be opened as a library."""
    settings = make_settings(tmp_path)
    settings.data_dir.mkdir(parents=True)
    settings.library_path.write_text("this is not a database", encoding="utf-8")
    before = _tree(tmp_path)

    runtime = build_runtime(settings)

    assert [problem.code for problem in runtime.problems] == [LIBRARY_MISSING]
    assert runtime.connection is None
    assert _tree(tmp_path) == before


def test_ut_a_57_a_library_with_no_company_is_reported(tmp_path: Path) -> None:
    """UT-A-57: the library holds no company; the stores exist, the service does not."""
    library = write_library(tmp_path, [])
    library.close()
    before = _tree(tmp_path)

    runtime = build_runtime(library.settings)
    try:
        assert [problem.code for problem in runtime.problems] == [LIBRARY_EMPTY]
        assert runtime.library_ready and not runtime.questions_ready
        assert runtime.service is None
        assert _tree(tmp_path) == before
    finally:
        runtime.close()


def test_ut_a_57_a_missing_index_folder_is_reported(tmp_path: Path) -> None:
    """UT-A-57: the index folder is not there; the check does not create it."""
    library = write_library(tmp_path, [_report()])
    library.close()
    assert not library.settings.chroma_dir.exists()
    before = _tree(tmp_path)

    runtime = build_runtime(
        library.settings, chat_model=recording_model([]), embeddings=make_fake_embeddings()
    )
    try:
        assert [problem.code for problem in runtime.problems] == [INDEX_MISSING]
        assert runtime.library_ready and not runtime.questions_ready
        assert not library.settings.chroma_dir.exists()
        assert _tree(tmp_path) == before
    finally:
        runtime.close()


def test_ut_a_57_an_empty_index_is_reported(tmp_path: Path) -> None:
    """UT-A-57: the index folder is there and holds no passage."""
    library = write_library(tmp_path, [_report()])
    library.close()
    library.settings.chroma_dir.mkdir(parents=True)

    runtime = build_runtime(
        library.settings, chat_model=recording_model([]), embeddings=make_fake_embeddings()
    )
    try:
        assert [problem.code for problem in runtime.problems] == [INDEX_MISSING]
        assert runtime.service is None
    finally:
        runtime.close()


def test_ut_a_57_another_embedding_model_is_reported_and_the_index_is_not_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UT-A-57: the library was built with another embedding model than the settings name."""
    library = write_library(tmp_path, [_report()], embedding_model="another-embedding-model")
    library.close()
    library.settings.chroma_dir.mkdir(parents=True)
    before = _tree(tmp_path)

    def no_index(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("the index must not be opened with another embedding model")

    monkeypatch.setattr(runtime_module, "PassageIndex", no_index)

    runtime = build_runtime(library.settings, chat_model=recording_model([]))
    try:
        assert [problem.code for problem in runtime.problems] == [EMBEDDING_MODEL_MISMATCH]
        assert runtime.library_ready and not runtime.questions_ready
        assert _tree(tmp_path) == before
    finally:
        runtime.close()


def test_the_problem_texts_name_commands_and_variables_and_no_value(tmp_path: Path) -> None:
    """BR-U4-18: the fixed texts of the four problems hold no path and no setting value."""
    settings = make_settings(tmp_path)
    assert set(PROBLEMS) == {
        LIBRARY_MISSING,
        LIBRARY_EMPTY,
        INDEX_MISSING,
        EMBEDDING_MODEL_MISMATCH,
    }
    for code, problem in PROBLEMS.items():
        text = f"{problem.message} {problem.recovery}"
        assert problem.code == code
        assert text.isascii()
        assert str(tmp_path) not in text and str(settings.data_dir) not in text
        assert TEST_KEY not in text and settings.openai_base_url not in text
    assert "uv run reporttrace-ingest" in PROBLEMS[LIBRARY_MISSING].recovery
    assert "DATA_DIR" in PROBLEMS[LIBRARY_MISSING].recovery
    assert "EMBEDDING_MODEL" in PROBLEMS[EMBEDDING_MODEL_MISMATCH].recovery


def test_a_runtime_without_stores_is_not_ready(tmp_path: Path) -> None:
    runtime = Runtime(make_settings(tmp_path))
    assert not runtime.library_ready and not runtime.questions_ready
    assert runtime.library_built_at is None
    runtime.close()


def _report() -> ReportSpec:
    return ReportSpec(
        "ZZZ", "Test Company Inc.", 2030, (("Item 1", "Business", ("The company sells tests.",)),)
    )
