"""The evaluation question set and its loader (U4): UT-E-01 to UT-E-05.

Every name of an author or a checker here is invented ("Test Author A", "Test Checker B").
"""

from __future__ import annotations

import copy
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from reporttrace.evaluation.question_set import (
    KINDS,
    REGRESSION_SCENARIOS,
    REQUIRED_BY_KIND,
    TEST_DATA_NOTICE,
    EvalQuestion,
    EvalSet,
    ExpectedFigure,
    KindCount,
    QuestionSetError,
    author_counts,
    checker_counts,
    describe_set,
    kind_counts,
    load_question_set,
    not_verified,
    scenario_questions,
)
from tests.fakes.evaluation import FIXTURE, full_set, question


def _raw() -> dict[str, Any]:
    """A valid set of three questions about an invented company, as a member would write it."""
    return {
        "version": 3,
        "questions": [
            {
                "question_id": "Q-1",
                "kind": "text",
                "ticker": "TEST",
                "fiscal_years": [2032],
                "question": "An invented question?",
                "expected_sections": ["Item 7", "Item 8, Note 12"],
                "reference_answer": "An invented reference answer.",
                "tags": ["follow-up"],
                "author": "Test Author A",
                "checked_by": "Test Checker B",
                "checked_on": "2026-01-02",
            },
            {
                "question_id": "Q-2",
                "kind": "figure",
                "ticker": "TEST",
                "fiscal_years": [2032],
                "question": "An invented follow-up?",
                "follows": "Q-1",
                "expected_figures": [
                    {
                        "label": "Revenue",
                        "fiscal_year": 2032,
                        "value": "100.50",
                        "unit": "USD",
                        "given_as": "filed",
                    }
                ],
                "author": "Test Author B",
                "checked_by": "Test Checker A",
                "checked_on": "2026-01-03",
            },
            {
                "question_id": "Q-3",
                "kind": "unanswerable",
                "ticker": "TEST",
                "fiscal_years": [2031, 2032],
                "question": "An invented question that no report answers?",
                "author": "Test Author A",
            },
        ],
    }


def _write(tmp_path: Path, data: object) -> Path:
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _problems(tmp_path: Path, data: object) -> list[str]:
    with pytest.raises(QuestionSetError) as caught:
        load_question_set(_write(tmp_path, data))
    assert str(caught.value) == "\n".join(caught.value.problems)
    return caught.value.problems


# --- UT-E-01 ----------------------------------------------------------------------------------


def test_ut_e_01_a_valid_set_is_read_with_every_field(tmp_path: Path) -> None:
    """UT-E-01: a valid set is read into ``EvalQuestion`` objects with every field."""
    eval_set = load_question_set(_write(tmp_path, _raw()))

    assert isinstance(eval_set, EvalSet)
    assert (eval_set.version, eval_set.test_data, len(eval_set.questions)) == (3, False, 3)
    first, second, third = eval_set.questions
    assert all(isinstance(item, EvalQuestion) for item in eval_set.questions)
    assert first == EvalQuestion(
        question_id="Q-1",
        kind="text",
        ticker="TEST",
        fiscal_years=[2032],
        question="An invented question?",
        follows=None,
        expected_figures=[],
        expected_sections=["Item 7", "Item 8, Note 12"],
        reference_answer="An invented reference answer.",
        tags=["follow-up"],
        author="Test Author A",
        checked_by="Test Checker B",
        checked_on=date(2026, 1, 2),
    )
    assert second.follows == "Q-1"
    assert second.expected_figures == [
        ExpectedFigure(
            label="Revenue",
            fiscal_year=2032,
            value=Decimal("100.50"),
            unit="USD",
            given_as="filed",
        )
    ]
    # The value keeps the decimals the member wrote: they are the precision of the comparison.
    assert str(second.expected_figures[0].value) == "100.50"
    assert (second.author, second.checked_by, second.checked_on) == (
        "Test Author B",
        "Test Checker A",
        date(2026, 1, 3),
    )
    assert (third.kind, third.fiscal_years, third.is_comparison) == (
        "unanswerable",
        [2031, 2032],
        True,
    )
    assert (third.reference_answer, third.tags, third.expected_sections) == ("", [], [])
    assert not first.is_comparison


