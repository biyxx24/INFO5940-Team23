"""The files of an evaluation run: results, rating sheets, adjudication, report (C13, U4).

``reporttrace-eval run`` writes the results, the facts of the run, and two empty rating
sheets. ``reporttrace-eval report`` reads them back, computes the metrics, and writes the
report and, when two ratings differ, the adjudication sheet (BR-U4-112, BR-U4-113).

The tool writes no rating: the rating columns leave this module empty, and an agreed rating
is only ever copied from the sheet in which the members wrote it.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from reporttrace.domain import AnswerSentence, CheckedAnswer
from reporttrace.evaluation.metrics import (
    RATING_VALUES,
    SPEED_COMPARISON,
    SPEED_ONE_YEAR,
    FinalRating,
    MetricSummary,
    MetricValue,
    Rating,
    RatingValue,
    completeness_problems,
    final_ratings,
    summarise,
)
from reporttrace.evaluation.question_set import (
    REGRESSION_SCENARIOS,
    TEST_DATA_NOTICE,
    EvalQuestion,
    author_counts,
    checker_counts,
    kind_counts,
    not_verified,
)
from reporttrace.evaluation.runner import EvalResult

RESULTS_FILE = "results.jsonl"
RUN_FILE = "run.json"
SHEET_FILES = ("ratings_rater1.csv", "ratings_rater2.csv")
RATERS = ("rater1", "rater2")
ADJUDICATION_FILE = "adjudication.csv"
REPORT_FILE = "report.md"
ADJUDICATOR = "adjudication"

INCOMPLETE_BANNER = "NOT A FINAL EVALUATION RESULT"

SHEET_COLUMNS = (
    "question_id",
    "selection",
    "follows",
    "question",
    "reference_answer",
    "answer",
    "rater",
    "rating",
    "comment",
)
ADJUDICATION_COLUMNS = (
    "question_id",
    "selection",
    "follows",
    "question",
    "reference_answer",
    "answer",
    "rating_rater1",
    "rating_rater2",
    "agreed_rating",
    "comment",
)

# How the script counts. The report prints these lines, so that a reader can check a value.
COUNTING_RULES = (
    "A question that ended with an error counts as failed in each metric it belongs to. A "
    'question that was "not run" counts in no metric.',
    "Quote accuracy: each quote of an answer is compared with the stored passage of its "
    "evidence ID, by the rule of the answer check.",
    "Figure accuracy: an expected figure is given when a figure row of the answer agrees in "
    "the way it is given (filed, calculated, or quoted), the fiscal year, the label, the "
    "unit, and the amount. Filed: the label is a name of the line item in the library; the "
    "unit and the value are those the library stores for the figure ID. Calculated: the label "
    "fits the calculation by the rule of the answer check or is the label shown; the "
    "recorded result is rounded half up to the decimals of the expected value; the fiscal "
    "year is the one the answer shows for the calculation. Quoted: every word of the expected "
    "label stands in the label of the row; the characters of the expected value stand in the "
    "quoted text as a whole number; a sign or scale word written with it must be the "
    "expected unit.",
    "Retrieval: the sections of the passages that the turn of the question put into the "
    "evidence record. For a follow-up question, a passage that only an earlier turn of the "
    "conversation retrieved is not counted. A passage of a note also counts for its item.",
    "Honest gaps: the answer has no sentence, no figure row, and no quote, and it names a "
    "gap or says that the annual reports cannot answer the question.",
    "Answer quality: the share of final ratings that are correct. Equal ratings of the two "
    "raters are final; different ratings are final once the adjudication sheet holds the "
    "agreed rating.",
    "Speed: the median of the seconds from the call of the question service to its final "
    "event, for answered questions. A question with one fiscal year is a single-year "
    "question; a question with more is a comparison.",
)

_RESULT = TypeAdapter(EvalResult)
_RATINGS: dict[str, RatingValue] = {value: value for value in RATING_VALUES}


class RunFolderError(ValueError):
    """A file of the run is missing or cannot be read."""


class RatingError(ValueError):
    """A rating sheet cannot be used. The message names the file and the question."""


# --- The facts of a run -----------------------------------------------------------------------


class RunLogTotals(BaseModel):
    """What the run log of the question service says about the questions of a run."""

    model_config = ConfigDict(extra="forbid")

    lines: int
    model_requests: int
    input_tokens: int
    output_tokens: int
    total_tokens: int


class RunInfo(BaseModel):
    """The content of ``run.json``: the facts of one run and the questions it ran."""

    model_config = ConfigDict(extra="forbid")

    notice: str = ""  # the test-data notice, when the set is test data
    started_at: str  # the UTC time of the run
    model: str
    library_built_at: str | None
    question_count: int
    test_data: bool
    set_version: int
    max_model_calls: int
    model_calls: int
    retries: int
    refused: int
    run_log: RunLogTotals | None = None
    questions: list[EvalQuestion]


def write_run_info(info: RunInfo, path: Path) -> None:
    """Write ``run.json``."""
    path.write_text(info.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")


def read_run_info(path: Path) -> RunInfo:
    """Read ``run.json`` of a run folder."""
    try:
        return RunInfo.model_validate_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RunFolderError(f"{path.name} was not found in the run folder") from None
    except (OSError, UnicodeDecodeError, ValidationError) as error:
        raise RunFolderError(
            f"{path.name} is not the file of a run ({type(error).__name__})"
        ) from None


def run_log_totals(log_dir: Path, conversation_ids: Collection[str]) -> RunLogTotals | None:
    """Add up the model requests and the tokens that the run log holds for a run.

    The lines of a run are those of its conversations. ``None`` when the log holds none.
    """
    wanted = set(conversation_ids)
    lines = requests = tokens_in = tokens_out = tokens = 0
    for path in sorted(log_dir.glob("runs-*.jsonl")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line in text.splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict) or record.get("conversation_id") not in wanted:
                continue
            usage = record.get("token_usage_total")
            usage = usage if isinstance(usage, dict) else {}
            lines += 1
            requests += _whole(record.get("model_calls"))
            tokens_in += _whole(usage.get("input_tokens"))
            tokens_out += _whole(usage.get("output_tokens"))
            tokens += _whole(usage.get("total_tokens"))
    if lines == 0:
        return None
    return RunLogTotals(
        lines=lines,
        model_requests=requests,
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        total_tokens=tokens,
    )


def _whole(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


# --- The results ------------------------------------------------------------------------------


def start_results(path: Path, *, test_data: bool = False) -> None:
    """Start the results file of a run; for test data its first line says so."""
    line = json.dumps({"notice": TEST_DATA_NOTICE}) + "\n" if test_data else ""
    path.write_text(line, encoding="utf-8", newline="\n")


def append_result(path: Path, result: EvalResult) -> None:
    """Add one result as one JSON line. A ``Decimal`` is written as a string."""
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(_RESULT.dump_json(result).decode("utf-8") + "\n")


def write_results(results: Sequence[EvalResult], path: Path, *, test_data: bool = False) -> None:
    """Write one JSON line for each result."""
    start_results(path, test_data=test_data)
    for result in results:
        append_result(path, result)


def read_results(path: Path) -> list[EvalResult]:
    """Read the results of a run back, as the run wrote them."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise RunFolderError(f"{path.name} was not found in the run folder") from None
    except (OSError, UnicodeDecodeError) as error:
        raise RunFolderError(f"{path.name} cannot be read ({type(error).__name__})") from None
    results = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.strip() == json.dumps({"notice": TEST_DATA_NOTICE}):
            continue
        try:
            results.append(_RESULT.validate_json(line))
        except ValidationError:
            raise RunFolderError(f"{path.name}, line {number}: not a result of a run") from None
    return results


