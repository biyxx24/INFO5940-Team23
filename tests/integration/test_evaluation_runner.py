"""The evaluation runner on the sample library with the scripted model (U4): IT-E-01 to
IT-E-03.

The runtime is built with ``build_runtime``, as the backend builds it; only the chat model
(the recording fake) and the embeddings (the fake) are given. No test reaches a real model.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from reporttrace.agent.context import EvidenceRecord
from reporttrace.agent.live_check import CallBudget, counting_retries
from reporttrace.domain import CheckedAnswer, ErrorEvent, QuestionRequest
from reporttrace.evaluation.metrics import (
    FIGURE_ACCURACY,
    HONEST_GAPS,
    QUOTE_ACCURACY,
    RETRIEVAL,
    figure_difference,
    summarise,
)
from reporttrace.evaluation.question_set import EvalQuestion, load_question_set
from reporttrace.evaluation.report import read_results, write_results
from reporttrace.evaluation.runner import (
    BUDGET_USED_UP,
    BUDGET_USED_UP_DURING,
    NO_FINAL_EVENT,
    EvalResult,
    EvaluationRunner,
    FigureSource,
    library_reason,
    not_sendable,
)
from reporttrace.runtime import Runtime
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.evaluation import (
    FIXTURE,
    FIXTURE_SCRIPTS,
    ITEM1A_25,
    ITEM7_25,
    FakeClock,
    ScriptedBuilder,
    expected,
    fixture_script,
    question,
)
from tests.fakes.library import build_sample_library
from tests.fakes.question_service import (
    GOOD,
    OUTSIDE,
    REV25,
    lookup,
    read,
    read_log,
    sentence,
)
from tests.fakes.recording_model import answer_message, tool_calls

SALES = "Total net sales increased 6% in FY2025."


class Kit:
    """A runtime on the sample library, with the scripted model under a call budget."""

    def __init__(self, tmp_path: Path, items: list[Any], limit: int = 200) -> None:
        library = build_sample_library(tmp_path)
        library.close()
        self.settings = library.settings
        self.builder = ScriptedBuilder(items)
        self.budget = CallBudget(limit)
        self.runtime: Runtime = self.builder(self.settings, self.budget)
        assert self.runtime.questions_ready and self.runtime.problems == ()
        self.clock = FakeClock()

    @property
    def model(self) -> Any:
        return self.builder.model

    def runner(self, *, with_budget: bool = True) -> EvaluationRunner:
        runtime = self.runtime
        assert runtime.service is not None and runtime.registry is not None
        assert runtime.passages is not None and runtime.figures is not None
        assert runtime.companies is not None
        return EvaluationRunner(
            runtime.service,
            runtime.registry,
            runtime.passages,
            runtime.figures,
            runtime.companies,
            clock=self.clock,
            budget=self.budget if with_budget else None,
        )

    def run(self, questions: list[EvalQuestion], **kwargs: Any) -> list[EvalResult]:
        with counting_retries(self.budget):
            return self.runner(**kwargs).run(questions)

    def evidence_ids(self, conversation_id: str | None) -> list[str]:
        assert conversation_id is not None and self.runtime.registry is not None
        conversation = self.runtime.registry.get(conversation_id)
        assert conversation is not None
        return [passage.evidence_id for passage in conversation.evidence.passages()]


@pytest.fixture
def kit(tmp_path: Path) -> Iterator[Any]:
    made: list[Kit] = []

    def make(items: list[Any], limit: int = 200) -> Kit:
        made.append(Kit(tmp_path, items, limit))
        return made[-1]

    yield make
    for item in made:
        item.runtime.close()


def _sample(question_id: str, kind: str = "text", **fields: Any) -> EvalQuestion:
    """A constructed question about the company and a year of the sample library."""
    fields.setdefault("years", (2025,))
    if kind == "figure":
        fields.setdefault("figures", [expected("Revenue", "414530000000", year=2025)])
    return question(question_id, kind, ticker="AAPL", **fields)


def _human_text(call: Any) -> str:
    return "\n".join(str(message.content) for message in call.messages if message.type == "human")


# --- IT-E-01 ----------------------------------------------------------------------------------


def test_it_e_01_the_runner_answers_the_fixture_questions(kit: Any, tmp_path: Path) -> None:
    """IT-E-01: each result has the answer, the seconds, the retrieved sections from the
    evidence record, and its quotes checked; a follow-up uses the conversation of its
    parent."""
    eval_set = load_question_set(FIXTURE)
    made = kit(fixture_script())

    results = made.run(eval_set.questions)

    by_id = {result.question_id: result for result in results}
    assert [result.question_id for result in results] == [
        item.question_id for item in eval_set.questions
    ]
    assert [result.status for result in results] == [*["answered"] * 6, "not_run"]
    for result in results[:6]:
        assert isinstance(result.answer, CheckedAnswer)
        assert result.error is None and result.reason == ""
        # The fake clock moves 1.5 s at each reading: one reading at the call of ``ask``,
        # one at the final event.
        assert result.seconds == 1.5
        assert result.conversation_id
    assert [result.steps for result in results] == [2, 2, 2, 4, 5, 1, 0]

    # A follow-up uses the conversation of its parent; every other question has its own.
    assert by_id["FX-02"].conversation_id == by_id["FX-01"].conversation_id
    assert len({result.conversation_id for result in results[:6]}) == 5
    first_question = eval_set.questions[0].question
    assert first_question in _human_text(made.model.calls[2])  # the first call of FX-02
    assert first_question not in _human_text(made.model.calls[4])  # the first call of FX-03

    # The retrieved sections come from the evidence record, turn by turn.
    assert by_id["FX-01"].retrieved_sections == ["Item 7"]
    assert by_id["FX-02"].retrieved_sections == ["Item 1A"]
    assert made.evidence_ids(by_id["FX-01"].conversation_id) == [ITEM7_25, ITEM1A_25]
    assert by_id["FX-03"].retrieved_sections == []  # a figure lookup retrieves no passage
    assert by_id["FX-05"].retrieved_sections == ["Item 7", "Item 7"]  # one for each year

    # The quote of FX-01 was checked against the stored passage of its evidence ID.
    assert (by_id["FX-01"].quotes_checked, by_id["FX-01"].quotes_matching) == (1, 1)
    assert [(result.quotes_checked, result.quotes_matching) for result in results[1:]] == [
        (0, 0)
    ] * 6

    # What stands behind the figure rows was read while the run was alive.
    assert by_id["FX-03"].figure_sources == (
        FigureSource(
            REV25,
            "filed",
            Decimal("414530000000"),
            "USD",
            ("revenue", "Revenue", "Revenue from Contract with Customer, Excluding Assessed Tax"),
        ),
    )
    (share,) = by_id["FX-04"].figure_sources
    assert (share.source_id, share.kind, share.unit) == ("CALC-001", "calculated", "%")
    assert share.names == ("Net income as a percentage of revenue",)
    assert share.value.quantize(Decimal("0.0001")) == Decimal("24.3770")
    assert [source.value for source in by_id["FX-05"].figure_sources] == [
        Decimal("391035000000"),
        Decimal("414530000000"),
    ]
    for item in eval_set.questions[:6]:
        for wanted in item.expected_figures:
            assert figure_difference(wanted, by_id[item.question_id]) is None

    # One model call for each scripted message, and none for the question that was not run.
    assert len(made.model.calls) == 13 and not made.model.overrun
    assert (made.budget.calls, made.budget.retries, made.budget.refused) == (13, 0, 0)

    # The metrics that the script computes, on the results of this run.
    summary = summarise(eval_set.questions, results, [], test_data=True)
    shown = {metric.name: (metric.value, metric.counted) for metric in summary.metrics}
    assert shown[QUOTE_ACCURACY] == (Decimal("100.00"), 1)
    assert shown[FIGURE_ACCURACY] == (Decimal("100.00"), 4)
    assert shown[RETRIEVAL] == (Decimal("100.00"), 3)
    assert shown[HONEST_GAPS] == (Decimal("100.00"), 1)
    assert summary.missed == []
    assert summary.not_run == [("FX-07", "the library in use does not hold the company ZZZZ")]

    # The results are the same after they were written and read back.
    path = tmp_path / "results.jsonl"
    write_results(results, path, test_data=True)
    assert read_results(path) == results


def test_it_e_01_a_follow_up_counts_only_the_passages_of_its_own_turn(kit: Any) -> None:
    """IT-E-01 (plan, Step 13): earlier evidence of the conversation does not count for the
    retrieval of a follow-up; a passage that the follow-up reads again itself does."""
    asked = [
        _sample("T-1", sections=["Item 7"]),
        # Answers from the passage that the turn of T-1 left in the conversation.
        _sample("T-2", follows="T-1", sections=["Item 7"]),
        # Reads the same section again in its own turn.
        _sample("T-3", follows="T-1", sections=["Item 7"]),
        # Reads another section; the two passages of the earlier turns are not its own.
        _sample("T-4", follows="T-3", sections=["Item 7"]),
    ]
    from_memory = answer_message(make_answer(answer=[sentence(SALES, ITEM7_25, topic="sales")]))
    made = kit(
        [
            *FIXTURE_SCRIPTS["FX-01"](),
            from_memory,
            *FIXTURE_SCRIPTS["FX-01"](),
            *FIXTURE_SCRIPTS["FX-02"](),
        ]
    )

    results = made.run(asked)

    assert [result.status for result in results] == ["answered"] * 4
    assert len({result.conversation_id for result in results}) == 1
    assert [result.retrieved_sections for result in results] == [
        ["Item 7"],
        [],
        ["Item 7"],
        ["Item 1A"],
    ]
    # T-2 did cite the passage of the earlier turn: it is in the evidence, not in its turn.
    answer = results[1].answer
    assert answer is not None and answer.sentences[0].citations == [ITEM7_25]
    assert made.evidence_ids(results[0].conversation_id) == [ITEM7_25, ITEM1A_25]

    summary = summarise(asked, results, [], test_data=True)

    retrieval = summary.metrics[2]
    assert (retrieval.name, retrieval.value, retrieval.counted) == (
        RETRIEVAL,
        Decimal("50.00"),
        4,
    )
    missed = [item for item in summary.missed if item.metric == RETRIEVAL]
    assert [item.question_id for item in missed] == ["T-2", "T-4"]
    assert missed[0].facts == (
        "no retrieved passage comes from the expected section (Item 7); retrieved in the turn "
        "of this question: no passage. Passages that only earlier turns of the conversation "
        "retrieved are not counted"
    )
    assert "retrieved in the turn of this question: Item 1A." in missed[1].facts


def test_it_e_01_a_quote_is_checked_against_the_stored_passage(kit: Any) -> None:
    """IT-E-01: the runner compares each quote with the passage that the library stores for
    its evidence ID, not with the answer."""
    made = kit(FIXTURE_SCRIPTS["FX-01"]())
    runner = made.runner()
    stored = made.runtime.passages.get(ITEM7_25)

    class OtherText:
        """A passage store whose text for the ID no longer holds the quote."""

        def get(self, evidence_id: str) -> Any:
            assert evidence_id == ITEM7_25
            return type(stored)(**{**stored.__dict__, "text": "Another text."})

    class Gone:
        def get(self, evidence_id: str) -> Any:
            return None

    (found,) = runner.run([_sample("T-1")])
    assert (found.quotes_checked, found.quotes_matching) == (1, 1)

    for store in (OtherText(), Gone()):
        again = kit(FIXTURE_SCRIPTS["FX-01"]())
        runtime = again.runtime
        changed = EvaluationRunner(
            runtime.service, runtime.registry, store, runtime.figures, runtime.companies
        )
        (result,) = changed.run([_sample("T-1")])
        assert result.status == "answered"
        assert (result.quotes_checked, result.quotes_matching) == (1, 0)
        assert result.seconds is not None and result.seconds >= 0  # the real clock


# --- IT-E-02 ----------------------------------------------------------------------------------


def test_it_e_02_an_error_is_kept_and_the_run_goes_on(kit: Any) -> None:
    """IT-E-02: an error event is kept in its result and the run goes on with the next
    question; the evidence of the failed turn counts for nobody."""
    asked = [
        _sample("E-1", sections=["Item 7"]),
        _sample("E-2", follows="E-1", sections=["Item 1A"]),
        _sample("E-3", follows="E-2"),
        _sample("E-4", follows="E-1", sections=["Item 1A"]),
        _sample("E-5", "unanswerable"),
    ]
    from_memory = answer_message(make_answer(answer=[sentence(SALES, ITEM7_25, topic="sales")]))
    made = kit(
        [
            *FIXTURE_SCRIPTS["FX-01"](),
            tool_calls(read("Item 1A", 2025)),
            RuntimeError("the model is down"),
            from_memory,
            answer_message(OUTSIDE),
        ]
    )

    results = made.run(asked)

    assert [result.status for result in results] == [
        "answered",
        "error",
        "not_run",
        "answered",
        "answered",
    ]
    failed = results[1]
    assert isinstance(failed.error, ErrorEvent)
    assert (failed.error.code, failed.failure) == ("MODEL_ERROR", "MODEL_ERROR")
    assert failed.answer is None and failed.reason == ""
    assert failed.conversation_id == results[0].conversation_id
    assert failed.seconds == 1.5
    assert failed.steps == len(failed.error.steps) == 1  # the read that the turn made
    assert failed.retrieved_sections == [] and failed.figure_sources == ()
    assert "the model is down" not in failed.error.message

    # The follow-up of the failed question is not sent, and it says why.
    assert results[2].reason == "the question it follows (E-2) ended with an error"
    assert (results[2].conversation_id, results[2].seconds) == (None, None)

    # The run went on: E-4 in the conversation of E-1, E-5 in a new one.
    assert results[3].conversation_id == results[0].conversation_id
    assert results[4].conversation_id not in (None, results[0].conversation_id)
    # The service put the evidence back as it was before the failed turn: the passage that
    # the turn of E-2 read is gone, and E-4 retrieved nothing itself.
    assert made.evidence_ids(results[0].conversation_id) == [ITEM7_25]
    assert results[3].retrieved_sections == []
    assert len(made.model.calls) == 6 and not made.model.overrun

    summary = summarise(asked, results, [], test_data=True)

    retrieval = summary.metrics[2]
    assert (retrieval.value, retrieval.counted) == (Decimal("33.33"), 3)
    listed = [(item.question_id, item.metric) for item in summary.missed]
    assert ("E-2", RETRIEVAL) in listed and ("E-4", RETRIEVAL) in listed
    assert any("MODEL_ERROR" in item.facts for item in summary.missed if item.question_id == "E-2")
    assert summary.not_run == [("E-3", "the question it follows (E-2) ended with an error")]


def test_it_e_02_the_log_of_the_run_holds_every_question_that_was_sent(kit: Any) -> None:
    """IT-E-02: the service wrote one line of the run log for each question that was sent,
    the failed one included, and none for a question that was not run."""
    asked = [_sample("E-1"), _sample("E-2", "figure"), _sample("E-3", follows="E-1")]
    made = kit([RuntimeError("down"), tool_calls(lookup("revenue", 2025)), answer_message(GOOD)])

    results = made.run(asked)

    assert [result.status for result in results] == ["error", "answered", "not_run"]
    lines = read_log(made.settings.logs_dir)
    assert [line["status"] for line in lines] == ["error", "answered"]
    assert [line["conversation_id"] for line in lines] == [
        results[0].conversation_id,
        results[1].conversation_id,
    ]


class _Service:
    """A question service that a test scripts directly, to reach what the real one never
    does: it raises, or it ends without a final event."""

    def __init__(self, behaviour: Any) -> None:
        self.behaviour = behaviour
        self.requests: list[QuestionRequest] = []

    def ask(self, request: QuestionRequest) -> Iterator[Any]:
        self.requests.append(request)
        return self.behaviour(request)


def test_it_e_02_a_service_that_breaks_its_promise_does_not_end_the_run(kit: Any) -> None:
    """IT-E-02: the service promises a final event and no exception. If it ever raises, or
    ends without a final event, the question is an error and the run goes on."""
    made = kit([])
    runtime = made.runtime

    def raises(request: QuestionRequest) -> Iterator[Any]:
        raise OSError("the disk is gone")
        yield  # pragma: no cover

    def silent(request: QuestionRequest) -> Iterator[Any]:
        return iter(())

    for behaviour, reason in (
        (raises, "the question service raised OSError"),
        (silent, NO_FINAL_EVENT),
    ):
        service = _Service(behaviour)
        runner = EvaluationRunner(
            service,  # type: ignore[arg-type]
            runtime.registry,
            runtime.passages,
            runtime.figures,
            runtime.companies,
            clock=FakeClock(2.0),
        )

        results = runner.run([_sample("E-1"), _sample("E-2")])

        assert [result.status for result in results] == ["error", "error"]
        assert [result.reason for result in results] == [reason, reason]
        assert [result.failure for result in results] == [reason, reason]
        assert all(result.error is None and result.seconds == 2.0 for result in results)
        assert [request.question for request in service.requests] == [
            "An invented question?",
            "An invented question?",
        ]
        assert [request.conversation_id for request in service.requests] == [None, None]


def test_it_e_02_an_answer_whose_conversation_is_gone_has_no_details(kit: Any) -> None:
    """IT-E-02: when the registry no longer holds the conversation, the answer is kept and
    there are no retrieved sections and no sources; it is not an error."""
    made = kit(
        [tool_calls(lookup("revenue", 2025)), answer_message(GOOD), *FIXTURE_SCRIPTS["FX-02"]()]
    )
    runtime = made.runtime

    class Forgetful:
        def get(self, conversation_id: str) -> None:
            return None

    runner = EvaluationRunner(
        runtime.service,
        Forgetful(),  # type: ignore[arg-type]
        runtime.passages,
        runtime.figures,
        runtime.companies,
    )

    result, follow_up = runner.run(
        [_sample("E-1", "figure"), _sample("E-2", follows="E-1", sections=["Item 1A"])]
    )

    assert result.status == "answered" and result.answer is not None
    assert result.retrieved_sections == []
    # The stored value of the filed figure still comes from the library.
    assert [source.source_id for source in result.figure_sources] == [REV25]
    # The follow-up was answered in the conversation of its parent; without the evidence
    # record nothing can be said about what it retrieved, so nothing is counted.
    assert follow_up.status == "answered"
    assert follow_up.conversation_id == result.conversation_id
    assert follow_up.retrieved_sections == []


def test_it_e_02_a_figure_that_the_library_no_longer_holds_has_no_source(kit: Any) -> None:
    """IT-E-02: a figure ID without a stored value gets no source, so the metric says that
    the library holds no value for it."""
    made = kit([tool_calls(lookup("revenue", 2025)), answer_message(GOOD)])
    runtime = made.runtime

    class Emptied:
        def get(self, figure_id: str) -> None:
            return None

        def line_item_labels(self) -> dict[str, str]:
            return {}

    runner = EvaluationRunner(
        runtime.service,
        runtime.registry,
        runtime.passages,
        Emptied(),  # type: ignore[arg-type]
        runtime.companies,
    )
    asked = _sample("E-1", "figure")

    (result,) = runner.run([asked])

    assert result.status == "answered" and result.figure_sources == ()
    assert result.answer is not None and len(result.answer.figures) == 1


def test_it_e_02_a_calculation_that_the_record_no_longer_holds_has_no_source(kit: Any) -> None:
    """IT-E-02: a calculation that is not in the evidence record gets no source, so the
    metric says that the record holds no value for it."""
    made = kit(FIXTURE_SCRIPTS["FX-04"]())
    runtime = made.runtime

    class EmptyRecord:
        def get(self, conversation_id: str) -> Any:
            return SimpleNamespace(evidence=EvidenceRecord())

    runner = EvaluationRunner(
        runtime.service,
        EmptyRecord(),  # type: ignore[arg-type]
        runtime.passages,
        runtime.figures,
        runtime.companies,
    )
    share = expected("Net income as a percentage of revenue", "24.4", "%", "calculated", 2025)

    (result,) = runner.run([_sample("E-1", "figure", figures=[share])])

    assert result.status == "answered" and result.figure_sources == ()
    assert figure_difference(share, result) == "the evidence record holds no value for CALC-001"


def test_it_e_01_a_figure_that_the_report_states_is_compared_as_a_quoted_figure(kit: Any) -> None:
    """IT-E-01: a quoted figure has no stored value; it is compared by its characters in the
    quoted text, with the unit written there, and under the label of the row."""
    stated = sentence(SALES, ITEM7_25, topic="net sales")
    row = make_figure("Net sales change", ITEM7_25, quoted_text="increased 6% or $23.5 billion")
    made = kit(
        [
            tool_calls(read("Item 7", 2025)),
            answer_message(make_answer(answer=[stated], figures=[row])),
        ]
    )
    wanted = [
        expected("Net sales change", "23.5", "USD billion", "quoted", 2025),
        expected("Net sales change", "6", "%", "quoted", 2025),
        expected("Net sales change", "23.5", "USD million", "quoted", 2025),
        expected("Net sales change", "23", "USD billion", "quoted", 2025),
        expected("Net sales change", "23.5", "USD billion", "quoted", 2024),
        expected("Services change", "23.5", "USD billion", "quoted", 2025),
        expected("Net sales change", "23.5", "USD billion", "filed", 2025),
    ]
    asked = _sample("G-1", "figure", figures=wanted, sections=["Item 7"])

    (result,) = made.run([asked])

    assert result.status == "answered" and result.answer is not None
    (shown,) = result.answer.figures
    assert shown.quoted and (shown.source_id, shown.fiscal_year) == (ITEM7_25, 2025)
    assert result.figure_sources == ()  # a quoted figure has no stored value behind it
    differences = [figure_difference(item, result) for item in wanted]
    assert differences[:2] == [None, None]
    assert differences[2] is not None and differences[2].startswith("the unit differs: ")
    assert differences[3] is not None and "does not show the characters 23" in differences[3]
    assert differences[4] == (
        "the answer gives no quoted figure for FY2024; it gives one for FY2025"
    )
    assert differences[5] is not None and differences[5].startswith(
        "the expected label names no quoted figure of FY2025 in the answer"
    )
    assert differences[6] == "the answer gives no filed figure"
    summary = summarise([asked], [result], [], test_data=True)
    figures = summary.metrics[1]
    assert (figures.name, figures.value, figures.counted) == (FIGURE_ACCURACY, Decimal("28.57"), 7)


def test_it_e_02_on_result_is_called_as_each_question_ends(kit: Any) -> None:
    """IT-E-02: the caller gets each result before the next question starts, so a run that
    is interrupted keeps what it has."""
    made = kit([RuntimeError("down"), answer_message(OUTSIDE)])
    seen: list[tuple[str, str, int]] = []

    results = made.runner().run(
        [_sample("E-1"), _sample("E-2", "unanswerable"), question("E-3", ticker="ZZZZ")],
        lambda result: seen.append((result.question_id, result.status, len(made.model.calls))),
    )

    assert seen == [("E-1", "error", 1), ("E-2", "answered", 2), ("E-3", "not_run", 2)]
    assert [result.question_id for result in results] == ["E-1", "E-2", "E-3"]


# --- IT-E-03 ----------------------------------------------------------------------------------


def test_it_e_03_a_question_that_the_library_does_not_hold_is_not_sent(kit: Any) -> None:
    """IT-E-03: a company or a year that the library does not hold is not sent; the result
    says "not run" with the reason, and it counts in no metric."""
    fixture = load_question_set(FIXTURE)
    asked = [
        fixture.questions[6],  # the invented ticker ZZZZ
        _sample("Y-1", years=(2023,), sections=["Item 7"]),
        _sample("Y-2", "comparison", years=(2022, 2025, 2023)),
        _sample("Y-3", follows="Y-1", years=(2023,)),
        _sample("Y-4", "unanswerable", years=(2024,)),
    ]
    made = kit([answer_message(OUTSIDE)])

    results = made.run(asked)

    assert [result.status for result in results] == [*["not_run"] * 4, "answered"]
    assert [result.reason for result in results[:4]] == [
        "the library in use does not hold the company ZZZZ",
        "the library in use does not hold FY2023 of AAPL",
        "the library in use does not hold FY2022, FY2023 of AAPL",
        "the library in use does not hold FY2023 of AAPL",
    ]
    for result in results[:4]:
        assert result.answer is None and result.error is None
        assert (result.conversation_id, result.seconds, result.steps) == (None, None, 0)
        assert not result.was_run
    # Only the one question that the library holds reached the model.
    assert len(made.model.calls) == 1 and made.budget.calls == 1
    assert len(read_log(made.settings.logs_dir)) == 1

    summary = summarise(asked, results, [], test_data=True)

    assert summary.not_run == [(result.question_id, result.reason) for result in results[:4]]
    assert summary.missed == []
    retrieval, gaps = summary.metrics[2], summary.metrics[3]
    assert (retrieval.value, retrieval.state, retrieval.counted) == (None, "not available", 0)
    assert (gaps.value, gaps.counted) == (Decimal("100.00"), 1)


def test_it_e_03_nothing_is_sent_when_no_question_can_run(kit: Any) -> None:
    """IT-E-03: with no question that the library holds, the model is never called."""
    made = kit([])
    asked = [question("N-1", ticker="ZZZZ"), _sample("N-2", years=(2023,))]

    results = made.run(asked)

    assert [result.status for result in results] == ["not_run", "not_run"]
    assert made.model.calls == [] and made.budget.used == 0
    assert read_log(made.settings.logs_dir) == []


def test_it_e_03_the_reasons_are_known_before_any_model_call(kit: Any) -> None:
    """IT-E-03: ``not_sendable`` gives the same reasons without a run, and also names a
    follow-up whose parent cannot run or is not part of the run."""
    made = kit([])
    companies = made.runtime.companies
    held = _sample("S-1")
    asked = [
        held,
        question("S-2", ticker="ZZZZ"),
        _sample("S-3", years=(2023,)),
        _sample("S-4", follows="S-3", years=(2023,)),
        _sample("S-5", follows="S-1"),
        _sample("S-6", follows="S-0"),
        question("S-7", ticker="ZZZZ", follows="S-2"),
        _sample("S-8", follows="S-6"),
    ]

    assert library_reason(held, companies) is None
    assert not_sendable(asked, companies) == {
        "S-2": "the library in use does not hold the company ZZZZ",
        "S-3": "the library in use does not hold FY2023 of AAPL",
        "S-4": "the library in use does not hold FY2023 of AAPL",
        "S-6": "the question it follows (S-0) is not part of this run",
        "S-7": "the library in use does not hold the company ZZZZ",
        "S-8": "the question it follows (S-6) cannot be run",
    }
    held_follow_up = [_sample("P-1", years=(2024,)), _sample("P-2", follows="P-1", years=(2024,))]
    assert not_sendable(held_follow_up, companies) == {}
    blocked = [question("B-1", ticker="ZZZZ"), _sample("B-2"), _sample("B-3", follows="B-2")]
    assert not_sendable(blocked, companies) == {
        "B-1": "the library in use does not hold the company ZZZZ"
    }
    assert made.model.calls == []


def test_it_e_03_a_follow_up_without_its_parent_is_not_sent(kit: Any) -> None:
    """IT-E-03: a follow-up needs the conversation of its parent. When the parent is not
    part of the run, or was not run, the follow-up is not sent."""
    made = kit([])
    asked = [
        _sample("F-2", follows="F-1"),
        question("F-3", ticker="ZZZZ"),
        question("F-4", ticker="ZZZZ", follows="F-3"),
        _sample("F-5", years=(2023,)),
        _sample("F-6", follows="F-5"),
    ]

    results = made.run(asked)

    assert [result.status for result in results] == ["not_run"] * 5
    assert results[0].reason == "the question it follows (F-1) is not part of this run"
    assert results[4].reason == "the question it follows (F-5) was not run"
    assert made.model.calls == []


# --- The budget of model requests (BR-U4-110) -------------------------------------------------


def test_the_run_stops_sending_when_the_budget_is_used_up(kit: Any) -> None:
    """IT-E-03 (BR-U4-110): a question that would start beyond the budget is not sent; a
    question that the budget stopped half way counts in no metric and keeps its event."""
    asked = [
        _sample("B-1", "figure"),
        _sample("B-2", "figure"),
        _sample("B-3", "unanswerable"),
        _sample("B-4", follows="B-2"),
    ]
    script = [tool_calls(lookup("revenue", 2025)), answer_message(GOOD)]
    # Three calls: two for B-1, one for B-2; the second call of B-2 is refused.
    made = kit([*script, *script, answer_message(OUTSIDE)], limit=3)

    results = made.run(asked)

    assert [result.status for result in results] == ["answered", "not_run", "not_run", "not_run"]
    stopped = results[1]
    assert stopped.reason == f"{BUDGET_USED_UP_DURING} (MODEL_ERROR)"
    assert isinstance(stopped.error, ErrorEvent) and stopped.error.code == "MODEL_ERROR"
    assert stopped.conversation_id == stopped.error.conversation_id
    assert (stopped.seconds, stopped.answer) == (None, None)
    assert results[2].reason == BUDGET_USED_UP
    assert results[3].reason == "the question it follows (B-2) was not run"
    # The refused call was never sent: the model saw three calls, and the budget says so.
    assert len(made.model.calls) == 3
    assert (made.budget.calls, made.budget.refused, made.budget.left()) == (3, 1, 0)

    summary = summarise(asked, results, [], test_data=True)

    assert [question_id for question_id, _reason in summary.not_run] == ["B-2", "B-3", "B-4"]
    assert summary.missed == []


def test_a_model_error_inside_the_budget_is_an_error_of_the_product(kit: Any) -> None:
    """IT-E-02: with calls left in the budget, a failed model call is an error that counts,
    not a question that was "not run"."""
    made = kit([RuntimeError("down"), answer_message(OUTSIDE)], limit=5)

    results = made.run([_sample("B-1"), _sample("B-2", "unanswerable")])

    assert [result.status for result in results] == ["error", "answered"]
    assert made.budget.refused == 0


def test_a_runner_without_a_budget_sends_every_question(kit: Any) -> None:
    """IT-E-01: the budget is optional for the runner; the command line always gives one."""
    made = kit([answer_message(OUTSIDE), answer_message(OUTSIDE)], limit=1)
    # The model itself is under the budget of one call, so the second call is refused there;
    # a runner that does not know the budget records it as the error it sees.
    results = made.run(
        [_sample("B-1", "unanswerable"), _sample("B-2", "unanswerable")], with_budget=False
    )

    assert [result.status for result in results] == ["answered", "error"]
    assert results[1].failure == "MODEL_ERROR"


def test_a_calculation_that_does_not_fit_an_expected_label_carries_no_name(kit: Any) -> None:
    """IT-E-01: the names of a calculated source are the expected labels that fit the
    calculation by the rule of the answer check; another label is not among them."""
    asked = _sample(
        "C-1",
        "figure",
        figures=[
            expected("Net income as a percentage of revenue", "24.4", "%", "calculated", 2025),
            expected("Revenue growth", "24.4", "%", "calculated", 2025),
            expected("Revenue", "414530000000", "USD", "filed", 2025),
        ],
    )
    made = kit(FIXTURE_SCRIPTS["FX-04"]())

    (result,) = made.run([asked])

    assert result.status == "answered"
    (source,) = result.figure_sources
    assert source.names == ("Net income as a percentage of revenue",)
    differences = [figure_difference(wanted, result) for wanted in asked.expected_figures]
    assert differences[0] is None
    assert (
        differences[1] is not None
        and "expected label names no calculated figure" in (differences[1])
    )
    # The answer shows no filed figure row, although the turn looked revenue up.
    assert differences[2] == "the answer gives no filed figure"
