"""Steps shown to the user and the tool events behind them (C6, U3).

A step describes something that really happened: a tool call, a tool error, the limit, the
second attempt, or an answer check. The descriptions are built by code from the arguments of
a call and from the evidence record, never from the model's text (BR-U3-53, BR-U3-56).
"""

from __future__ import annotations

import re
import time
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import (
    CALCULATION_ID_PATTERN,
    EVIDENCE_ID_PATTERN,
    FIGURE_ID_PATTERN,
    Step,
    StepKind,
    TokenUsage,
)

TEXT_LIMIT = 80
BLOCKED_PREFIX = "Tool call limit exceeded."
REPEATED_CALL = "REPEATED_CALL"
UNKNOWN_TOOL = "UNKNOWN_TOOL"
LIMIT_GUARD = "LIMIT_GUARD"
INVALID_ARGUMENTS = "INVALID_ARGUMENTS"

_ID_PATTERNS = "|".join(
    p.strip("^$") for p in (FIGURE_ID_PATTERN, EVIDENCE_ID_PATTERN, CALCULATION_ID_PATTERN)
)
# A whole ID in a tool result, and anything that looks like an ID inside a text to show.
_ID_RE = re.compile(rf"(?<![A-Za-z0-9-])(?:{_ID_PATTERNS})(?![A-Za-z0-9-])")
_ID_LIKE_RE = re.compile(_ID_PATTERNS)
_QUOTES = "\"'`‘’“”«»"

LINE_ITEM_NAMES = {
    "revenue": "revenue",
    "cost_of_revenue": "cost of revenue",
    "gross_profit": "gross profit",
    "research_and_development": "research and development expense",
    "operating_income": "operating income",
    "net_income": "net income",
    "eps_basic": "basic earnings per share",
    "eps_diluted": "diluted earnings per share",
    "total_assets": "total assets",
    "total_liabilities": "total liabilities",
    "total_equity": "total equity",
    "operating_cash_flow": "operating cash flow",
    "capital_expenditure": "capital expenditure",
}

LIMIT_TEXT = "The limit of {limit} {steps} was reached; no further searches are made."
_GENERIC_ERROR = "The request for this step was incomplete."
_CALCULATION_ERROR = "The calculation could not be done with these inputs."
_ERROR_TEXTS = {
    "EMPTY_QUERY": "The search request had no usable text.",
    "UNKNOWN_OPERATION": _CALCULATION_ERROR,
    "BAD_OPERANDS": _CALCULATION_ERROR,
    "UNSUPPORTED_OPERAND": _CALCULATION_ERROR,
    "DIVISION_BY_ZERO": _CALCULATION_ERROR,
    "INCOMPATIBLE_UNITS": "The values have different units and cannot be combined.",
    "NOT_COMPARABLE": (
        "The values are stated on different bases in the selected reports and cannot be "
        "compared directly."
    ),
    REPEATED_CALL: (
        "The same request was already made for this question; its earlier result is used."
    ),
    UNKNOWN_TOOL: "The request named a tool that does not exist.",
}
_OPERATION_WORDS = {
    "difference": "the change",
    "percent_change": "the percentage change",
    "ratio": "a ratio",
    "percent_of": "a percentage",
}


# --- Tool events (written by the tool gate to the custom stream channel) ------------------


class ToolStarted(TypedDict):
    """A tool is about to run."""

    type: Literal["tool_started"]
    call_id: str
    name: str
    arguments: dict[str, Any]
    at_ms: int


class ToolFinished(TypedDict):
    """A tool returned a result or an error that goes back to the model."""

    type: Literal["tool_finished"]
    call_id: str
    status: str
    error_code: str | None
    error_message: str | None
    returned_ids: list[str]
    duration_ms: int


class ToolRefused(TypedDict):
    """The gate did not run a tool (BR-U3-69 to BR-U3-71)."""

    type: Literal["tool_refused"]
    call_id: str
    name: str
    arguments: dict[str, Any]
    code: str
    at_ms: int


def tool_started(call_id: str, name: str, arguments: dict[str, Any], at_ms: int) -> ToolStarted:
    """Build the event that is written just before a tool runs."""
    return {
        "type": "tool_started",
        "call_id": call_id,
        "name": name,
        "arguments": arguments,
        "at_ms": at_ms,
    }


def tool_finished(
    call_id: str,
    status: str,
    duration_ms: int,
    *,
    returned: list[str] | None = None,
    error_code: str | None = None,
    error_message: str | None = None,
) -> ToolFinished:
    """Build the event that is written when a tool has returned."""
    return {
        "type": "tool_finished",
        "call_id": call_id,
        "status": status,
        "error_code": error_code,
        "error_message": error_message,
        "returned_ids": list(returned or []),
        "duration_ms": duration_ms,
    }