def test_ut_e_01_the_fixture_set_is_valid_and_holds_each_kind() -> None:
    """UT-E-01: the fixture of the tests is a valid set, marked as test data."""
    eval_set = load_question_set(FIXTURE)

    assert eval_set.test_data is True
    assert [item.question_id for item in eval_set.questions] == [
        f"FX-0{number}" for number in range(1, 8)
    ]
    assert {item.kind for item in eval_set.questions} == set(KINDS)
    assert eval_set.questions[1].follows == "FX-01"
    assert eval_set.questions[3].expected_figures[0].value == Decimal("24.4")
    # Every author and checker of the fixture is an invented name.
    names = {item.author for item in eval_set.questions} | {
        item.checked_by for item in eval_set.questions if item.checked_by
    }
    assert names == {"Test Author A", "Test Author B", "Test Checker A", "Test Checker B"}


def test_ut_e_01_a_file_with_a_byte_order_mark_is_read(tmp_path: Path) -> None:
    """UT-E-01: a file that an editor saved with a byte order mark is the same set."""
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(_raw()), encoding="utf-8-sig")

    assert load_question_set(path) == EvalSet.model_validate(_raw())


def test_ut_e_01_the_loader_only_reads_and_a_question_cannot_be_changed(tmp_path: Path) -> None:
    """UT-E-01 (BR-U4-106): the loader never writes the file, and no code can fill in an
    author, a checker, or a date after the set was read."""
    data = _raw()
    path = _write(tmp_path, data)
    before = path.read_bytes()

    eval_set = load_question_set(path)

    assert path.read_bytes() == before
    assert sorted(item.name for item in tmp_path.iterdir()) == ["questions.json"]
    unchecked = eval_set.questions[2]
    assert (unchecked.checked_by, unchecked.checked_on) == (None, None)
    for field, value in (
        ("checked_by", "Test Checker B"),
        ("checked_on", date(2026, 1, 4)),
        ("author", "Test Author B"),
    ):
        with pytest.raises(ValidationError):
            setattr(unchecked, field, value)
    with pytest.raises(ValidationError):
        eval_set.test_data = True  # type: ignore[misc]


# --- UT-E-02 ----------------------------------------------------------------------------------


def _repeated_id(data: dict[str, Any]) -> None:
    data["questions"][2]["question_id"] = "Q-1"


def _unknown_kind(data: dict[str, Any]) -> None:
    data["questions"][1]["kind"] = "essay"


def _unknown_parent(data: dict[str, Any]) -> None:
    data["questions"][1]["follows"] = "Q-9"


def _figure_without_value(data: dict[str, Any]) -> None:
    del data["questions"][1]["expected_figures"][0]["value"]


def _same_member(data: dict[str, Any]) -> None:
    data["questions"][1]["checked_by"] = " test author b "


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (_repeated_id, "question Q-1: question_id: the ID is used more than once"),
        (
            _unknown_kind,
            "question Q-2 (number 2 in the file): kind: Input should be 'text', 'figure', "
            "'comparison' or 'unanswerable'",
        ),
        (
            _unknown_parent,
            "question Q-2: follows: 'Q-9' is not a question that stands before it in the set",
        ),
        (
            _figure_without_value,
            "question Q-2 (number 2 in the file): expected_figures[0].value: Field required",
        ),
        (
            _same_member,
            "question Q-2 (number 2 in the file): checked_by: the checker must be another "
            "member than the author",
        ),
    ],
    ids=["repeated-id", "unknown-kind", "unknown-parent", "figure-without-value", "same-member"],
)
def test_ut_e_02_the_loader_names_the_question_and_the_field(
    tmp_path: Path, change: Any, expected: str
) -> None:
    """UT-E-02: each of the five mistakes of the design stops the load with its place."""
    data = _raw()
    change(data)

    assert _problems(tmp_path, data) == [expected]


def _set(data: dict[str, Any], index: int, **fields: Any) -> dict[str, Any]:
    changed = copy.deepcopy(data)
    changed["questions"][index].update(fields)
    return changed


