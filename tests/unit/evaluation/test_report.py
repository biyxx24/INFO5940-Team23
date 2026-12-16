"""The files of an evaluation run (U4): UT-E-13 to UT-E-16, and the file parts of UT-E-03
and UT-E-05.

Every run here is constructed. A rating is only ever written by the test, in the place of
the member who would write it into the sheet; the tool never writes one.
"""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

import pytest

from reporttrace.domain import ComparisonRow, QuoteItem
from reporttrace.evaluation.metrics import (
    ANSWER_QUALITY,
    FIGURE_ACCURACY,
    QUOTE_ACCURACY,
    SPEED_COMPARISON,
    SPEED_ONE_YEAR,
    MetricValue,
    summarise,
)
from reporttrace.evaluation.question_set import (
    REGRESSION_SCENARIOS,
    TEST_DATA_NOTICE,
    EvalQuestion,
)
from reporttrace.evaluation.report import (
    ADJUDICATION_COLUMNS,
    ADJUDICATION_FILE,
    INCOMPLETE_BANNER,
    REPORT_FILE,
    RESULTS_FILE,
    RUN_FILE,
    SHEET_COLUMNS,
    SHEET_FILES,
    AdjudicationRow,
    RatingError,
    RunFolderError,
    RunInfo,
    RunLogTotals,
    answer_text,
    build_report,
    rate,
    read_adjudication,
    read_ratings,
    read_results,
    read_run_info,
    run_log_totals,
    scenario_lines,
    shown_value,
    write_rating_sheets,
    write_report,
    write_results,
    write_run_info,
)
from reporttrace.evaluation.runner import EvalResult
from tests.fakes.evaluation import (
    CALCULATION_ID,
    EARLIER_YEAR,
    FIGURE_ID,
    PASSAGE_ID,
    YEAR,
    answer,
    answered,
    calculated_source,
    errored,
    expected,
    figure_row,
    filed_source,
    full_set,
    not_run,
    question,
    said,
)

NO_COMPANY = "the library in use does not hold the company ZZZZ"


def _info(questions: list[EvalQuestion], *, test_data: bool = False) -> RunInfo:
    return RunInfo(
        notice=TEST_DATA_NOTICE if test_data else "",
        started_at="2031-01-02T03:04:05+00:00",
        model="fake-model",
        library_built_at="2031-01-01T00:00:00+00:00",
        question_count=len(questions),
        test_data=test_data,
        set_version=4,
        max_model_calls=60,
        model_calls=9,
        retries=1,
        refused=0,
        run_log=RunLogTotals(
            lines=4, model_requests=9, input_tokens=1200, output_tokens=340, total_tokens=1540
        ),
        questions=questions,
    )


def _run_folder(
    tmp_path: Path,
    questions: list[EvalQuestion],
    results: list[EvalResult],
    *,
    test_data: bool = False,
) -> Path:
    """The folder that ``reporttrace-eval run`` leaves: results, facts, two empty sheets."""
    folder = tmp_path / "run"
    folder.mkdir()
    write_run_info(_info(questions, test_data=test_data), folder / RUN_FILE)
    write_results(results, folder / RESULTS_FILE, test_data=test_data)
    write_rating_sheets(results, questions, folder, test_data=test_data)
    return folder


