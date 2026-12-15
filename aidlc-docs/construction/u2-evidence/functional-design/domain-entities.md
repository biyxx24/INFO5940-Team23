# Domain Entities: U2 Evidence

U2 uses the U0 domain types in `domain.py` and adds the types below. Types in `domain.py` stay frozen dataclasses; the model's output schema is Pydantic (`component-methods.md` C6, Q2 and Q4 of Application Design).

## 1. Existing Types Used by U2

| Type | Where | Use in U2 |
| --- | --- | --- |
| `Selection` | `domain.py` | The company and years; tools read it only from `AgentContext` (FR-2.4) |
| `Passage`, `Figure` | `domain.py` (U1) | Returned by the tools and stored in the evidence |
| `Calculation` | `domain.py` | Result of `calculate` |
| `AnswerSentence`, `FigureRow`, `QuoteItem`, `ComparisonRow`, `GapItem`, `CheckedAnswer` | `domain.py` | Built by `build_checked_answer` |
| `CheckFailure`, `CheckResult`, `RemovedItem` | `domain.py` | Produced by the check |
| `PassageIndex`, `PassageStore`, `FigureStore` | `storage/` (U1) | Read by the tools |

## 2. Changes to Existing Types

| Type | Change | Reason |
| --- | --- | --- |
| `Calculation` | Add `based_on_quoted: bool` and `fiscal_year: int or None` (the year of the inputs when all inputs share one year, otherwise `None`) | FR-6.5 label; the Figures part shows a year for each row (FR-3.7) |
| `domain.py` | Add `CALCULATION_ID_PATTERN = r"^CALC-\d{3}$"` | Question 3: the check tells an ID's kind from its pattern |
| `Calculation` | *Added by UC-3 (peer review, 2026-12-15):* `unit: str or None = None`, the unit of the result (`USD`, `USD/shares`, `percent`, `ratio`, `{unit a} per {unit b}`), or `None` when it cannot be confirmed | BR-U2-57: a result is shown and compared with its unit |
| `FigureRow` | *Added by UC-3:* `source_report: int or None = None`, the fiscal year of the report that filed the value; `None` for a calculation | FR-6.2: a figure is shown with its source report (BR-U2-63) |
| `ComparisonRow` | *Changed by UC-3:* `status` may also be `incomplete` (set by code when a row lost a year in the check). The field is still a `str`; U4 must show the new value | BR-U2-64 |

## 3. New Types

### 3.1 `ToolError` (`tools/errors.py`)

An exception with `code: str` and `message: str`. The message is written for the model and says how to correct the call. Codes:

| Code | Raised by | When |
| --- | --- | --- |
| `YEAR_NOT_SELECTED` | `search_report`, `read_section` | The year is not in the selection |
| `YEAR_NOT_AVAILABLE` | `find_financial_data` | No selected report holds any value for that year |
| `UNKNOWN_SECTION` | `read_section` | The label is not a section of that year's report |
| `UNKNOWN_LINE_ITEM` | `find_financial_data` | The key is not in the fixed list |
| `EMPTY_QUERY` | `search_report` | The query is empty or longer than 300 characters |
| `UNKNOWN_OPERATION` | `calculate` | Not one of the five operations |
| `BAD_OPERANDS` | `calculate` | Wrong number of operands, an operand that is not a number, or lists of different lengths |
| `UNSUPPORTED_OPERAND` | `calculate` | An operand does not match its source (Question 2) |
| `DIVISION_BY_ZERO` | `calculate` | A divisor is zero |
| `INCOMPATIBLE_UNITS` | `calculate` | *Added by UC-3:* the operands do not have one unit, or a unit cannot be confirmed (BR-U2-57) |
| `NOT_COMPARABLE` | `calculate` | *Added by UC-3:* the operands are stated on different bases, are different line items, or are in the wrong order for a change (BR-U2-59) |
| `LIBRARY_FAULT` | `search_report` | *Added by UC-3:* the index gives no usable passage although SQLite holds text for that year (BR-U2-55) |

*Added by UC-3:* `LibraryFault` is a subclass of `ToolError` with the code `LIBRARY_FAULT` and a list `anomalies`. It is not a gap in the reports: U3 ends the question with an error instead of an answer that says nothing was found.

### 3.2 `EvidenceRecord` (`agent/context.py`)

Everything the tools returned in the current conversation (FR-8.5). Items are kept in three dictionaries keyed by ID, in the order they were added. Adding an item that is already there keeps the first copy. It also holds the counter for calculation IDs (`next_calculation_id()` returns `CALC-001`, `CALC-002`, ...). U3 keeps one record per conversation and replaces it when the selection changes.

*Changed by UC-3 (peer review, 2026-12-15):* adding a passage or a figure that is already there keeps the latest copy, at its first place in the order; a changed text or value is recorded as an anomaly (BR-U2-56). The record also holds what the tools learned about the library: the anomalies and faults of `search_report` (BR-U2-55), the display labels of the line items, and for each figure the different values that other selected reports filed (BR-U2-58).