def test_ut_e_02_further_mistakes_are_named_with_their_field(tmp_path: Path) -> None:
    """UT-E-02: the other checks of the loader, each with the question and the field."""
    data = _raw()
    figure = data["questions"][1]["expected_figures"][0]
    cases: list[tuple[dict[str, Any], str]] = [
        (_set(data, 0, ticker="test"), "question Q-1 (number 1 in the file): ticker: "),
        (_set(data, 0, fiscal_years=[]), "question Q-1 (number 1 in the file): fiscal_years: "),
        (
            _set(data, 0, fiscal_years=[2029, 2030, 2031, 2032]),
            "question Q-1 (number 1 in the file): fiscal_years: ",
        ),
        (
            _set(data, 0, fiscal_years=[2032, 2032]),
            "question Q-1 (number 1 in the file): fiscal_years: a fiscal year may be named "
            "only once",
        ),
        (
            _set(data, 0, fiscal_years=[1900]),
            "question Q-1 (number 1 in the file): fiscal_years[0]: ",
        ),
        (
            _set(data, 0, question="   "),
            "question Q-1 (number 1 in the file): question: must not be empty",
        ),
        (
            _set(data, 0, expected_sections=["Management discussion"]),
            "question Q-1 (number 1 in the file): expected_sections: 'Management discussion' "
            "is not an item",
        ),
        (
            _set(data, 0, tags=["follow-up", " "]),
            "question Q-1 (number 1 in the file): tags: a tag must not be empty",
        ),
        (
            _set(data, 0, author=" "),
            "question Q-1 (number 1 in the file): author: must not be empty",
        ),
        (
            _set(data, 0, checked_by=" "),
            "question Q-1 (number 1 in the file): checked_by: must be a name",
        ),
        (
            _set(data, 0, checked_on=None),
            "question Q-1 (number 1 in the file): checked_on: the date of the check is missing",
        ),
        (
            _set(data, 2, checked_on="2026-01-05"),
            "question Q-3 (number 3 in the file): checked_on: a date is given, but checked_by "
            "names no member",
        ),
        (
            _set(data, 0, checked_on="yesterday"),
            "question Q-1 (number 1 in the file): checked_on: ",
        ),
        (
            _set(data, 0, rating="correct"),
            "question Q-1 (number 1 in the file): rating: Extra inputs are not permitted",
        ),
        (
            _set(data, 0, question_id="Q 1"),
            "question Q 1 (number 1 in the file): question_id: ",
        ),
        (
            _set(data, 0, follows="Q-1"),
            "question Q-1 (number 1 in the file): follows: a question cannot follow itself",
        ),
        (
            _set(data, 1, expected_figures=[]),
            "question Q-2 (number 2 in the file): expected_figures: a question of kind figure "
            "needs at least one",
        ),
        (
            _set(data, 2, expected_figures=[figure]),
            "question Q-3 (number 3 in the file): expected_figures: a question of kind "
            "unanswerable has none",
        ),
        (
            _set(data, 1, expected_figures=[{**figure, "value": 100.5}]),
            "question Q-2 (number 2 in the file): expected_figures[0].value: write the value "
            "as a string, in quotation marks",
        ),
        (
            _set(data, 1, expected_figures=[{**figure, "value": "about 100"}]),
            "question Q-2 (number 2 in the file): expected_figures[0].value: ",
        ),
        (
            _set(data, 1, expected_figures=[{**figure, "value": "NaN"}]),
            "question Q-2 (number 2 in the file): expected_figures[0].value: Input should be "
            "a finite number",
        ),
        (
            _set(data, 1, expected_figures=[{**figure, "label": " "}]),
            "question Q-2 (number 2 in the file): expected_figures[0].label: must not be empty",
        ),
        (
            _set(data, 1, expected_figures=[{**figure, "given_as": "guessed"}]),
            "question Q-2 (number 2 in the file): expected_figures[0].given_as: ",
        ),
        (
            _set(data, 1, ticker="OTHER"),
            "question Q-2: follows: 'Q-1' has another company or other fiscal years",
        ),
        (
            _set(data, 1, fiscal_years=[2031]),
            "question Q-2: follows: 'Q-1' has another company or other fiscal years",
        ),
    ]

    for changed, start in cases:
        problems = _problems(tmp_path, changed)
        assert len(problems) == 1, problems
        assert problems[0].startswith(start), problems


