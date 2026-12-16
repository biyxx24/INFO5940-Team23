"""The live check without a network (UT-V1, UT-V2). No test calls the real model."""

from __future__ import annotations

import io
import json
import logging
from pathlib import Path
from typing import Any

import pytest

from reporttrace.agent import live_check
from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.factory import new_checkpointer
from reporttrace.agent.live_check import (
    COMPARISON_QUESTION,
    DEFAULT_CASES,
    OUT_OF_SCOPE_QUESTION,
    RETRY_LOGGER,
    SINGLE_YEAR_QUESTION,
    BudgetUsedUp,
    CallBudget,
    LiveCase,
    LiveCheckUnavailable,
    LiveRuntime,
    attach_budget,
    build_runtime,
    counting_retries,
    load_cases,
    main,
    resolve_selection,
    source_lines,
)
from reporttrace.agent.run_log import RunLogWriter
from reporttrace.agent.service import QuestionService
from reporttrace.domain import AnswerSentence, CheckedAnswer, Selection
from tests.conftest import TEST_KEY, make_settings
from tests.fakes.answers import make_figure
from tests.fakes.library import SampleLibrary
from tests.fakes.question_service import GOOD, OUTSIDE, lookup, read_log, search
from tests.fakes.recording_model import (
    RecordingModel,
    answer_message,
    recording_model,
    tool_calls,
)

ALL_ANSWERED = [
    tool_calls(lookup("revenue", 2025), search("gross margin", 2025)),
    answer_message(GOOD, tokens=(900, 60)),  # single-year
    tool_calls(lookup("revenue", 2024), lookup("revenue", 2025)),
    answer_message(GOOD),  # comparison
    answer_message(OUTSIDE),  # out-of-scope
    tool_calls(lookup("revenue", 2025), lookup("revenue", 2024)),
    answer_message(GOOD),  # limit: the second call is blocked
]


class Fake:
    """A runtime on the sample library with the recording fake in place of the model."""

    def __init__(self, library: SampleLibrary, items: list[Any], tmp_path: Path) -> None:
        self.library = library
        self.model: RecordingModel = recording_model(items)
        self.log_dir = tmp_path / "logs"
        self.budget: CallBudget | None = None
        self.closed = False

    def build(self, budget: CallBudget) -> LiveRuntime:
        self.budget = budget
        attach_budget(self.model, budget)
        checkpointer = new_checkpointer()
        registry = ConversationRegistry(checkpointer)
        run_log = RunLogWriter(self.log_dir, secrets=[TEST_KEY])
        library = self.library

        def service_for(tool_call_limit: int) -> QuestionService:
            return QuestionService(
                self.model,
                library.index,
                library.passages,
                library.figures,
                library.companies,
                registry,
                run_log,
                checkpointer,
                model_name="fake-model",
                tool_call_limit=tool_call_limit,
            )

        def close() -> None:
            self.closed = True

        return LiveRuntime(
            library.companies, library.passages, service_for, self.log_dir, (TEST_KEY,), close
        )


def run(fake: Fake, *arguments: str) -> tuple[int, str]:
    out = io.StringIO()
    code = main(["--confirm-live", *arguments], build=fake.build, out=out)
    return code, out.getvalue()


# UT-V1 ---------------------------------------------------------------------------------


def test_without_the_flag_nothing_is_built_and_the_questions_are_named() -> None:
    def never(budget: CallBudget) -> LiveRuntime:
        raise AssertionError("nothing may be built without --confirm-live")

    out = io.StringIO()
    assert main([], build=never, out=out) == 0
    text = out.getvalue()
    assert "Nothing was called." in text and "--confirm-live" in text
    for question in (SINGLE_YEAR_QUESTION, COMPARISON_QUESTION, OUT_OF_SCOPE_QUESTION):
        assert question in text
    assert "at most 30 model calls" in text and "tool-call limit 1" in text
    # the three questions of BR-U3-66, and the comparison once more with a limit of 1
    assert [case.name for case in DEFAULT_CASES] == [
        "single-year",
        "comparison",
        "out-of-scope",
        "limit",
    ]
    assert DEFAULT_CASES[3].questions == DEFAULT_CASES[1].questions


def test_the_plan_names_the_cases_of_a_file(tmp_path: Path) -> None:
    path = tmp_path / "cases.json"
    cases = [{"name": "wmt", "ticker": "WMT", "fiscal_years": [2025], "questions": ["Q one?"]}]
    path.write_text(json.dumps(cases), encoding="utf-8")
    out = io.StringIO()
    assert main(["--cases", str(path), "--max-model-calls", "7"], out=out) == 0
    assert "- wmt: WMT, FY2025, tool-call limit 10" in out.getvalue()
    assert "Q one?" in out.getvalue() and "at most 7 model calls" in out.getvalue()


# UT-V2 ---------------------------------------------------------------------------------