def _rows(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


def _fill(path: Path, ratings: dict[str, str], *, column: str = "rating", rater: str = "") -> None:
    """Write into a sheet what a member would type into it in a spreadsheet program."""
    rows = _rows(path)
    start = next(index for index, row in enumerate(rows) if row and row[0] == "question_id")
    header = rows[start]
    for row in rows[start + 1 :]:
        if row[0] in ratings:
            row[header.index(column)] = ratings[row[0]]
        if rater:
            row[header.index("rater")] = rater
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        csv.writer(handle).writerows(rows)


def _rate_both(folder: Path, first: dict[str, str], second: dict[str, str]) -> None:
    _fill(folder / SHEET_FILES[0], first)
    _fill(folder / SHEET_FILES[1], second)


def _three() -> tuple[list[EvalQuestion], list[EvalResult]]:
    """Three answered questions, one error, and one question that was not run."""
    questions = [
        question("Q-1"),
        question("Q-2"),
        question("Q-3", follows="Q-2"),
        question("Q-4"),
        question("Q-5", ticker="ZZZZ"),
    ]
    results = [
        answered("Q-1"),
        answered("Q-2"),
        answered("Q-3"),
        errored("Q-4"),
        not_run("Q-5", NO_COMPANY),
    ]
    return questions, results


# --- UT-E-13 ----------------------------------------------------------------------------------


def test_ut_e_13_the_two_rating_sheets_are_written_without_ratings(tmp_path: Path) -> None:
    """UT-E-13: one sheet for each rater, the same content, and no rating in either."""
    questions, results = _three()

    paths = write_rating_sheets(results, questions, tmp_path)

    assert [path.name for path in paths] == ["ratings_rater1.csv", "ratings_rater2.csv"]
    assert paths[0].read_bytes() == paths[1].read_bytes()
    rows = _rows(paths[0])
    assert tuple(rows[0]) == SHEET_COLUMNS
    assert SHEET_COLUMNS[-3:] == ("rater", "rating", "comment")
    # Only an answer can be rated: the error and the question that was not run have no row.
    assert [row[0] for row in rows[1:]] == ["Q-1", "Q-2", "Q-3"]
    for row in rows[1:]:
        assert row[-3:] == ["", "", ""]
    first = dict(zip(SHEET_COLUMNS, rows[1], strict=True))
    assert first["selection"] == f"TEST FY{YEAR}"
    assert first["question"] == "An invented question?"
    assert first["reference_answer"] == "An invented reference answer."
    assert first["answer"] == f"Answer:\n- An invented statement. [{PASSAGE_ID}]"
    assert [row[2] for row in rows[1:]] == ["", "", "Q-2"]  # the question it follows
    # Nothing to read back: no rating was written by the tool.
    for path, rater in zip(paths, ("rater1", "rater2"), strict=True):
        assert read_ratings(path, rater, {"Q-1", "Q-2", "Q-3"}) == []


def test_ut_e_13_reading_refuses_a_rating_that_is_not_one_of_the_three(tmp_path: Path) -> None:
    """UT-E-13: a rating that is not ``correct``, ``partly``, or ``wrong`` is refused, with
    the file and the question."""
    questions, results = _three()
    path = write_rating_sheets(results, questions, tmp_path)[0]
    known = {"Q-1", "Q-2", "Q-3"}

    for word in ("good", "4", "yes", "correct?", "partly correct", "x"):
        _fill(path, {"Q-1": "correct", "Q-2": word})
        with pytest.raises(RatingError) as caught:
            read_ratings(path, "rater1", known)
        assert str(caught.value) == (
            f"ratings_rater1.csv: question Q-2: the rating {word!r} is not one of correct, "
            "partly, wrong"
        )


def test_ut_e_13_reading_takes_the_three_words_as_a_member_wrote_them(tmp_path: Path) -> None:
    """UT-E-13: the three words are read without regard to case and spaces around them; an
    empty cell is a missing rating, never a rating."""
    questions, results = _three()
    path = write_rating_sheets(results, questions, tmp_path)[0]
    _fill(path, {"Q-1": " Correct ", "Q-2": "WRONG"})
    _fill(path, {"Q-2": "The figure is of the other year."}, column="comment")

    ratings = read_ratings(path, "rater1", {"Q-1", "Q-2", "Q-3"})

    assert [(item.question_id, item.rater, item.rating, item.comment) for item in ratings] == [
        ("Q-1", "rater1", "correct", ""),
        ("Q-2", "rater1", "wrong", "The figure is of the other year."),
    ]
    _fill(path, {"Q-3": "partly"}, rater="Test Rater A")
    named = read_ratings(path, "rater1", {"Q-1", "Q-2", "Q-3"})
    assert [(item.rater, item.rating) for item in named] == [
        ("Test Rater A", "correct"),
        ("Test Rater A", "wrong"),
        ("Test Rater A", "partly"),
    ]


def test_ut_e_13_a_sheet_that_cannot_be_used_is_refused(tmp_path: Path) -> None:
    """UT-E-13: a row for another question, a question twice, a missing column, a file
    without a header, a missing file, and a file that is not UTF-8."""
    questions, results = _three()
    path = write_rating_sheets(results, questions, tmp_path)[0]
    _fill(path, {"Q-1": "correct"})
    good = path.read_bytes()

    # The sheet holds a row for Q-3, which is not among the answered questions given.
    with pytest.raises(RatingError, match="'Q-3' is not an answered question of this run"):
        read_ratings(path, "rater1", {"Q-1", "Q-2"})

    rows = _rows(path)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        csv.writer(handle).writerows([*rows, rows[1]])
    with pytest.raises(RatingError, match="question Q-1 stands in the sheet twice"):
        read_ratings(path, "rater1", {"Q-1", "Q-2", "Q-3"})

    path.write_text("question_id,answer\nQ-1,text\n", encoding="utf-8")
    with pytest.raises(RatingError, match="needs the columns question_id and rating"):
        read_ratings(path, "rater1", {"Q-1"})

    path.write_text("\n\n", encoding="utf-8")
    with pytest.raises(RatingError, match="has no header line"):
        read_ratings(path, "rater1", {"Q-1"})

    path.write_bytes(b"question_id,rating\nQ-1,\xff\xfe\n")
    with pytest.raises(RatingError, match="cannot be read as CSV in UTF-8"):
        read_ratings(path, "rater1", {"Q-1"})

    path.unlink()
    with pytest.raises(RunFolderError, match="ratings_rater1.csv was not found"):
        read_ratings(path, "rater1", {"Q-1"})

    # A sheet saved without the byte order mark and with empty lines is still read.
    path.write_bytes(good.removeprefix(b"\xef\xbb\xbf") + b"\r\n,,,\r\n")
    assert [item.question_id for item in read_ratings(path, "rater1", {"Q-1", "Q-2", "Q-3"})] == [
        "Q-1"
    ]


def test_ut_e_13_the_report_writes_no_rating(tmp_path: Path) -> None:
    """UT-E-13 (BR-U4-112): with the sheets still empty the report says how many ratings are
    missing, and it leaves both sheets as they were."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    before = [(folder / name).read_bytes() for name in SHEET_FILES]

    outcome = write_report(folder)

    assert [(folder / name).read_bytes() for name in SHEET_FILES] == before
    assert not (folder / ADJUDICATION_FILE).exists()
    quality = outcome.summary.metrics[4]
    assert quality == MetricValue(
        ANSWER_QUALITY,
        None,
        "at least 80%",
        "not available",
        4,
        "ratings missing: 6; disagreements open: 0",
    )
    assert "answers without a final rating: 3" in outcome.problems
    assert outcome.adjudication_open is False
    assert sorted(path.name for path in folder.iterdir()) == sorted(
        [RESULTS_FILE, RUN_FILE, *SHEET_FILES, REPORT_FILE]
    )


def test_ut_e_13_a_cell_is_never_read_as_a_formula(tmp_path: Path) -> None:
    """UT-E-13: a question or an answer that starts like a formula is written as text."""
    risky = question("Q-1", text="=SUM(A1:A9) is what?")
    told = answered("Q-1", answer(scope="outside_reports", notes=["-1 is not in the reports."]))
    plus = question("Q-2", text="+1 or more?")

    path = write_rating_sheets([told, answered("Q-2")], [risky, plus], tmp_path)[0]

    rows = _rows(path)
    cells = dict(zip(SHEET_COLUMNS, rows[1], strict=True))
    assert cells["question"] == "'=SUM(A1:A9) is what?"
    assert cells["answer"].startswith("Scope: outside_reports")
    assert rows[2][3] == "'+1 or more?"


def test_ut_e_13_both_sheets_from_one_member_are_refused(tmp_path: Path) -> None:
    """UT-E-13 (BR-U4-112): the two ratings of an answer come from two members."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    same = {"Q-1": "correct", "Q-2": "correct", "Q-3": "correct"}
    _fill(folder / SHEET_FILES[0], same, rater="Test Rater A")
    _fill(folder / SHEET_FILES[1], same, rater="test rater a")

    with pytest.raises(RatingError, match="both rating sheets name the same rater"):
        write_report(folder)

    _fill(folder / SHEET_FILES[1], same, rater="Test Rater B")
    assert write_report(folder).summary.metrics[4].value == Decimal("75.00")


# --- UT-E-14 ----------------------------------------------------------------------------------


def test_ut_e_14_equal_ratings_are_final(tmp_path: Path) -> None:
    """UT-E-14: equal ratings are final, and no adjudication sheet is written."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    ratings = {"Q-1": "correct", "Q-2": "partly", "Q-3": "correct"}
    _rate_both(folder, ratings, ratings)

    outcome = write_report(folder)

    assert not (folder / ADJUDICATION_FILE).exists()
    assert outcome.adjudication_open is False
    assert outcome.summary.disputed == []
    quality = outcome.summary.metrics[4]
    # Two of the three answers are correct; the error counts as not correct.
    assert (quality.value, quality.counted, quality.state) == (Decimal("50.00"), 4, "missed")
    assert "No answer has two different ratings." in outcome.report_path.read_text("utf-8")


def test_ut_e_14_different_ratings_need_the_adjudication_sheet(tmp_path: Path) -> None:
    """UT-E-14: different ratings are settled in the adjudication sheet by the two members;
    an adjudicated question is marked as disputed."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    _rate_both(
        folder,
        {"Q-1": "correct", "Q-2": "correct", "Q-3": "partly"},
        {"Q-1": "correct", "Q-2": "wrong", "Q-3": "correct"},
    )
    sheets = [(folder / name).read_bytes() for name in SHEET_FILES]

    first = write_report(folder)

    # The sheet holds both ratings and an empty place for the rating the members agree on.
    path = folder / ADJUDICATION_FILE
    rows = _rows(path)
    assert tuple(rows[0]) == ADJUDICATION_COLUMNS
    assert [(row[0], row[-4], row[-3], row[-2], row[-1]) for row in rows[1:]] == [
        ("Q-2", "correct", "wrong", "", ""),
        ("Q-3", "partly", "correct", "", ""),
    ]
    assert first.adjudication_open is True
    assert first.summary.disputed == ["Q-2", "Q-3"]
    quality = first.summary.metrics[4]
    assert (quality.value, quality.state) == (None, "not available")
    assert quality.reason == "ratings missing: 0; disagreements open: 2"
    assert "answers without a final rating: 2" in first.problems
    text = first.report_path.read_text("utf-8")
    assert (
        "- Q-2 (disputed): the two ratings were correct and wrong; agreed rating: not agreed yet"
    ) in text
    # The rating sheets of the two members are never changed by the tool.
    assert [(folder / name).read_bytes() for name in SHEET_FILES] == sheets

    # The two members write the rating they agree on, for one question first.
    _fill(path, {"Q-2": "correct"}, column="agreed_rating")
    half = write_report(folder)
    assert half.summary.metrics[4].reason == "ratings missing: 0; disagreements open: 1"

    _fill(path, {"Q-3": "Partly"}, column="agreed_rating")
    _fill(path, {"Q-3": "The second sentence has no source."}, column="comment")
    agreed = path.read_bytes()
    final = write_report(folder)

    assert path.read_bytes() == agreed  # what the members wrote is kept as they wrote it
    quality = final.summary.metrics[4]
    # Q-1 and Q-2 are correct, Q-3 is partly, and the error counts as not correct.
    assert (quality.value, quality.counted, quality.state) == (Decimal("50.00"), 4, "missed")
    assert final.summary.disputed == ["Q-2", "Q-3"]
    assert final.adjudication_open is True
    assert "answers without a final rating: 2" not in final.problems
    text = final.report_path.read_text("utf-8")
    assert (
        "- Q-2 (disputed): the two ratings were correct and wrong; agreed rating: correct" in text
    )
    assert (
        "- Q-3 (disputed): the two ratings were partly and correct; agreed rating: partly" in text
    )
    assert (
        "- Answer quality: final rating: partly (disputed: the two ratings were partly and correct)"
    ) in text