def tool_refused(
    call_id: str, name: str, arguments: dict[str, Any], code: str, at_ms: int
) -> ToolRefused:
    """Build the event that is written when the gate does not run a tool."""
    return {
        "type": "tool_refused",
        "call_id": call_id,
        "name": name,
        "arguments": arguments,
        "code": code,
        "at_ms": at_ms,
    }


# --- Descriptions --------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolStep:
    """The step of one tool call: its kind, its description, and its fiscal year."""

    kind: StepKind
    description: str
    fiscal_year: int | None


def _without_ids(text: str) -> str:
    """Remove everything that looks like an evidence, figure, or calculation ID, also
    inside a longer token, and collapse white space."""
    while True:
        cleaned = " ".join(_ID_LIKE_RE.sub(" ", text).split())
        if cleaned == text:
            return cleaned
        text = cleaned


def clean_text(value: object, limit: int = TEXT_LIMIT) -> str:
    """Make a query or a label safe to show: one line, no quotation marks, no control
    characters, no evidence ID, cut at a word end (BR-U3-56)."""
    text = value if isinstance(value, str) else ""
    kept = []
    for char in text:
        if char in _QUOTES:
            continue
        if char.isspace():
            kept.append(" ")
        elif not unicodedata.category(char).startswith("C"):
            kept.append(char)
    # After the quotation marks are gone, so that an ID cannot hide behind one.
    flat = _without_ids("".join(kept))
    if len(flat) <= limit:
        return flat
    head = flat[:limit]
    if " " in head[limit // 2 :]:
        head = head[: head.rindex(" ")]
    return head.rstrip(" ,;:") + "..."


def _year(arguments: Mapping[str, Any], key: str = "fiscal_year") -> int | None:
    value = arguments.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 1000 <= value <= 9999 else None


def _line_item_name(key: object) -> str:
    if isinstance(key, str) and key in LINE_ITEM_NAMES:
        return LINE_ITEM_NAMES[key]
    return f'"{clean_text(key, 40)}"'


def _operand(source: object, evidence: EvidenceRecord) -> tuple[str, int] | None:
    """The line item and fiscal year that one operand of a calculation stands for."""
    if not isinstance(source, str):
        return None
    figure = evidence.figure(source)
    if figure is not None:
        return (
            (figure.line_item, figure.fiscal_year) if figure.line_item in LINE_ITEM_NAMES else None
        )
    calculation = evidence.calculation(source)
    if calculation is None or calculation.fiscal_year is None:
        return None
    items = {item.line_item for item in evidence.source_figures(source)}
    if len(items) != 1 or not items <= LINE_ITEM_NAMES.keys():
        return None
    return items.pop(), calculation.fiscal_year


def _describe_calculation(arguments: Mapping[str, Any], evidence: EvidenceRecord) -> ToolStep:
    operation = arguments.get("operation")
    sources = arguments.get("operand_sources")
    operands = arguments.get("operands")
    count = len(operands) if isinstance(operands, list) else 0
    resolved = (
        [_operand(source, evidence) for source in sources] if isinstance(sources, list) else []
    )
    known = [item for item in resolved if item is not None]
    complete = bool(resolved) and len(known) == len(resolved)
    years = {year for _, year in known}

    if operation == "sum":
        year = years.pop() if complete and len(years) == 1 else None
        suffix = f" for FY{year}" if year is not None else ""
        return ToolStep(
            StepKind.CALCULATION, f"Calculating the total of {count} values{suffix}.", year
        )
    if complete and len(known) == 2:
        (item_a, year_a), (item_b, year_b) = known
        name_a, name_b = LINE_ITEM_NAMES[item_a], LINE_ITEM_NAMES[item_b]
        if operation in ("difference", "percent_change") and item_a == item_b and year_a != year_b:
            words = "change" if operation == "difference" else "percentage change"
            text = f"Calculating the {words} in {name_a} from FY{year_a} to FY{year_b}."
            return ToolStep(StepKind.CALCULATION, text, None)
        if operation == "ratio" and year_a == year_b:
            text = f"Calculating the ratio of {name_a} to {name_b} for FY{year_a}."
            return ToolStep(StepKind.CALCULATION, text, year_a)
        if operation == "percent_of" and year_a == year_b:
            text = f"Calculating {name_a} as a percentage of {name_b} for FY{year_a}."
            return ToolStep(StepKind.CALCULATION, text, year_a)
    words = _OPERATION_WORDS.get(operation, "a value") if isinstance(operation, str) else "a value"
    return ToolStep(StepKind.CALCULATION, f"Calculating {words} from {count} values.", None)


def describe_tool_call(
    name: str, arguments: Mapping[str, Any], evidence: EvidenceRecord
) -> ToolStep | None:
    """Describe a call that is about to run; ``None`` for a tool that does not exist.

    It never raises: a missing or odd argument gives a more general wording.
    """
    year = _year(arguments)
    report = f"the FY{year} annual report" if year is not None else "the annual report"
    if name == "search_report":
        query = clean_text(arguments.get("query"))
        text = f'Searching {report} for information on "{query}".'
        return ToolStep(StepKind.SEARCH, text, year)
    if name == "read_section":
        section = clean_text(arguments.get("section")) or "a section"
        return ToolStep(StepKind.READ_SECTION, f"Reading {section} of {report}.", year)
    if name == "find_financial_data":
        item = _line_item_name(arguments.get("line_item"))
        suffix = f" for FY{year}" if year is not None else ""
        return ToolStep(StepKind.FIGURE_LOOKUP, f"Retrieving reported {item}{suffix}.", year)
    if name == "calculate":
        return _describe_calculation(arguments, evidence)
    return None


def describe_tool_error(code: str | None, arguments: Mapping[str, Any]) -> str:
    """The wording of a tool error step (business rules Section 9)."""
    year = _year(arguments)
    label = f"FY{year}" if year is not None else "The requested year"
    if code == "YEAR_NOT_SELECTED":
        return f"{label} is not one of the selected years."
    if code == "UNKNOWN_SECTION":
        report = f"the FY{year} annual report" if year is not None else "the annual report"
        return f'No section "{clean_text(arguments.get("section"))}" was found in {report}.'
    if code == "UNKNOWN_LINE_ITEM":
        return (
            f'"{clean_text(arguments.get("line_item"), 40)}" is not one of the reported line items.'
        )
    if code == "YEAR_NOT_AVAILABLE":
        target = f"FY{year}" if year is not None else "that year"
        return f"The selected reports have no reported figures for {target}."
    return _ERROR_TEXTS.get(code or "", _GENERIC_ERROR)


def describe_limit(limit: int = 10) -> str:
    """The wording of the step for the first blocked call. With the limit of 10 it is the
    text of the design; a smaller limit, used only by tests and the live check, keeps the
    grammar right ("1 step")."""
    return LIMIT_TEXT.format(limit=limit, steps="step" if limit == 1 else "steps")


def describe_second_attempt(reason: str, calls_left: int) -> str:
    """The wording of the second-attempt step: ``check_failed`` or ``invalid_answer``."""
    if reason == "invalid_answer":
        return "The answer could not be read; writing it again."
    if calls_left > 0:
        return "Some statements could not be verified against the evidence; revising the answer."
    return (
        "Some statements could not be verified against the evidence; revising the answer from "
        "the evidence already found."
    )


def describe_check(attempt: int) -> str:
    """The wording of the answer-check step of an attempt."""
    if attempt == 1:
        return "Verifying citations and financial figures against the evidence."
    return "Verifying the revised answer's citations and financial figures against the evidence."


# --- Reading results -------------------------------------------------------------------------


def returned_ids(text: object) -> list[str]:
    """The evidence, figure, and calculation IDs in a tool result, each once, in order."""
    if not isinstance(text, str):
        return []
    return list(dict.fromkeys(_ID_RE.findall(text)))


@dataclass(frozen=True)
class BlockedCall:
    """A tool call that the limit did not let through."""

    call_id: str
    name: str
    arguments: dict[str, Any]


def is_blocked_message(message: BaseMessage) -> bool:
    """True for the tool message that LangChain writes for a call over the limit."""
    return isinstance(message, ToolMessage) and str(message.content).startswith(BLOCKED_PREFIX)


def blocked_calls(update: object, model_message: AIMessage | None) -> list[BlockedCall]:
    """The blocked calls that a limit update reports, named from the model message."""
    messages = update.get("messages") if isinstance(update, Mapping) else None
    if not isinstance(messages, list):
        return []
    requested = {call["id"]: call for call in (model_message.tool_calls if model_message else [])}
    found = []
    for message in messages:
        if not is_blocked_message(message):
            continue
        call = requested.get(message.tool_call_id)
        name = call["name"] if call else str(message.name or "")
        arguments = dict(call["args"]) if call else {}
        found.append(BlockedCall(str(message.tool_call_id), name, arguments))
    return found


def token_usage(message: object) -> TokenUsage:
    """The token usage that a model message reports, or zeros."""
    usage = getattr(message, "usage_metadata", None)
    if not isinstance(usage, Mapping):
        return TokenUsage()

    def number(key: str) -> int:
        value = usage.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    return TokenUsage(number("input_tokens"), number("output_tokens"), number("total_tokens"))


class StepRecorder:
    """Numbers the steps of one question from 1 and measures the time since its start
    (BR-U3-55)."""

    def __init__(self, started: float | None = None) -> None:
        self.started = time.monotonic() if started is None else started
        self.steps: list[Step] = []

    def elapsed_ms(self) -> int:
        """Milliseconds since the question started."""
        return max(0, int((time.monotonic() - self.started) * 1000))

    def add(self, kind: StepKind, description: str, fiscal_year: int | None = None) -> Step:
        """Add a step and return it."""
        step = Step(
            index=len(self.steps) + 1,
            kind=kind,
            description=description,
            fiscal_year=fiscal_year,
            elapsed_ms=self.elapsed_ms(),
        )
        self.steps.append(step)
        return step
