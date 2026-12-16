"""The evaluation question set and its loader (C13, U4; BR-U4-105 to BR-U4-107).

The members of the team write the set by hand. This module only reads it: it never fills in
``author``, ``checked_by``, or ``checked_on`` (BR-U4-106), and every model is frozen, so no
code can change a question after it was read.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from reporttrace.agent.service import QUESTION_MAX_LENGTH
from reporttrace.domain import (
    MAX_FISCAL_YEAR,
    MAX_SELECTED_YEARS,
    MIN_FISCAL_YEAR,
    TICKER_PATTERN,
)

Ticker = Annotated[str, StringConstraints(pattern=TICKER_PATTERN)]
FiscalYearNumber = Annotated[int, Field(ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)]
Kind = Literal["text", "figure", "comparison", "unanswerable"]
GivenAs = Literal["filed", "calculated", "quoted"]

KINDS: tuple[Kind, ...] = ("text", "figure", "comparison", "unanswerable")
# The numbers of questions of each kind that FR-11.1 asks for.
REQUIRED_BY_KIND: dict[str, int] = {"text": 10, "figure": 8, "comparison": 6, "unanswerable": 6}

QUESTION_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
# An item, or an item and a note (FR-11.6).
SECTION_PATTERN = r"Item \d{1,2}[A-C]?(, Note \d{1,2})?"

TEST_DATA_NOTICE = "TEST DATA - not an evaluation result"

# The eight regression scenarios of the request (business-logic-model.md, Section 7.6).
# These are names of tags. Which company a tagged question is about is written in the
# question set by a member, never here.
REGRESSION_SCENARIOS: tuple[tuple[str, str], ...] = (
    ("revenue-total-vs-net-sales", "Total revenues and net sales of a retailer are not mixed"),
    ("revenue-basis-across-years", "The revenue basis of a pharmaceutical company across years"),
    ("stock-split-eps", "Diluted earnings per share before and after a stock split"),
    ("capex-share-of-ocf", "Capital expenditure as a share of operating cash flow"),
    ("metric-not-in-list", "A metric that the library does not have"),
    ("outside-reports", "A question that the reports cannot answer"),
    ("follow-up", "A follow-up that uses the earlier turn"),
    ("evidence-across-years", "Evidence linking across two fiscal years"),
)


class _Frozen(BaseModel):
    """Base of the models of the set: no unknown field, and no change after reading."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ExpectedFigure(_Frozen):
    """One figure that a correct answer gives."""

    label: str
    fiscal_year: FiscalYearNumber
    value: Decimal  # written as a string in the file; always a finite number
    unit: str
    given_as: GivenAs

    @field_validator("label")
    @classmethod
    def _label_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value.strip()

    @field_validator("unit")
    @classmethod
    def _unit_trimmed(cls, value: str) -> str:
        return value.strip()

    @field_validator("value", mode="before")
    @classmethod
    def _value_as_text(cls, value: object) -> object:
        # A number of the file would lose the decimals that the member wrote, and the
        # decimals are the precision of the comparison.
        if not isinstance(value, (str, Decimal)):
            raise ValueError("write the value as a string, in quotation marks")
        return value