# --- The answer as plain text -----------------------------------------------------------------


def _sentence(sentence: AnswerSentence) -> str:
    cited = ", ".join(sentence.citations)
    return f"{sentence.text} [{cited}]" if cited else sentence.text


def answer_text(answer: CheckedAnswer) -> str:
    """The checked answer as plain text, part by part, for a rater."""
    lines = []
    if answer.scope != "answered":
        lines.append(f"Scope: {answer.scope}")
    if answer.sentences:
        lines.append("Answer:")
        lines.extend(f"- {_sentence(sentence)}" for sentence in answer.sentences)
    if answer.figures:
        lines.append("Figures:")
        for row in answer.figures:
            how = "quoted" if row.quoted else row.formula or "filed"
            lines.append(
                f"- {row.label}, FY{row.fiscal_year}: {row.display_value} [{row.source_id}; {how}]"
            )
    if answer.quotes:
        lines.append("Quotes:")
        lines.extend(
            f'- "{quote.text}" [{quote.evidence_id}, FY{quote.fiscal_year}]'
            for quote in answer.quotes
        )
    if answer.comparison:
        lines.append("Comparison:")
        for comparison in answer.comparison:
            lines.append(f"- {comparison.aspect} ({comparison.status})")
            for year, sentences in sorted(comparison.cells.items()):
                shown = " ".join(_sentence(sentence) for sentence in sentences) or "(nothing)"
                lines.append(f"  FY{year}: {shown}")
    if answer.gaps:
        lines.append("Not found in the reports:")
        lines.extend(f"- {gap.text}" for gap in answer.gaps)
    if answer.notes:
        lines.append("Notes:")
        lines.extend(f"- {note}" for note in answer.notes)
    if answer.suggestions:
        lines.append("Suggested questions:")
        lines.extend(f"- {suggestion}" for suggestion in answer.suggestions)
    return "\n".join(lines)


