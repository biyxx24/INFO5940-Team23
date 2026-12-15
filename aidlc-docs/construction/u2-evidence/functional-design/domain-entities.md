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

### 3.2 `EvidenceRecord` (`agent/context.py`)

Everything the tools returned in the current conversation (FR-8.5). Items are kept in three dictionaries keyed by ID, in the order they were added. Adding an item that is already there keeps the first copy. It also holds the counter for calculation IDs (`next_calculation_id()` returns `CALC-001`, `CALC-002`, ...). U3 keeps one record per conversation and replaces it when the selection changes.

Methods: `add_passages`, `add_figures`, `add_calculation`, `passage(id)`, `figure(id)`, `calculation(id)`, `passages()`, `figures()`, `calculations()`, `next_calculation_id()`, `contains(id)`, and `fiscal_year_of(id)` (the year of a passage or figure, or of a calculation when it has one).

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

### 3.5 `ShownNumber` (`agent/checking.py`, internal)

One number found in a text: `raw: str`, `value: Decimal` (after the scale word), `decimals: int` (digits after the point as written), `scale: Decimal`, `is_percent: bool`, `is_currency: bool`. Used only inside the check.

## 4. Relationships

- A tool reads `AgentContext.selection` and a store, and adds what it returns to `AgentContext.evidence`.
- A `Calculation` refers to its inputs by `operand_sources`, which are IDs in the same `EvidenceRecord`.
- The check reads an `AgentAnswer` and an `EvidenceRecord` and returns a `CheckResult`; `build_checked_answer` turns the answer and the result into a `CheckedAnswer` and a list of `RemovedItem`.