def test_ut_e_14_an_agreed_rating_stands_only_for_the_ratings_it_was_agreed_on(
    tmp_path: Path,
) -> None:
    """UT-E-14: when a rater changes a rating afterwards, the old agreement is not used."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    _rate_both(
        folder,
        {"Q-1": "correct", "Q-2": "correct", "Q-3": "correct"},
        {"Q-1": "correct", "Q-2": "wrong", "Q-3": "correct"},
    )
    write_report(folder)
    path = folder / ADJUDICATION_FILE
    _fill(path, {"Q-2": "correct"}, column="agreed_rating")
    assert write_report(folder).summary.metrics[4].value == Decimal("75.00")

    _fill(folder / SHEET_FILES[1], {"Q-2": "partly"})
    changed = write_report(folder)

    assert changed.summary.metrics[4].reason == "ratings missing: 0; disagreements open: 1"
    assert read_adjudication(path) == {"Q-2": AdjudicationRow("Q-2", "correct", "partly")}


def test_ut_e_14_ratings_that_became_equal_need_no_adjudication(tmp_path: Path) -> None:
    """UT-E-14: once the two ratings are equal they are final; the adjudication sheet holds
    no row for the question any more, and its old agreed rating is not used."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    same = {"Q-1": "correct", "Q-2": "correct", "Q-3": "correct"}
    _rate_both(folder, same, {**same, "Q-2": "wrong"})
    write_report(folder)
    path = folder / ADJUDICATION_FILE
    _fill(path, {"Q-2": "wrong"}, column="agreed_rating")
    assert write_report(folder).summary.metrics[4].value == Decimal("50.00")

    _fill(folder / SHEET_FILES[1], {"Q-2": "correct"})
    settled = write_report(folder)

    assert settled.summary.metrics[4].value == Decimal("75.00")
    assert (settled.summary.disputed, settled.adjudication_open) == ([], False)
    assert read_adjudication(path) == {}
    assert tuple(_rows(path)[0]) == ADJUDICATION_COLUMNS