def test_ut_e_02_every_mistake_of_a_file_is_named_at_once(tmp_path: Path) -> None:
    """UT-E-02: two mistakes in two questions give two lines; a question without an ID is
    named by its place in the file."""
    data = _raw()
    data["questions"][0]["kind"] = "essay"
    del data["questions"][1]["question_id"]
    data["questions"][2]["author"] = ""
    data["questions"][2]["checked_by"] = "Test Author A"

    problems = _problems(tmp_path, data)

    assert len(problems) == 3
    assert problems[0].startswith("question Q-1 (number 1 in the file): kind: ")
    assert problems[1] == (
        "the question without an ID (number 2 in the file): question_id: Field required"
    )
    assert problems[2].startswith("question Q-3 (number 3 in the file): author: ")


def test_ut_e_02_two_mistakes_of_one_question_are_two_lines(tmp_path: Path) -> None:
    """UT-E-02: the checks across the fields of one question each give their own line."""
    data = _set(_raw(), 1, checked_by="Test Author B", checked_on=None, expected_figures=[])

    assert _problems(tmp_path, data) == [
        "question Q-2 (number 2 in the file): expected_figures: a question of kind figure "
        "needs at least one",
        "question Q-2 (number 2 in the file): checked_by: the checker must be another member "
        "than the author",
        "question Q-2 (number 2 in the file): checked_on: the date of the check is missing",
    ]


def test_ut_e_02_a_file_that_is_not_a_question_set_is_refused(tmp_path: Path) -> None:
    """UT-E-02: no JSON, the wrong shape, a missing file, and bytes that are not UTF-8."""
    broken = tmp_path / "broken.json"
    broken.write_text('{"version": 1,\n "questions": [', encoding="utf-8")
    with pytest.raises(QuestionSetError) as caught:
        load_question_set(broken)
    assert caught.value.problems[0].startswith("the file is not valid JSON: line 2, column ")

    assert _problems(tmp_path, ["a list"]) != []
    assert _problems(tmp_path, {"version": 1}) == ["questions: Field required"]
    assert _problems(tmp_path, {"version": 1, "questions": "none"})[0].startswith("questions: ")
    assert _problems(tmp_path, {"version": 1, "questions": ["text"]})[0].startswith(
        "the question without an ID (number 1 in the file): "
    )
    assert _problems(tmp_path, {**_raw(), "result": "final"}) == [
        "result: Extra inputs are not permitted"
    ]

    with pytest.raises(QuestionSetError) as caught:
        load_question_set(tmp_path / "missing.json")
    assert caught.value.problems == ["the file cannot be read as UTF-8 text: FileNotFoundError"]

    not_text = tmp_path / "bytes.json"
    not_text.write_bytes(b"\xff\xfe\x00{")
    with pytest.raises(QuestionSetError) as caught:
        load_question_set(not_text)
    assert caught.value.problems == ["the file cannot be read as UTF-8 text: UnicodeDecodeError"]


# --- UT-E-03 ----------------------------------------------------------------------------------


def test_ut_e_03_a_question_without_a_checker_is_loaded_and_not_verified(tmp_path: Path) -> None:
    """UT-E-03: it is loaded, counted as not verified, and listed by the loader."""
    eval_set = load_question_set(_write(tmp_path, _raw()))

    unchecked = eval_set.questions[2]
    assert unchecked.checked_by is None and unchecked.verified is False
    assert [item.verified for item in eval_set.questions] == [True, True, False]
    assert not_verified(eval_set.questions) == ["Q-3"]
    lines = describe_set(eval_set)
    at = lines.index("Not verified (no checker yet): 1")
    assert lines[at + 1] == "- Q-3"
    # The checker of a question that has none is not counted for anybody.
    assert checker_counts(eval_set.questions) == {"Test Checker A": 1, "Test Checker B": 1}
    assert author_counts(eval_set.questions) == {"Test Author A": 2, "Test Author B": 1}


def test_ut_e_03_the_unverified_question_of_the_fixture_is_listed() -> None:
    """UT-E-03: FX-04 of the fixture has no checker."""
    eval_set = load_question_set(FIXTURE)

    assert not_verified(eval_set.questions) == ["FX-04"]
    assert "- FX-04" in describe_set(eval_set)