class EvalQuestion(_Frozen):
    """One question of the set, with what a correct answer holds."""

    question_id: Annotated[str, StringConstraints(pattern=QUESTION_ID_PATTERN)]
    kind: Kind
    ticker: Ticker
    fiscal_years: Annotated[
        list[FiscalYearNumber], Field(min_length=1, max_length=MAX_SELECTED_YEARS)
    ]
    question: Annotated[str, StringConstraints(min_length=1, max_length=QUESTION_MAX_LENGTH)]
    follows: str | None = None
    expected_figures: list[ExpectedFigure] = Field(default_factory=list)
    expected_sections: list[str] = Field(default_factory=list)
    reference_answer: str = ""
    tags: list[str] = Field(default_factory=list)
    author: str
    checked_by: str | None = None
    checked_on: date | None = None

    @field_validator("question")
    @classmethod
    def _question_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("fiscal_years")
    @classmethod
    def _years_once(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("a fiscal year may be named only once")
        return value

    @field_validator("expected_sections")
    @classmethod
    def _sections_named(cls, value: list[str]) -> list[str]:
        for section in value:
            if not re.fullmatch(SECTION_PATTERN, section):
                raise ValueError(
                    f'{section!r} is not an item ("Item 7") or an item and a note '
                    '("Item 8, Note 12")'
                )
        return value

    @field_validator("tags")
    @classmethod
    def _tags_not_blank(cls, value: list[str]) -> list[str]:
        if any(not tag.strip() for tag in value):
            raise ValueError("a tag must not be empty")
        return [tag.strip() for tag in value]

    @field_validator("author")
    @classmethod
    def _author_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty: name the member who wrote the question")
        return value.strip()

    @field_validator("checked_by")
    @classmethod
    def _checker_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            raise ValueError("must be a name, or be left out while the question is not checked")
        return value.strip()

    @model_validator(mode="after")
    def _fields_agree(self) -> EvalQuestion:
        problems = []
        if self.kind == "figure" and not self.expected_figures:
            problems.append("expected_figures: a question of kind figure needs at least one")
        if self.kind == "unanswerable" and self.expected_figures:
            problems.append("expected_figures: a question of kind unanswerable has none")
        if self.follows is not None and self.follows == self.question_id:
            problems.append("follows: a question cannot follow itself")
        if self.checked_by is not None:
            if self.checked_by.casefold() == self.author.casefold():
                problems.append("checked_by: the checker must be another member than the author")
            if self.checked_on is None:
                problems.append("checked_on: the date of the check is missing")
        elif self.checked_on is not None:
            problems.append("checked_on: a date is given, but checked_by names no member")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    @property
    def verified(self) -> bool:
        """True when another member checked the question against the filing (FR-11.3)."""
        return self.checked_by is not None

    @property
    def is_comparison(self) -> bool:
        """True when the question selects more than one fiscal year (FR-2.3)."""
        return len(self.fiscal_years) > 1


class EvalSet(_Frozen):
    """The whole question set. ``test_data`` marks a fixture: every output says so."""

    version: int
    test_data: bool = False
    questions: list[EvalQuestion]

    @model_validator(mode="after")
    def _questions_agree(self) -> EvalSet:
        problems = []
        seen: dict[str, EvalQuestion] = {}
        for question in self.questions:
            name = f"question {question.question_id}"
            if question.question_id in seen:
                problems.append(f"{name}: question_id: the ID is used more than once")
                continue
            parent = seen.get(question.follows) if question.follows is not None else None
            if question.follows is not None and parent is None:
                problems.append(
                    f"{name}: follows: {question.follows!r} is not a question that stands "
                    "before it in the set"
                )
            elif parent is not None and (
                parent.ticker != question.ticker
                or set(parent.fiscal_years) != set(question.fiscal_years)
            ):
                problems.append(
                    f"{name}: follows: {question.follows!r} has another company or other "
                    "fiscal years"
                )
            seen[question.question_id] = question
        if problems:
            raise ValueError("; ".join(problems))
        return self


class QuestionSetError(ValueError):
    """The question set cannot be used. Each problem names its question and its field."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))


def _question_name(data: object, index: int) -> str:
    """The ID that the file gives the question at an index, for an error message."""
    question_id: object = None
    if isinstance(data, dict):
        questions = data.get("questions")
        if isinstance(questions, list) and index < len(questions):
            item = questions[index]
            if isinstance(item, dict):
                question_id = item.get("question_id")
    number = f"number {index + 1} in the file"
    if isinstance(question_id, str) and question_id.strip():
        return f"question {question_id} ({number})"
    return f"the question without an ID ({number})"


def _field_path(parts: Sequence[Any]) -> str:
    path = ""
    for part in parts:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}" if path else str(part)
    return path


def _problems(error: ValidationError, data: object) -> list[str]:
    """One line for each mistake: the question, the field, and what is wrong."""
    lines = []
    for item in error.errors(include_url=False, include_input=False):
        location = list(item["loc"])
        message = str(item["msg"]).removeprefix("Value error, ")
        prefix = ""
        if len(location) >= 2 and location[0] == "questions" and isinstance(location[1], int):
            prefix = _question_name(data, location[1]) + ": "
            location = location[2:]
        path = _field_path(location)
        if path:
            lines.append(f"{prefix}{path}: {message}")
        else:
            # A check of a whole question or of the whole set: it names its own fields.
            lines.extend(f"{prefix}{part}" for part in message.split("; "))
    return lines


def load_question_set(path: Path) -> EvalSet:
    """Read and validate the question set (business-logic-model.md, Section 7.1).

    A mistake stops the load with ``QuestionSetError``. A question without ``checked_by``
    is loaded; it counts as "not verified".
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise QuestionSetError(
            [f"the file cannot be read as UTF-8 text: {type(error).__name__}"]
        ) from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise QuestionSetError(
            [f"the file is not valid JSON: line {error.lineno}, column {error.colno}: {error.msg}"]
        ) from None
    try:
        return EvalSet.model_validate(data)
    except ValidationError as error:
        raise QuestionSetError(_problems(error, data)) from None


# --- What the set holds (BR-U4-106, BR-U4-107) ---------------------------------------------


@dataclass(frozen=True)
class KindCount:
    """The number of questions of one kind against the number that FR-11.1 asks for."""

    kind: str
    count: int
    required: int

    @property
    def short(self) -> bool:
        return self.count < self.required


def kind_counts(questions: Sequence[EvalQuestion]) -> list[KindCount]:
    """The number of questions of each kind against 10, 8, 6, and 6."""
    return [
        KindCount(kind, sum(1 for question in questions if question.kind == kind), required)
        for kind, required in REQUIRED_BY_KIND.items()
    ]


def not_verified(questions: Sequence[EvalQuestion]) -> list[str]:
    """The IDs of the questions that no other member has checked yet."""
    return [question.question_id for question in questions if not question.verified]


def author_counts(questions: Sequence[EvalQuestion]) -> dict[str, int]:
    """How many questions each member wrote, by name."""
    counts: dict[str, int] = {}
    for question in questions:
        counts[question.author] = counts.get(question.author, 0) + 1
    return dict(sorted(counts.items()))


def checker_counts(questions: Sequence[EvalQuestion]) -> dict[str, int]:
    """How many questions each member checked, by name."""
    counts: dict[str, int] = {}
    for question in questions:
        if question.checked_by is not None:
            counts[question.checked_by] = counts.get(question.checked_by, 0) + 1
    return dict(sorted(counts.items()))


def scenario_questions(questions: Sequence[EvalQuestion]) -> dict[str, list[str]]:
    """For each regression scenario, the IDs of the questions that carry its tag."""
    return {
        tag: [question.question_id for question in questions if tag in question.tags]
        for tag, _scenario in REGRESSION_SCENARIOS
    }


def describe_set(eval_set: EvalSet) -> list[str]:
    """The report of the loader: the counts by kind, by author, and of unverified questions."""
    questions = eval_set.questions
    lines = [TEST_DATA_NOTICE] if eval_set.test_data else []
    lines.append(f"Question set, version {eval_set.version}: {len(questions)} questions.")
    lines.append("Questions by kind, against FR-11.1:")
    for item in kind_counts(questions):
        state = f"short by {item.required - item.count}" if item.short else "enough"
        lines.append(f"- {item.kind}: {item.count} of {item.required} ({state})")
    lines.append("Questions by author:")
    lines.extend(f"- {name}: {count}" for name, count in author_counts(questions).items())
    lines.append("Questions by checker:")
    checkers = checker_counts(questions)
    lines.extend(f"- {name}: {count}" for name, count in checkers.items())
    if not checkers:
        lines.append("- none")
    open_ids = not_verified(questions)
    lines.append(f"Not verified (no checker yet): {len(open_ids)}")
    lines.extend(f"- {question_id}" for question_id in open_ids)
    missing = [tag for tag, ids in scenario_questions(questions).items() if not ids]
    lines.append(f"Regression scenarios without a question: {len(missing)}")
    lines.extend(f"- {tag}" for tag in missing)
    return lines