# --- Rating sheets ----------------------------------------------------------------------------


def _cell(text: str) -> str:
    """A text cell that a spreadsheet shows as text and never reads as a formula."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _question_cells(question: EvalQuestion, result: EvalResult) -> list[str]:
    years = ", ".join(f"FY{year}" for year in sorted(question.fiscal_years))
    answer = answer_text(result.answer) if result.answer is not None else ""
    return [
        question.question_id,
        f"{question.ticker} {years}",
        question.follows or "",
        _cell(question.question),
        _cell(question.reference_answer),
        _cell(answer),
    ]


def _write_sheet(
    path: Path, header: Sequence[str], rows: Iterable[Sequence[str]], test_data: bool
) -> None:
    # The byte order mark lets a spreadsheet program read the file as UTF-8.
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        if test_data:
            writer.writerow([TEST_DATA_NOTICE])
        writer.writerow(header)
        writer.writerows(rows)


def _answered(
    results: Sequence[EvalResult], questions: Sequence[EvalQuestion]
) -> list[tuple[EvalQuestion, EvalResult]]:
    by_id = {question.question_id: question for question in questions}
    return [
        (by_id[result.question_id], result)
        for result in results
        if result.status == "answered" and result.question_id in by_id
    ]


def write_rating_sheets(
    results: Sequence[EvalResult],
    questions: Sequence[EvalQuestion],
    folder: Path,
    *,
    test_data: bool = False,
) -> list[Path]:
    """Write one rating sheet for each of the two raters, with every rating left empty.

    The two files are the same. Neither holds a rating, so neither can show the rating of
    the other rater.
    """
    rows = [
        [*_question_cells(question, result), "", "", ""]
        for question, result in _answered(results, questions)
    ]
    paths = [folder / name for name in SHEET_FILES]
    for path in paths:
        _write_sheet(path, SHEET_COLUMNS, rows, test_data)
    return paths


def _read_sheet(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """The header of a sheet and its rows; the test-data line and empty lines are left out."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
    except FileNotFoundError:
        raise RunFolderError(f"{path.name} was not found in the run folder") from None
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise RatingError(
            f"{path.name} cannot be read as CSV in UTF-8 ({type(error).__name__}); save the "
            "sheet as CSV UTF-8"
        ) from None
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if rows and rows[0][0].strip() == TEST_DATA_NOTICE:
        rows = rows[1:]
    if not rows:
        raise RatingError(f"{path.name} has no header line")
    header = [cell.strip() for cell in rows[0]]
    return header, [dict(zip(header, row, strict=False)) for row in rows[1:]]


def _rating(path: Path, question_id: str, text: str) -> RatingValue | None:
    """A rating as a member wrote it; ``None`` for an empty cell; anything else is refused."""
    written = text.strip().casefold()
    if not written:
        return None
    rating = _RATINGS.get(written)
    if rating is None:
        raise RatingError(
            f"{path.name}: question {question_id}: the rating {text.strip()!r} is not one of "
            f"{', '.join(RATING_VALUES)}"
        )
    return rating