def test_ut_e_14_the_adjudication_sheet_takes_only_the_three_words(tmp_path: Path) -> None:
    """UT-E-14: the agreed rating is one of the three words, written by the members."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    same = {"Q-1": "correct", "Q-2": "correct", "Q-3": "correct"}
    _rate_both(folder, same, {**same, "Q-2": "wrong"})
    write_report(folder)
    path = folder / ADJUDICATION_FILE

    _fill(path, {"Q-2": "half"}, column="agreed_rating")
    with pytest.raises(RatingError, match="question Q-2: the rating 'half' is not one of"):
        write_report(folder)

    path.write_text("question_id,rating\nQ-2,correct\n", encoding="utf-8")
    with pytest.raises(RatingError, match="needs the columns question_id and agreed_rating"):
        write_report(folder)

    # A row whose two ratings cannot be read is no agreement: the sheet is written again.
    path.write_text(
        "question_id,rating_rater1,rating_rater2,agreed_rating\nQ-2,,wrong,correct\n",
        encoding="utf-8",
    )
    again = write_report(folder)
    assert again.summary.metrics[4].reason == "ratings missing: 0; disagreements open: 1"
    assert read_adjudication(path) == {"Q-2": AdjudicationRow("Q-2", "correct", "wrong")}


def test_ut_e_14_rate_gives_the_final_ratings_of_the_answered_questions(tmp_path: Path) -> None:
    """UT-E-14: ``rate`` reads both sheets; one rating alone is not final."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    _fill(folder / SHEET_FILES[0], {"Q-1": "correct", "Q-2": "wrong"})
    _fill(folder / SHEET_FILES[1], {"Q-1": "correct"})

    ratings, adjudication = rate(folder, results, questions)

    assert [(item.question_id, item.first, item.second, item.final) for item in ratings] == [
        ("Q-1", "correct", "correct", "correct"),
        ("Q-2", "wrong", None, None),
        ("Q-3", None, None, None),
    ]
    assert adjudication is False and not (folder / ADJUDICATION_FILE).exists()


# --- UT-E-15 ----------------------------------------------------------------------------------


def _mixed_run() -> tuple[list[EvalQuestion], list[EvalResult]]:
    """A run with a miss, a hit, an error, a question that was not run, and an unverified
    question."""
    two = (EARLIER_YEAR, YEAR)
    questions = [
        question("A-1", sections=["Item 7"], tags=["follow-up"]),
        question(
            "A-2",
            "figure",
            figures=[expected("Revenue", "100")],
            tags=["stock-split-eps"],
            author="Test Author B",
            checked_by="Test Checker A",
        ),
        question("A-3", "unanswerable", tags=["outside-reports"]),
        question(
            "A-4",
            "comparison",
            years=two,
            ticker="ZZZZ",
            tags=["revenue-basis-across-years"],
            author="Test Author B",
            checked_by="Test Checker A",
        ),
        question("A-5", years=two, tags=["evidence-across-years"], checked_by=None),
    ]
    given = answer(sentences=[said()], figures=[figure_row("Revenue", "$100")])
    results = [
        answered("A-1", sections=["Item 1"], seconds=12.0),
        answered("A-2", given, sources=[filed_source("100")], seconds=20.0),
        errored("A-3", "MODEL_ERROR"),
        not_run("A-4", NO_COMPANY),
        answered("A-5", quotes=(1, 1), seconds=70.25),
    ]
    return questions, results