def test_the_questions_are_asked_and_the_events_are_printed(
    library: SampleLibrary, tmp_path: Path
) -> None:
    fake = Fake(library, ALL_ANSWERED, tmp_path)
    code, text = run(fake)

    assert code == 0 and fake.closed
    assert text.count("Question: ") == 4 and "Answered: 4 of 4 questions." in text
    assert "=== Case single-year: AAPL, tool-call limit 10 ===" in text
    assert "Selection: FY2025" in text and "Selection: FY2024, FY2025" in text
    # the steps as they happened, the shown answer, the check, the counts, and the tokens
    assert "step 1 [figure_lookup] at " in text and "Retrieving reported revenue" in text
    assert "[answer_check]" in text and "[Checked answer shown to the user]" in text
    assert "Revenue was $414.5 billion in FY2025. [AAPL-FIG-REV-FY2025-R2025]" in text
    assert "find_financial_data" in text and "-> ok, 1 IDs" in text
    assert "Check 1: passed" in text and "Tokens: 900 in, 60 out, 960 in all." in text
    assert "Counts: 2 tool calls run, 0 repeated, 0 blocked, budget used 2" in text
    # the limit case blocks a call, and the next request has no tools (BR-U3-68)
    assert "-> blocked" in text and "[limit_reached]" in text
    assert "BR-U3-9: after a blocked call, the provider accepted a request" in text
    assert fake.model.calls[-1].tools == []
    # every model call was counted, and one line was written for each question
    assert fake.budget is not None and (fake.budget.calls, fake.budget.retries) == (7, 0)
    assert "Model calls: 7; retries of the API client: 0; in all 7 of 30" in text
    assert len(read_log(fake.log_dir)) == 4
    assert TEST_KEY not in text


def test_the_exit_code_follows_the_results(library: SampleLibrary, tmp_path: Path) -> None:
    items = [RuntimeError(f"down {TEST_KEY}"), *ALL_ANSWERED[2:]]
    fake = Fake(library, items, tmp_path)
    code, text = run(fake)

    # the failure is printed with its code, and the next question is asked
    assert code == 1 and "Error MODEL_ERROR: The AI service did not respond" in text
    assert "Answered: 3 of 4 questions." in text and "single-year: error MODEL_ERROR" in text
    assert "Logged error: RuntimeError: down ***" in text and TEST_KEY not in text


def test_a_call_beyond_the_budget_is_refused_before_it_is_sent(
    library: SampleLibrary, tmp_path: Path
) -> None:
    fake = Fake(library, ALL_ANSWERED, tmp_path)
    code, text = run(fake, "--max-model-calls", "3")

    assert code == 1 and fake.budget is not None
    assert (fake.budget.used, fake.budget.refused) == (3, 1)
    # the model was reached three times only; the fourth call never got to it
    assert len(fake.model.calls) == 3
    assert "comparison: error MODEL_ERROR" in text and "BudgetUsedUp" in text
    assert text.count("Not run, the budget of model calls is used up") == 2
    assert "in all 3 of 3; refused beyond the budget: 1." in text


def test_a_case_that_the_library_does_not_hold_is_not_run(
    library: SampleLibrary, tmp_path: Path
) -> None:
    path = tmp_path / "cases.json"
    cases = [
        {"name": "other", "ticker": "WMT", "fiscal_years": [2025], "questions": ["Q?"]},
        {"name": "two-turns", "ticker": "AAPL", "latest_years": 2, "questions": ["A?", "B?"]},
    ]
    path.write_text(json.dumps(cases), encoding="utf-8")
    fake = Fake(library, [answer_message(OUTSIDE), answer_message(OUTSIDE)], tmp_path)
    code, text = run(fake, "--cases", str(path))

    assert code == 1 and "Not run: the library does not hold the company and years" in text
    assert "Answered: 2 of 3 questions." in text
    # the two questions of one case are one conversation
    first, second = read_log(fake.log_dir)
    assert first["conversation_id"] == second["conversation_id"]
    assert [message.type for message in fake.model.calls[1].messages] == [
        "system",
        "human",
        "ai",
        "human",
    ]


# The budget -----------------------------------------------------------------------------


def test_the_budget_counts_calls_and_retries() -> None:
    budget = CallBudget(3)
    budget.take()
    budget.take(retry=True)
    budget.take()
    assert (budget.calls, budget.retries, budget.used, budget.left()) == (2, 1, 3, 0)
    with pytest.raises(BudgetUsedUp, match="3 model calls"):
        budget.take()
    with pytest.raises(BudgetUsedUp):
        budget.take(retry=True)
    assert (budget.used, budget.refused) == (3, 2)
    assert CallBudget(-5).limit == 0


def test_the_retries_of_the_api_client_are_counted_and_refused() -> None:
    client_log = logging.getLogger(RETRY_LOGGER)
    level, handlers = client_log.level, list(client_log.handlers)
    budget = CallBudget(2)
    with counting_retries(budget):
        client_log.info("Retrying request in %f seconds (retry %i of %s)", 0.5, 1, 2)
        client_log.info("HTTP Response: 200")  # another line of the client is not a retry
        assert (budget.calls, budget.retries) == (0, 1)
        budget.take()
        # a retry beyond the budget raises where the client announces it, before it sends
        with pytest.raises(BudgetUsedUp):
            client_log.info("Retrying request in %f seconds (retry %i of %s)", 1.0, 2, 2)
    assert (budget.used, budget.refused) == (2, 1)
    # afterwards the logger is as it was, and nothing is counted any more
    assert client_log.level == level and client_log.handlers == handlers
    client_log.info("Retrying request in %f seconds (retry %i of %s)", 0.5, 1, 2)
    assert budget.refused == 1