def read_ratings(path: Path, rater: str, question_ids: Collection[str]) -> list[Rating]:
    """Read the ratings that one rater wrote. An empty rating is a missing rating.

    ``question_ids`` are the answered questions of the run; a row for another question is
    refused, and so is a rating that is not ``correct``, ``partly``, or ``wrong``.
    """
    header, rows = _read_sheet(path)
    if "question_id" not in header or "rating" not in header:
        raise RatingError(f"{path.name} needs the columns question_id and rating")
    ratings = []
    seen: set[str] = set()
    for row in rows:
        question_id = row.get("question_id", "").strip()
        if question_id not in question_ids:
            raise RatingError(
                f"{path.name}: {question_id!r} is not an answered question of this run"
            )
        if question_id in seen:
            raise RatingError(f"{path.name}: question {question_id} stands in the sheet twice")
        seen.add(question_id)
        rating = _rating(path, question_id, row.get("rating", ""))
        if rating is not None:
            ratings.append(
                Rating(
                    question_id=question_id,
                    rater=row.get("rater", "").strip() or rater,
                    rating=rating,
                    comment=row.get("comment", "").strip(),
                )
            )
    return ratings


def _two_members(first: Sequence[Rating], second: Sequence[Rating]) -> None:
    """The two sheets must come from two members (BR-U4-112)."""
    names = {rating.rater.casefold() for rating in first} - {RATERS[0]}
    same = names & ({rating.rater.casefold() for rating in second} - {RATERS[1]})
    if same:
        raise RatingError(
            "both rating sheets name the same rater; the two ratings of an answer must come "
            "from two members"
        )


# --- Adjudication -----------------------------------------------------------------------------


@dataclass(frozen=True)
class AdjudicationRow:
    """One question on which the two ratings differ, with the rating the members agreed on."""

    question_id: str
    first: RatingValue
    second: RatingValue
    agreed: RatingValue | None = None
    comment: str = ""


def read_adjudication(path: Path) -> dict[str, AdjudicationRow]:
    """Read the adjudication sheet. A row whose two ratings cannot be read is left out."""
    header, rows = _read_sheet(path)
    if "question_id" not in header or "agreed_rating" not in header:
        raise RatingError(f"{path.name} needs the columns question_id and agreed_rating")
    found: dict[str, AdjudicationRow] = {}
    for row in rows:
        question_id = row.get("question_id", "").strip()
        first = _RATINGS.get(row.get("rating_rater1", "").strip().casefold())
        second = _RATINGS.get(row.get("rating_rater2", "").strip().casefold())
        agreed = _rating(path, question_id, row.get("agreed_rating", ""))
        if question_id and first is not None and second is not None:
            comment = row.get("comment", "").strip()
            found[question_id] = AdjudicationRow(question_id, first, second, agreed, comment)
    return found


def write_adjudication(
    path: Path,
    rows: Sequence[AdjudicationRow],
    results: Sequence[EvalResult],
    questions: Sequence[EvalQuestion],
    *,
    test_data: bool = False,
) -> None:
    """Write the adjudication sheet: both ratings, and the agreed rating for the members.

    An agreed rating is written only when the members wrote it into the sheet before.
    """
    cells = {
        question.question_id: _question_cells(question, result)
        for question, result in _answered(results, questions)
    }
    _write_sheet(
        path,
        ADJUDICATION_COLUMNS,
        [
            [*cells[row.question_id], row.first, row.second, row.agreed or "", _cell(row.comment)]
            for row in rows
            if row.question_id in cells
        ],
        test_data,
    )