def test_ut_e_15_the_report_holds_everything_the_design_asks_for(tmp_path: Path) -> None:
    """UT-E-15: every metric with its target and state, the missed questions with the facts
    the script knows, the regression scenarios, the facts of the run, the authors and
    checkers, and the banner for an incomplete evaluation."""
    questions, results = _mixed_run()
    folder = _run_folder(tmp_path, questions, results)
    _rate_both(
        folder,
        {"A-1": "correct", "A-2": "correct", "A-5": "partly"},
        {"A-1": "correct", "A-2": "wrong", "A-5": "partly"},
    )
    write_report(folder)
    _fill(folder / ADJUDICATION_FILE, {"A-2": "wrong"}, column="agreed_rating")

    outcome = write_report(folder)

    assert outcome.report_path == folder / REPORT_FILE
    text = outcome.report_path.read_text("utf-8")
    lines = text.splitlines()
    assert lines[0] == "# ReportTrace evaluation report"
    assert TEST_DATA_NOTICE not in text

    # The banner, with what is missing.
    assert (
        f"> **{INCOMPLETE_BANNER}.** This run is not complete. This report must not be called "
        "the final evaluation."
    ) in lines
    for problem in (
        "> - kinds below the numbers of FR-11.1: text 2 of 10, figure 1 of 8, comparison 1 of "
        "6, unanswerable 1 of 6",
        "> - questions not verified by another member: 1",
        "> - questions that were not run: 1",
    ):
        assert problem in lines
    assert outcome.problems == [line.removeprefix("> - ") for line in lines if line[:4] == "> - "]

    # Every metric with its real value, its target, and its state.
    table = lines[lines.index("## Metrics") + 2 :][:9]
    assert table[0].startswith("| Metric | Value | Target | State | Counted | ")
    assert table[2:] == [
        "| Quote accuracy | 100.00% | 100% | met | 1 | 1 of 1 quotes shown are in the stored "
        "passage of their evidence ID |",
        "| Figure accuracy | 100.00% | at least 95% | met | 1 | 1 of 1 expected figures are "
        "given with the right label, year, unit, and amount |",
        "| Retrieval | 0.00% | at least 85% | missed | 1 | 0 of 1 questions have a retrieved "
        "passage from an expected section |",
        "| Honest gaps | 0.00% | at least 90% | missed | 1 | 0 of 1 unanswerable questions got "
        "an answer that states nothing and names the gap |",
        "| Answer quality | 25.00% | at least 80% | missed | 4 | 1 of 4 answers have the final "
        "rating correct |",
        "| Speed, one fiscal year | 16.00 s | at most 30 s | met | 2 | median of the seconds of "
        "2 answered questions |",
        "| Speed, comparison | 70.25 s | at most 60 s | missed | 1 | median of the seconds of 1 "
        "answered questions |",
    ]

    # The missed questions, with the facts and a place for the cause that a member writes.
    missed = text[text.index("## Missed questions") : text.index("## Questions that were not")]
    assert missed.count("Cause:") == 4
    for wanted in (
        "### A-1\n\n- Retrieval: no retrieved passage comes from the expected section (Item 7); "
        "retrieved in the turn of this question: Item 1\n\nCause:\n",
        "### A-3\n\n- Honest gaps: ended with the error MODEL\\_ERROR\n",
        "- Answer quality: ended with the error MODEL\\_ERROR; there is no answer to rate, so it "
        "counts as not correct\n",
        "- Speed, one fiscal year: ended with the error MODEL\\_ERROR; there is no answer to "
        "time\n",
        "### A-2\n\n- Answer quality: final rating: wrong (disputed: the two ratings were "
        "correct and wrong)\n\nCause:\n",
        "### A-5\n\n- Answer quality: final rating: partly\n- Speed, comparison: answered in "
        "70.25 s, over the target of 60 s\n\nCause:\n",
    ):
        assert wanted in missed
    assert "A-4" not in missed  # a question that was not run misses no metric

    assert f"## Questions that were not run\n\n- A-4: {NO_COMPANY}\n" in text
    assert (
        "## Disputed ratings\n\n- A-2 (disputed): the two ratings were correct and wrong; "
        "agreed rating: wrong\n"
    ) in text

    # The regression scenarios as a group.
    scenarios = lines[lines.index("## Regression scenarios") + 2 :][:10]
    assert scenarios[0] == "| Tag | Scenario | Question | Result |"
    assert len(scenarios[2:]) == len(REGRESSION_SCENARIOS) == 8
    assert (
        "| stock-split-eps | Diluted earnings per share before and after a stock split | A-2 | "
        "Answered; missed: Answer quality |"
    ) in scenarios
    assert (
        "| follow-up | A follow-up that uses the earlier turn | A-1 | Answered; missed: Retrieval |"
    ) in scenarios

    # The facts of the run.
    facts = text[text.index("## Facts of the run") : text.index("## Questions by kind")]
    assert facts.splitlines()[2:8] == [
        "- Time of the run (UTC): 2031-01-02T03:04:05+00:00",
        "- Model: fake-model",
        "- Date of the library: 2031-01-01T00:00:00+00:00",
        "- Questions of the run: 5 (answered 3, ended with an error 1, not run 1)",
        "- Model calls counted against the budget of 60: 9 calls and 1 retries of the API "
        "client; refused beyond the budget: 0",
        "- Run log: 4 lines; model requests 9; tokens 1200 in, 340 out, 1540 in all",
    ]

    # The kinds against FR-11.1, and the authors and checkers by name.
    kinds = lines[lines.index("## Questions by kind (FR-11.1)") + 2 :][:6]
    assert kinds[2:] == [
        "| text | 2 | 10 | short |",
        "| figure | 1 | 8 | short |",
        "| comparison | 1 | 6 | short |",
        "| unanswerable | 1 | 6 | short |",
    ]
    people = lines[lines.index("## Authors and checkers") + 2 :][:3]
    assert people == [
        "- Authors: Test Author A (3), Test Author B (2)",
        "- Checkers: Test Checker A (2), Test Checker B (2)",
        "- Not verified by another member: 1 (A-5)",
    ]

    # How the script counts, with the rule for the evidence of earlier turns.
    rules = text[text.index("## How the script counts") :]
    assert (
        "For a follow-up question, a passage that only an earlier turn of the conversation "
        "retrieved is not counted."
    ) in rules
    assert "the fiscal year, the label, the unit, and the amount" in rules