def test_ut_e_03_a_set_without_any_checker_says_none() -> None:
    """UT-E-03: no checker at all is shown as "none", never as a name."""
    eval_set = EvalSet(version=1, questions=[question("Q-1", checked_by=None)])

    lines = describe_set(eval_set)

    assert lines[lines.index("Questions by checker:") + 1] == "- none"
    assert "Not verified (no checker yet): 1" in lines


# --- UT-E-04 ----------------------------------------------------------------------------------


def test_ut_e_04_the_loader_counts_each_kind_against_the_required_numbers() -> None:
    """UT-E-04: the number of questions of each kind against 10, 8, 6, and 6, and which
    kind is short."""
    assert REQUIRED_BY_KIND == {"text": 10, "figure": 8, "comparison": 6, "unanswerable": 6}
    questions = full_set({"text": 10, "figure": 7, "comparison": 6, "unanswerable": 0})

    counts = kind_counts(questions)

    assert counts == [
        KindCount("text", 10, 10),
        KindCount("figure", 7, 8),
        KindCount("comparison", 6, 6),
        KindCount("unanswerable", 0, 6),
    ]
    assert [item.short for item in counts] == [False, True, False, True]
    lines = describe_set(EvalSet(version=1, questions=questions))
    assert lines[0] == "Question set, version 1: 23 questions."
    at = lines.index("Questions by kind, against FR-11.1:")
    assert lines[at + 1 : at + 5] == [
        "- text: 10 of 10 (enough)",
        "- figure: 7 of 8 (short by 1)",
        "- comparison: 6 of 6 (enough)",
        "- unanswerable: 0 of 6 (short by 6)",
    ]


def test_ut_e_04_a_full_set_is_short_of_nothing() -> None:
    """UT-E-04: with 10, 8, 6, and 6 questions no kind is short."""
    questions = full_set()

    assert len(questions) == 30
    assert not any(item.short for item in kind_counts(questions))
    assert all(
        "(enough)" in line for line in describe_set(EvalSet(version=2, questions=questions))[2:6]
    )


def test_ut_e_04_the_fixture_is_short_of_every_kind() -> None:
    """UT-E-04: the fixture set is far below the numbers of FR-11.1."""
    lines = describe_set(load_question_set(FIXTURE))

    assert "- text: 3 of 10 (short by 7)" in lines
    assert "- figure: 2 of 8 (short by 6)" in lines
    assert "- comparison: 1 of 6 (short by 5)" in lines
    assert "- unanswerable: 1 of 6 (short by 5)" in lines


# --- UT-E-05 ----------------------------------------------------------------------------------


def test_ut_e_05_the_report_of_the_loader_says_test_data_first(tmp_path: Path) -> None:
    """UT-E-05: a set marked as test data says so in the first line; another set does not."""
    assert TEST_DATA_NOTICE == "TEST DATA - not an evaluation result"
    assert describe_set(load_question_set(FIXTURE))[0] == TEST_DATA_NOTICE

    real = load_question_set(_write(tmp_path, _raw()))

    assert real.test_data is False
    assert TEST_DATA_NOTICE not in describe_set(real)


# --- The regression scenarios -----------------------------------------------------------------


def test_the_tags_of_the_eight_regression_scenarios_are_fixed() -> None:
    """UT-E-16 (names only): the eight tags of Section 7.6, each with a question or none."""
    tags = [tag for tag, _scenario in REGRESSION_SCENARIOS]
    assert tags == [
        "revenue-total-vs-net-sales",
        "revenue-basis-across-years",
        "stock-split-eps",
        "capex-share-of-ocf",
        "metric-not-in-list",
        "outside-reports",
        "follow-up",
        "evidence-across-years",
    ]

    eval_set = load_question_set(FIXTURE)
    found = scenario_questions(eval_set.questions)

    assert list(found) == tags
    assert found["follow-up"] == ["FX-02"]
    assert found["outside-reports"] == ["FX-06"]
    assert found["evidence-across-years"] == ["FX-05"]
    assert found["revenue-basis-across-years"] == ["FX-07"]
    assert found["stock-split-eps"] == []
    lines = describe_set(eval_set)
    at = lines.index("Regression scenarios without a question: 4")
    assert lines[at + 1 :] == [
        "- revenue-total-vs-net-sales",
        "- stock-split-eps",
        "- capex-share-of-ocf",
        "- metric-not-in-list",
    ]