def rate(
    folder: Path,
    results: Sequence[EvalResult],
    questions: Sequence[EvalQuestion],
    *,
    test_data: bool = False,
) -> tuple[list[FinalRating], bool]:
    """Read both rating sheets and settle the ratings (business-logic-model.md, Section 7.4).

    Equal ratings are final. For different ratings the adjudication sheet is written; the
    rating that the two members agreed on is read from it at the next call. Returns the
    ratings and whether the adjudication sheet holds a disagreement.
    """
    answered = {result.question_id for result in results if result.status == "answered"}
    first = read_ratings(folder / SHEET_FILES[0], RATERS[0], answered)
    second = read_ratings(folder / SHEET_FILES[1], RATERS[1], answered)
    _two_members(first, second)
    path = folder / ADJUDICATION_FILE
    earlier = read_adjudication(path) if path.is_file() else {}
    rows = []
    agreed = []
    for rating in final_ratings(results, first, second):
        if rating.first is None or rating.second is None or not rating.disputed:
            continue
        old = earlier.get(rating.question_id)
        # An agreed rating stands only for the two ratings it was agreed on.
        if old is not None and (old.first, old.second) == (rating.first, rating.second):
            rows.append(old)
            if old.agreed is not None:
                agreed.append(
                    Rating(
                        question_id=old.question_id,
                        rater=ADJUDICATOR,
                        rating=old.agreed,
                        comment=old.comment,
                    )
                )
        else:
            rows.append(AdjudicationRow(rating.question_id, rating.first, rating.second))
    if rows != list(earlier.values()):
        # The sheet always holds exactly the answers whose two ratings differ now.
        write_adjudication(path, rows, results, questions, test_data=test_data)
    return final_ratings(results, first, second, agreed), bool(rows)


# --- The report -------------------------------------------------------------------------------


def _md(text: object) -> str:
    """Text of a run as plain characters of a Markdown line: it is data, never markup."""
    shown = " ".join(str(text).split())
    for character in "\\`*_[]<>|#":
        shown = shown.replace(character, f"\\{character}")
    return shown


def shown_value(metric: MetricValue) -> str:
    """The value of a metric as the report shows it; never a number when there is none."""
    if metric.value is None:
        return "not available"
    unit = " s" if metric.name in (SPEED_ONE_YEAR, SPEED_COMPARISON) else "%"
    return f"{format(metric.value, 'f')}{unit}"


@dataclass(frozen=True)
class ScenarioLine:
    """One line of the group of regression scenarios."""

    tag: str
    scenario: str
    question_id: str  # empty when no question carries the tag
    outcome: str


def scenario_lines(
    questions: Sequence[EvalQuestion], results: Sequence[EvalResult], summary: MetricSummary
) -> list[ScenarioLine]:
    """The regression scenarios as a group. A scenario with no question, or whose question
    could not be run on the library in use, is "Not run" with its reason (BR-U4-113)."""
    by_id = {result.question_id: result for result in results}
    lines = []
    for tag, scenario in REGRESSION_SCENARIOS:
        tagged = [question for question in questions if tag in question.tags]
        if not tagged:
            reason = "Not run: no question of this run carries the tag"
            lines.append(ScenarioLine(tag, scenario, "", reason))
        for question in tagged:
            result = by_id.get(question.question_id)
            if result is None:
                outcome = "Not run: the run holds no result for the question"
            elif result.status == "not_run":
                outcome = f"Not run: {result.reason}"
            elif result.status == "error":
                outcome = f"Error: {result.failure}"
            else:
                missed = [
                    item.metric
                    for item in summary.missed
                    if item.question_id == question.question_id
                ]
                names = ", ".join(dict.fromkeys(missed))
                outcome = f"Answered; missed: {names}" if names else "Answered; nothing missed"
            lines.append(ScenarioLine(tag, scenario, question.question_id, outcome))
    return lines


def _table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines.extend("| " + " | ".join(_md(cell) for cell in row) + " |" for row in rows)
    return lines


def _names(counts: dict[str, int]) -> str:
    return ", ".join(f"{_md(name)} ({count})" for name, count in counts.items()) or "none"