Methods: `add_passages`, `add_figures`, `add_calculation`, `passage(id)`, `figure(id)`, `calculation(id)`, `passages()`, `figures()`, `calculations()`, `next_calculation_id()`, `contains(id)`, and `fiscal_year_of(id)` (the year of a passage or figure, or of a calculation when it has one).

*Added by UC-3:* `add_anomaly`, `anomalies()`, `add_fault`, `faults()`, `set_line_item_labels`, `line_item_label(key)`, `line_item_labels()`, `set_differences`, `differences(figure_id)`, `source_figures(id)` (the filed figures behind an item; the inputs of a calculation are followed down to their figures), and `fiscal_years_of(id)` (every fiscal year of those figures).

### 3.3 `AgentContext` (`agent/context.py`)

A dataclass with `selection: Selection`, `index: PassageIndex`, `passages: PassageStore`, `figures: FigureStore`, `evidence: EvidenceRecord`. Passed to the agent on every call as runtime context; the model never sees it.

### 3.4 `AgentAnswer` and its parts (`agent/answer_schema.py`, Pydantic)

| Model | Fields | Notes |
| --- | --- | --- |
| `AgentSentence` | `text: str` (1 to 600 characters), `citations: list[str]` (1 to 6 IDs), `topic: str` (1 to 120 characters) | Question 9 |
| `AgentFigure` | `label: str`, `source_id: str`, `quoted_text: str or None` | Question 8: `source_id` is a figure ID or calculation ID; for a quoted figure it is an evidence ID and `quoted_text` holds the exact words of the figure |
| `AgentQuote` | `text: str`, `evidence_id: str`, `topic: str` | |
| `AgentComparisonCell` | `fiscal_year: int`, `sentences: list[AgentSentence]` | |
| `AgentComparisonRow` | `aspect: str`, `status: Literal["changed", "same", "only_some_years"]`, `cells: list[AgentComparisonCell]` | Empty unless two or three years are selected |
| `AgentGap` | `topic: str` | A part of the question the model could not answer |
| `AgentAnswer` | `scope: Literal["answered", "outside_reports", "other_company"]`, `answer: list[AgentSentence]` (0 to 5), `figures: list[AgentFigure]`, `quotes: list[AgentQuote]`, `comparison: list[AgentComparisonRow]`, `not_found: list[AgentGap]`, `suggestions: list[str]` (0 to 3) | The model's output schema (`response_format`) |

Every field has a description; LangChain passes these to the model as part of the schema.

*Changed by UC-3 (peer review, 2026-12-15), BR-U2-65:* every model extends `AnswerPart` (`extra="forbid"`). Every field is required and has no default; `quoted_text` is required and is `None` unless the row is a quoted figure. The length and count limits of the approved schema are no longer keywords of the JSON schema. They stay in force: the answer check enforces them, and the field descriptions name the ones that the model has to keep (1 to 600 characters for a sentence and a quote, 1 to 6 citations, at most 5 answer sentences, at most 3 suggestions, at most 200 characters for `quoted_text`, at most 120 characters for a topic, an aspect, and a label). The schema equals its strict form (`openai.lib._pydantic.to_strict_json_schema`), so U3 can pass `ProviderStrategy(AgentAnswer, strict=True)`.

### 3.5 `ShownNumber` (`agent/checking.py`, internal)

One number found in a text: `raw: str`, `value: Decimal` (after the scale word), `decimals: int` (digits after the point as written), `scale: Decimal`, `is_percent: bool`, `is_currency: bool`. Used only inside the check.

*Changed by UC-3:* `ShownNumber` is now in `tools/numbers.py` and is used by `calculate` as well. Fields: `raw`, `digits` (without sign and scale), `decimals`, `scale`, `is_percent`, `is_currency`, `negative`, `signed`, `start`, `end`, `text`, `known_scale`; `value` (digits times scale) and `signed_value` are properties (BR-U2-49).

### 3.6 Types Added by UC-3 (internal)

| Type | Where | Contents |
| --- | --- | --- |
| `YearMention`, `Direction` | `tools/numbers.py` | A fiscal year named in a text with its place; what the words around a number say (`up`, `down`, below zero) |
| `SearchResult` | `tools/search_report.py` | `passages` as stored in SQLite and `anomalies` (what was dropped or corrected) |
| `FigureLookup` | `tools/find_financial_data.py` | `figures` (0 or 1) and `differences` (for a figure ID, the different values of other selected reports) |
| `Operand`, `CheckedOperands` | `tools/calculate.py` | One operand after it was matched with its source: value, source, label, unit, fiscal year, line item, quoted or not, scale |
| `Support` | `agent/checking.py` | One cited value that a number of a sentence states, with the fiscal years and line items it is about |

## 4. Relationships

- A tool reads `AgentContext.selection` and a store, and adds what it returns to `AgentContext.evidence`.
- A `Calculation` refers to its inputs by `operand_sources`, which are IDs in the same `EvidenceRecord`.
- The check reads an `AgentAnswer` and an `EvidenceRecord` and returns a `CheckResult`; `build_checked_answer` turns the answer and the result into a `CheckedAnswer` and a list of `RemovedItem`.