def test_ut_e_15_a_complete_run_has_no_banner(tmp_path: Path) -> None:
    """UT-E-15: the numbers of FR-11.1, every question verified and run, every answer with
    its final rating: no banner, and no test-data notice."""
    questions = full_set()
    results = [answered(item.question_id) for item in questions]
    folder = _run_folder(tmp_path, questions, results)
    ratings = {item.question_id: "correct" for item in questions}
    _rate_both(folder, ratings, ratings)

    outcome = write_report(folder)

    text = outcome.report_path.read_text("utf-8")
    assert outcome.problems == [] and outcome.summary.complete is True
    assert INCOMPLETE_BANNER not in text and TEST_DATA_NOTICE not in text
    assert "| Answer quality | 100.00% | at least 80% | met | 30 | " in text
    assert "Every question of this run was sent." in text
    assert "- Not verified by another member: 0" in text.splitlines()
    for kind, needed in (("text", 10), ("figure", 8), ("comparison", 6), ("unanswerable", 6)):
        assert f"| {kind} | {needed} | {needed} | enough |" in text
    # The unanswerable questions got an answer that states something: the report says so.
    assert "| Honest gaps | 0.00% | at least 90% | missed | 6 | " in text


def test_ut_e_15_a_value_that_does_not_exist_is_shown_as_not_available(tmp_path: Path) -> None:
    """UT-E-15 (BR-U4-108): a metric without a value is ``not available`` with the reason,
    never a number."""
    questions = [question("Q-1", ticker="ZZZZ")]
    folder = _run_folder(tmp_path, questions, [not_run("Q-1", NO_COMPANY)])

    outcome = write_report(folder)

    text = outcome.report_path.read_text("utf-8")
    assert all(metric.value is None for metric in outcome.summary.metrics)
    table = text[text.index("## Metrics") : text.index("## Regression scenarios")]
    assert table.count("| not available | ") == 14  # the value and the state of each metric
    assert "| Quote accuracy | not available | 100% | not available | 0 | no answer shows a" in (
        table
    )
    assert "| Answer quality | not available | at least 80% | not available | 0 | no question" in (
        table
    )
    assert "%" not in "".join(shown_value(metric) for metric in outcome.summary.metrics)
    assert "No question that was run missed a metric." in text


def test_ut_e_15_the_shown_value_has_its_unit() -> None:
    """UT-E-15: percent for a share, seconds for a speed, and the two decimals as counted."""
    share = MetricValue(QUOTE_ACCURACY, Decimal("66.67"), "100%", "missed", 3, "")
    speed = MetricValue(SPEED_COMPARISON, Decimal("20.00"), "at most 60 s", "met", 1, "")
    none = MetricValue(SPEED_ONE_YEAR, None, "at most 30 s", "not available", 0, "nothing")

    assert [shown_value(metric) for metric in (share, speed, none)] == [
        "66.67%",
        "20.00 s",
        "not available",
    ]


def test_ut_e_15_text_of_a_run_is_data_in_the_report() -> None:
    """UT-E-15: a text of the run cannot add a table cell, a heading, or a link."""
    questions = [question("Q-1", author="Test | Author_A", checked_by="Test [Checker] B")]
    results = [not_run("Q-1", "a reason with a | bar,\na new line, and <b>markup</b>")]
    info = _info(questions).model_copy(update={"model": "model`name*", "run_log": None})
    summary = summarise(questions, results, [], test_data=False)

    text = build_report(info, results, summary, [], ["a problem # not a heading"])

    assert "> - a problem \\# not a heading" in text
    assert "- Q-1: a reason with a \\| bar, a new line, and \\<b\\>markup\\</b\\>" in text
    assert "- Model: model\\`name\\*" in text
    assert "- Authors: Test \\| Author\\_A (1)" in text
    assert "- Checkers: Test \\[Checker\\] B (1)" in text
    assert "- Run log: not available (no line of the run log belongs to this run)" in text