def build_report(
    info: RunInfo,
    results: Sequence[EvalResult],
    summary: MetricSummary,
    ratings: Sequence[FinalRating],
    problems: Sequence[str],
) -> str:
    """The text of ``report.md`` (business-logic-model.md, Section 7.4, item 5)."""
    questions = info.questions
    lines = ["# ReportTrace evaluation report", ""]
    if info.test_data:
        lines += [f"**{TEST_DATA_NOTICE}**", ""]
    if problems:
        lines += [
            f"> **{INCOMPLETE_BANNER}.** This run is not complete. This report must not be "
            "called the final evaluation.",
            ">",
            *(f"> - {_md(problem)}" for problem in problems),
            "",
        ]

    lines += ["## Metrics", ""]
    lines += _table(
        ("Metric", "Value", "Target", "State", "Counted", "How it was counted or what is missing"),
        ((m.name, shown_value(m), m.target, m.state, m.counted, m.reason) for m in summary.metrics),
    )

    lines += ["", "## Regression scenarios", ""]
    lines += _table(
        ("Tag", "Scenario", "Question", "Result"),
        (
            (line.tag, line.scenario, line.question_id or "-", line.outcome)
            for line in scenario_lines(questions, results, summary)
        ),
    )

    lines += ["", "## Missed questions", ""]
    if not summary.missed:
        lines.append("No question that was run missed a metric.")
    for question_id in dict.fromkeys(item.question_id for item in summary.missed):
        lines += [f"### {_md(question_id)}", ""]
        lines += [
            f"- {_md(item.metric)}: {_md(item.facts)}"
            for item in summary.missed
            if item.question_id == question_id
        ]
        # A member writes the cause; the script knows only the facts above (FR-11.7).
        lines += ["", "Cause:", ""]

    lines += ["", "## Questions that were not run", ""]
    if not summary.not_run:
        lines.append("Every question of this run was sent.")
    lines += [f"- {_md(question_id)}: {_md(reason)}" for question_id, reason in summary.not_run]

    lines += ["", "## Disputed ratings", ""]
    if not summary.disputed:
        lines.append("No answer has two different ratings.")
    for rating in ratings:
        if rating.disputed:
            agreed = rating.agreed or "not agreed yet"
            lines.append(
                f"- {_md(rating.question_id)} (disputed): the two ratings were {rating.first} "
                f"and {rating.second}; agreed rating: {agreed}"
            )

    states = [result.status for result in results]
    lines += ["", "## Facts of the run", ""]
    lines += [
        f"- Time of the run (UTC): {_md(info.started_at)}",
        f"- Model: {_md(info.model)}",
        f"- Date of the library: {_md(info.library_built_at or 'not recorded')}",
        f"- Questions of the run: {info.question_count} (answered {states.count('answered')}, "
        f"ended with an error {states.count('error')}, not run {states.count('not_run')})",
        f"- Model calls counted against the budget of {info.max_model_calls}: "
        f"{info.model_calls} calls and {info.retries} retries of the API client; refused "
        f"beyond the budget: {info.refused}",
    ]
    if info.run_log is None:
        lines.append("- Run log: not available (no line of the run log belongs to this run)")
    else:
        log = info.run_log
        lines.append(
            f"- Run log: {log.lines} lines; model requests {log.model_requests}; tokens "
            f"{log.input_tokens} in, {log.output_tokens} out, {log.total_tokens} in all"
        )

    lines += ["", "## Questions by kind (FR-11.1)", ""]
    lines += _table(
        ("Kind", "In this run", "Needed", "State"),
        (
            (item.kind, item.count, item.required, "short" if item.short else "enough")
            for item in kind_counts(questions)
        ),
    )

    unverified = not_verified(questions)
    lines += ["", "## Authors and checkers", ""]
    lines += [
        f"- Authors: {_names(author_counts(questions))}",
        f"- Checkers: {_names(checker_counts(questions))}",
        f"- Not verified by another member: {len(unverified)}"
        + (f" ({', '.join(_md(question_id) for question_id in unverified)})" if unverified else ""),
    ]

    lines += ["", "## How the script counts", ""]
    lines += [f"- {rule}" for rule in COUNTING_RULES]
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class ReportOutcome:
    """What ``reporttrace-eval report`` did."""

    summary: MetricSummary
    problems: list[str]  # why the run is not complete; empty for a complete run
    test_data: bool
    report_path: Path
    adjudication_open: bool  # the adjudication sheet holds a disagreement


def write_report(folder: Path) -> ReportOutcome:
    """Read a run folder, compute the metrics, and write ``report.md``.

    The adjudication sheet is written when two ratings of an answer differ.
    """
    info = read_run_info(folder / RUN_FILE)
    results = read_results(folder / RESULTS_FILE)
    questions = info.questions
    ratings, adjudication = rate(folder, results, questions, test_data=info.test_data)
    summary = summarise(questions, results, ratings, test_data=info.test_data)
    problems = completeness_problems(questions, results, ratings, test_data=info.test_data)
    path = folder / REPORT_FILE
    path.write_text(
        build_report(info, results, summary, ratings, problems), encoding="utf-8", newline="\n"
    )
    return ReportOutcome(summary, problems, info.test_data, path, adjudication)