# The cases ------------------------------------------------------------------------------


def test_cases_are_read_from_a_file(tmp_path: Path) -> None:
    path = tmp_path / "cases.json"
    data = [
        {
            "name": "nvda",
            "ticker": "NVDA",
            "fiscal_years": [2024, 2025],
            "questions": ["One?", "Two?"],
            "tool_call_limit": 2,
        },
        {"ticker": "AAPL", "latest_years": 2, "questions": ["Three?"]},
    ]
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_cases(path) == [
        LiveCase("nvda", "NVDA", ("One?", "Two?"), (2024, 2025), 1, 2),
        LiveCase("case-2", "AAPL", ("Three?",), (), 2, 10),
    ]


@pytest.mark.parametrize(
    "data",
    [
        {},
        [],
        ["text"],
        [{"ticker": "AAPL"}],
        [{"ticker": "AAPL", "questions": [1]}],
        [{"ticker": "AAPL", "questions": ["Q?"], "fiscal_years": ["2025"]}],
        [{"ticker": "AAPL", "questions": ["Q?"], "latest_years": 0}],
        [{"ticker": "AAPL", "questions": ["Q?"], "tool_call_limit": True}],
    ],
)
def test_a_bad_cases_file_stops_the_check(data: object, tmp_path: Path) -> None:
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_cases(path)
    out = io.StringIO()
    assert main(["--confirm-live", "--cases", str(path)], out=out) == 2
    assert "The cases file cannot be used" in out.getvalue()
    assert main(["--cases", str(tmp_path / "missing.json")], out=out) == 2


def test_the_selection_of_a_case_comes_from_the_library(library: SampleLibrary) -> None:
    companies = library.companies
    assert resolve_selection(LiveCase("a", "AAPL", ("Q?",)), companies) == Selection(
        "AAPL", (2025,)
    )
    two = LiveCase("b", "AAPL", ("Q?",), latest_years=2)
    assert resolve_selection(two, companies) == Selection("AAPL", (2024, 2025))
    given = LiveCase("c", "AAPL", ("Q?",), fiscal_years=(2025, 2024))
    assert resolve_selection(given, companies) == Selection("AAPL", (2024, 2025))
    # years or companies that the library does not hold give no selection
    for case in (
        LiveCase("d", "AAPL", ("Q?",), fiscal_years=(2023,)),
        LiveCase("e", "AAPL", ("Q?",), latest_years=3),
        LiveCase("f", "WMT", ("Q?",)),
        LiveCase("g", "not a ticker", ("Q?",), fiscal_years=(2025,)),
    ):
        assert resolve_selection(case, companies) is None


def test_the_cited_passages_are_listed_with_their_place(library: SampleLibrary) -> None:
    passage = library.passages.get("AAPL-FY2025-ITEM7-0000")
    assert passage is not None
    sentence = AnswerSentence("Net sales rose.", [passage.evidence_id, "AAPL-FY2025-NONE-9"], "x")
    answer = CheckedAnswer([sentence, sentence], [], [], [], [], [], "answered", [])
    lines = source_lines(answer, library.passages)
    assert lines == [
        "Cited passages:",
        f"- AAPL-FY2025-ITEM7-0000: {passage.section}, FY2025, {passage.filing_url}",
    ]
    figures_only = CheckedAnswer([], [], [], [], [], [], "outside_reports", [])
    assert source_lines(figures_only, library.passages) == []
    assert make_figure("Revenue", "AAPL-FIG-REV-FY2025-R2025").source_id not in " ".join(lines)


# Building the real parts, without calling them --------------------------------------------


def test_the_real_parts_are_built_without_a_call(library: SampleLibrary) -> None:
    budget = CallBudget(5)
    runtime = build_runtime(budget, library.settings)
    try:
        assert [company.ticker for company in runtime.companies.list_companies()] == ["AAPL"]
        assert isinstance(runtime.service_for(1), QuestionService)
        assert runtime.log_dir == library.settings.logs_dir
        # the secrets that are scrubbed from everything printed and logged
        assert TEST_KEY in runtime.secrets and len(runtime.secrets) == 3
    finally:
        runtime.close()
    assert budget.used == 0


def test_a_missing_library_or_setting_is_named_without_a_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(tmp_path)
    with pytest.raises(LiveCheckUnavailable) as missing:
        build_runtime(CallBudget(1), settings)
    assert "report library was not found" in str(missing.value)
    assert str(tmp_path) not in str(missing.value) and TEST_KEY not in str(missing.value)

    def no_settings() -> None:
        raise live_check.SettingsError("Invalid settings: OPENAI_API_KEY is missing.")

    monkeypatch.setattr(live_check, "load_settings", no_settings)
    out = io.StringIO()
    assert main(["--confirm-live"], out=out) == 2
    assert out.getvalue().strip() == "Invalid settings: OPENAI_API_KEY is missing."