def test_ut_e_15_the_facts_of_the_run_log_are_added_up(tmp_path: Path) -> None:
    """UT-E-15: the model requests and the tokens of a run are those of its conversations
    in the run log of the question service."""
    logs = tmp_path / "logs"
    logs.mkdir()

    def line(conversation: str, calls: object, usage: object) -> str:
        return json.dumps(
            {"conversation_id": conversation, "model_calls": calls, "token_usage_total": usage}
        )

    usage = {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
    (logs / "runs-2031-01-02.jsonl").write_text(
        "\n".join(
            [
                line("c-1", 2, usage),
                line("c-9", 7, usage),  # a conversation of another run
                "not JSON",
                json.dumps(["not", "a", "line"]),
                line("c-2", 3, {"input_tokens": 50, "output_tokens": True}),
            ]
        ),
        encoding="utf-8",
    )
    (logs / "runs-2031-01-03.jsonl").write_text(
        line("c-1", "two", None) + "\n" + line("c-2", 1, usage) + "\n", encoding="utf-8"
    )
    (logs / "runs-2031-01-04.jsonl").write_bytes(b"\xff\xfe not text")
    (logs / "other.jsonl").write_text(line("c-1", 50, usage), encoding="utf-8")

    totals = run_log_totals(logs, {"c-1", "c-2"})

    assert totals == RunLogTotals(
        lines=4, model_requests=6, input_tokens=250, output_tokens=40, total_tokens=240
    )
    assert run_log_totals(logs, {"c-0"}) is None
    assert run_log_totals(tmp_path / "missing", {"c-1"}) is None


def test_ut_e_15_a_folder_that_is_not_a_run_is_refused(tmp_path: Path) -> None:
    """UT-E-15: a missing or damaged file of the run is named; no report is written."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    run_file, results_file = folder / RUN_FILE, folder / RESULTS_FILE
    good_run, good_results = run_file.read_bytes(), results_file.read_bytes()

    run_file.unlink()
    with pytest.raises(RunFolderError, match="run.json was not found in the run folder"):
        write_report(folder)
    run_file.write_text('{"model": "fake-model"}', encoding="utf-8")
    with pytest.raises(RunFolderError, match=r"run.json is not the file of a run \(Validation"):
        write_report(folder)
    run_file.write_bytes(b"\xff\xfe")
    with pytest.raises(RunFolderError, match="run.json is not the file of a run"):
        read_run_info(run_file)
    run_file.write_bytes(good_run)

    results_file.unlink()
    with pytest.raises(RunFolderError, match="results.jsonl was not found in the run folder"):
        write_report(folder)
    results_file.write_bytes(good_results + b'{"question_id": "Q-9"}\n')
    with pytest.raises(RunFolderError, match="results.jsonl, line 6: not a result of a run"):
        write_report(folder)
    results_file.write_bytes(b"\xff\xfe")
    with pytest.raises(RunFolderError, match=r"results.jsonl cannot be read \(UnicodeDecode"):
        read_results(results_file)
    results_file.write_bytes(good_results)

    (folder / SHEET_FILES[1]).unlink()
    with pytest.raises(RunFolderError, match="ratings_rater2.csv was not found"):
        write_report(folder)
    assert not (folder / REPORT_FILE).exists()


def test_ut_e_15_the_results_of_a_run_are_read_back_as_they_were(tmp_path: Path) -> None:
    """UT-E-15: every field of a result survives the file, a ``Decimal`` as a ``Decimal``."""
    quote = QuoteItem("an invented quote", PASSAGE_ID, YEAR, "a topic")
    row = ComparisonRow("Stores", "compared", {EARLIER_YEAR: [], YEAR: [said()]})
    shown = figure_row("A share", "24.4%", CALCULATION_ID, unit="%", formula="100 x a / b")
    full = answer(
        sentences=[said("One.", PASSAGE_ID, FIGURE_ID)],
        figures=[figure_row("Revenue", "$100"), shown],
        quotes=[quote],
        comparison=[row],
        gaps=["Not in the reports."],
        notes=["A note."],
        scope="answered",
    )
    sources = [filed_source("100.10"), calculated_source("24.37700528309169420789810146")]
    results = [
        answered(
            "Q-1", full, sections=["Item 7", "Item 8, Note 2"], quotes=(1, 1), sources=sources
        ),
        errored("Q-2", "LIBRARY_FAULT", seconds=0.25),
        not_run("Q-3", NO_COMPANY),
    ]
    path = tmp_path / RESULTS_FILE

    write_results(results, path)
    back = read_results(path)

    assert back == results
    assert back[0].figure_sources[1].value == Decimal("24.37700528309169420789810146")
    assert str(back[0].figure_sources[0].value) == "100.10"
    assert back[0].answer is not None and list(back[0].answer.comparison[0].cells) == [
        EARLIER_YEAR,
        YEAR,
    ]
    assert path.read_text("utf-8").count("\n") == 3
    assert '"value":"100.10"' in path.read_text("utf-8")


def test_ut_e_15_the_answer_is_given_to_the_rater_as_plain_text() -> None:
    """UT-E-13, UT-E-15: every part of the checked answer is in the text that a rater reads."""
    quote = QuoteItem("an invented quote", PASSAGE_ID, YEAR, "a topic")
    row = ComparisonRow("Stores", "compared", {YEAR: [said("More.")], EARLIER_YEAR: []})
    shown = figure_row("A share", "24.4%", CALCULATION_ID, unit="%", formula="100 x a / b")
    quoted = figure_row("Repurchases", "$5 million", PASSAGE_ID, quoted=True)
    full = answer(
        sentences=[said("One.", PASSAGE_ID, FIGURE_ID), said("Two.")],
        figures=[figure_row("Revenue", "$100"), shown, quoted],
        quotes=[quote],
        comparison=[row],
        gaps=["Not in the reports."],
        notes=["A note."],
        scope="other_company",
    )
    with_suggestion = type(full)(**{**full.__dict__, "suggestions": ["Ask about revenue."]})

    assert answer_text(with_suggestion).splitlines() == [
        "Scope: other_company",
        "Answer:",
        f"- One. [{PASSAGE_ID}, {FIGURE_ID}]",
        f"- Two. [{PASSAGE_ID}]",
        "Figures:",
        f"- Revenue, FY{YEAR}: $100 [{FIGURE_ID}; filed]",
        f"- A share, FY{YEAR}: 24.4% [{CALCULATION_ID}; 100 x a / b]",
        f"- Repurchases, FY{YEAR}: $5 million [{PASSAGE_ID}; quoted]",
        "Quotes:",
        f'- "an invented quote" [{PASSAGE_ID}, FY{YEAR}]',
        "Comparison:",
        "- Stores (compared)",
        f"  FY{EARLIER_YEAR}: (nothing)",
        f"  FY{YEAR}: More. [{PASSAGE_ID}]",
        "Not found in the reports:",
        "- Not in the reports.",
        "Notes:",
        "- A note.",
        "Suggested questions:",
        "- Ask about revenue.",
    ]
    assert answer_text(answer()) == ""


# --- UT-E-16 ----------------------------------------------------------------------------------


def test_ut_e_16_a_scenario_without_a_question_or_without_its_company_is_not_run() -> None:
    """UT-E-16: a regression scenario with no question, or whose company is not in the
    library, is listed as "Not run" with its reason."""
    questions, results = _mixed_run()
    summary = summarise(questions, results, [], test_data=False)

    lines = scenario_lines(questions, results, summary)

    assert [line.tag for line in lines] == [tag for tag, _scenario in REGRESSION_SCENARIOS]
    shown = {line.tag: (line.question_id, line.outcome) for line in lines}
    no_question = ("", "Not run: no question of this run carries the tag")
    assert shown == {
        "revenue-total-vs-net-sales": no_question,
        "revenue-basis-across-years": ("A-4", f"Not run: {NO_COMPANY}"),
        "stock-split-eps": ("A-2", "Answered; nothing missed"),
        "capex-share-of-ocf": no_question,
        "metric-not-in-list": no_question,
        "outside-reports": ("A-3", "Error: MODEL_ERROR"),
        "follow-up": ("A-1", "Answered; missed: Retrieval"),
        "evidence-across-years": ("A-5", "Answered; missed: Speed, comparison"),
    }
    assert all(line.scenario for line in lines)


def test_ut_e_16_the_report_lists_the_scenarios_that_were_not_run(tmp_path: Path) -> None:
    """UT-E-16: the group of the regression scenarios in the report, with the reasons."""
    questions, results = _mixed_run()
    # Two questions carry one tag, and one tagged question has no result at all.
    questions.append(question("A-6", tags=["follow-up", "metric-not-in-list"]))
    folder = _run_folder(tmp_path, questions, results)

    text = write_report(folder).report_path.read_text("utf-8")

    table = text[text.index("## Regression scenarios") : text.index("## Missed questions")]
    rows = table.splitlines()[4:]
    assert rows[:9] == [
        "| revenue-total-vs-net-sales | Total revenues and net sales of a retailer are not "
        "mixed | - | Not run: no question of this run carries the tag |",
        "| revenue-basis-across-years | The revenue basis of a pharmaceutical company across "
        f"years | A-4 | Not run: {NO_COMPANY} |",
        "| stock-split-eps | Diluted earnings per share before and after a stock split | A-2 | "
        "Answered; nothing missed |",
        "| capex-share-of-ocf | Capital expenditure as a share of operating cash flow | - | Not "
        "run: no question of this run carries the tag |",
        "| metric-not-in-list | A metric that the library does not have | A-6 | Not run: the "
        "run holds no result for the question |",
        "| outside-reports | A question that the reports cannot answer | A-3 | Error: "
        "MODEL\\_ERROR |",
        "| follow-up | A follow-up that uses the earlier turn | A-1 | Answered; missed: "
        "Retrieval |",
        "| follow-up | A follow-up that uses the earlier turn | A-6 | Not run: the run holds no "
        "result for the question |",
        "| evidence-across-years | Evidence linking across two fiscal years | A-5 | Answered; "
        "missed: Speed, comparison |",
    ]
    assert "> - questions without a result: 1" in text


# --- UT-E-03 and UT-E-05: what the files say --------------------------------------------------


def test_ut_e_03_a_question_without_a_checker_is_listed_in_the_report(tmp_path: Path) -> None:
    """UT-E-03: the report counts and lists the question as not verified, names no checker
    for it, and carries the banner."""
    questions = [question("Q-1", checked_by=None), question("Q-2")]
    results = [answered("Q-1"), answered("Q-2")]
    folder = _run_folder(tmp_path, questions, results)

    outcome = write_report(folder)

    text = outcome.report_path.read_text("utf-8")
    assert "- Not verified by another member: 1 (Q-1)" in text
    assert "- Checkers: Test Checker B (1)" in text
    assert "questions not verified by another member: 1" in outcome.problems
    assert INCOMPLETE_BANNER in text
    # The file of the run keeps the question as the member wrote it: without a checker.
    stored = read_run_info(folder / RUN_FILE).questions[0]
    assert (stored.checked_by, stored.checked_on, stored.verified) == (None, None, False)


def test_ut_e_05_every_file_of_a_test_data_run_says_that_it_is_test_data(tmp_path: Path) -> None:
    """UT-E-05: the results, the facts of the run, both rating sheets, the adjudication
    sheet, and the report say "TEST DATA - not an evaluation result"."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results, test_data=True)
    same = {"Q-1": "correct", "Q-2": "correct", "Q-3": "correct"}
    _rate_both(folder, same, {**same, "Q-3": "wrong"})

    outcome = write_report(folder)

    assert outcome.test_data is True
    assert outcome.problems[0] == "the question set is marked as test data"
    first_lines = {
        path.name: path.read_text("utf-8-sig").splitlines()[0] for path in folder.iterdir()
    }
    assert first_lines[RESULTS_FILE] == json.dumps({"notice": TEST_DATA_NOTICE})
    for name in (*SHEET_FILES, ADJUDICATION_FILE):
        assert first_lines[name] == TEST_DATA_NOTICE
    assert json.loads((folder / RUN_FILE).read_text("utf-8"))["notice"] == TEST_DATA_NOTICE
    report = (folder / REPORT_FILE).read_text("utf-8").splitlines()
    assert report[2] == f"**{TEST_DATA_NOTICE}**"
    assert any(INCOMPLETE_BANNER in line for line in report)
    assert sorted(first_lines) == sorted(
        [RESULTS_FILE, RUN_FILE, *SHEET_FILES, ADJUDICATION_FILE, REPORT_FILE]
    )
    # The notice is a line of its own: the results and the ratings are read as before.
    assert read_results(folder / RESULTS_FILE) == results
    assert outcome.summary.disputed == ["Q-3"]


def test_ut_e_05_a_run_that_is_not_test_data_carries_no_notice(tmp_path: Path) -> None:
    """UT-E-05: without the mark no file says "test data"."""
    questions, results = _three()
    folder = _run_folder(tmp_path, questions, results)
    same = {"Q-1": "correct", "Q-2": "correct", "Q-3": "correct"}
    _rate_both(folder, same, {**same, "Q-3": "wrong"})

    outcome = write_report(folder)

    assert outcome.test_data is False
    for path in folder.iterdir():
        assert "TEST DATA" not in path.read_text("utf-8-sig")
    assert FIGURE_ACCURACY in (folder / REPORT_FILE).read_text("utf-8")
