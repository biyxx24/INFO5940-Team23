# Domain Entities: U0 Project foundation

All domain types live in one module, `reporttrace.domain` (C1). Following the answer to Question 3 (A), U0 defines all the types listed in `component-methods.md` C1 now, with the minimum fields given there. Later units may add fields through their own Functional Design, but they do not rename or remove fields.

## 1. General Rules

| Rule | Detail |
| --- | --- |
| Kind of type | Frozen dataclasses (`@dataclass(frozen=True)`), as decided in Application Design Q2. Exceptions: `StepKind` is an `Enum`, and `QuestionEvent` is a type alias |
| Money and other values | `decimal.Decimal`, never `float` |
| Dates | `datetime.date`; times in `RunRecord` are ISO 8601 strings in UTC |
| Lists | Fields typed `list[...]` as in `component-methods.md`. Code treats them as read-only. Exception: `Selection.fiscal_years` is a tuple (Section 5, change UC-1) |
| Validation | Only `Selection` validates itself (Question 4, A). The other types are plain records; their producers (the ingestion script, the tools, the check) make them valid |
| Shared patterns | `domain.py` holds the shared patterns as constants, so that every unit uses the same text: `TICKER_PATTERN = r"^[A-Z]{1,5}$"` and `EVIDENCE_ID_PATTERN = r"^[A-Z]{1,5}-FY\d{4}-[A-Z0-9]{4,8}-\d{4}$"` (FR-1.5). U1 adds `FIGURE_ID_PATTERN` in its own Functional Design |

## 2. Library Entities (used from U1 on)

```text
Company 1 ---- * FiscalYear
Company 1 ---- * Filing        (one 10-K per fiscal year)
Filing  1 ---- * Passage       (ordered by section, then position)
Filing  1 ---- * Figure        (the filing that reported the value)
```

| Type | Fields | Invariants |
| --- | --- | --- |
| `Company` | `ticker: str`, `name: str`, `cik: str` | `ticker` matches `TICKER_PATTERN`; `cik` is 10 digits with leading zeros |
| `FiscalYear` | `ticker: str`, `fiscal_year: int`, `label: str`, `period_end: date` | `label` is the display text, for example "FY2025 (ended Jan 31, 2025)" (FR-1.7, FR-2.2) |
| `Filing` | `accession_number: str`, `ticker: str`, `fiscal_year: int`, `period_end: date`, `filed_on: date`, `filing_url: str` | `filing_url` is an `https://www.sec.gov/` address |
| `Passage` | `evidence_id: str`, `ticker: str`, `fiscal_year: int`, `section: str`, `position: int`, `text: str`, `filing_url: str` | `evidence_id` matches `EVIDENCE_ID_PATTERN`; `position` starts at 0 within a section |
| `Figure` | `figure_id: str`, `ticker: str`, `line_item: str`, `filed_label: str`, `fiscal_year: int`, `period_start: date \| None`, `period_end: date`, `value: Decimal`, `unit: str`, `source_fiscal_year: int`, `filing_url: str`, `concept: str \| None = None` | `source_fiscal_year` names the report that filed the value (FR-6.2); `period_start` is `None` for balance-sheet values; `concept` is the us-gaap concept the value was filed under (for example `Revenues` or `RevenueFromContractWithCustomerExcludingAssessedTax`), `None` when the library did not record it |

## 3. Question Entities (used from U2 on)

| Type | Fields | Invariants |
| --- | --- | --- |
| `Selection` | `ticker: str`, `fiscal_years: tuple[int, ...]`; property `is_comparison: bool` | Validated on creation (Section 5) |
| `QuestionRequest` | `question: str`, `selection: Selection`, `conversation_id: str \| None` | The length of the question is checked by the API (NFR-3.3) |
| `Calculation` | `calculation_id: str`, `operation: str`, `operands: list[Decimal]`, `operand_sources: list[str]`, `result: Decimal`, `formula: str` | `operands` and `operand_sources` have the same length |
| `StepKind` | Enum: `SEARCH`, `READ_SECTION`, `FIGURE_LOOKUP`, `CALCULATION`, `TOOL_ERROR`, `LIMIT_REACHED`, `SECOND_ATTEMPT` | |
| `Step` | `index: int`, `kind: StepKind`, `description: str`, `fiscal_year: int \| None`, `elapsed_ms: int` | `index` starts at 1 for each question |

## 4. Answer, Check, Event, and Log Entities (used from U2 on)

| Type | Fields |
| --- | --- |
| `AnswerSentence` | `text: str`, `citations: list[str]`, `topic: str` |
| `FigureRow` | `label: str`, `fiscal_year: int`, `display_value: str`, `unit: str`, `source_id: str`, `formula: str \| None`, `quoted: bool`, `based_on_quoted: bool` |
| `QuoteItem` | `text: str`, `evidence_id: str`, `fiscal_year: int`, `topic: str` |
| `ComparisonRow` | `aspect: str`, `status: str`, `cells: dict[int, list[AnswerSentence]]` |
| `GapItem` | `text: str` |
| `CheckedAnswer` | `sentences: list[AnswerSentence]`, `figures: list[FigureRow]`, `quotes: list[QuoteItem]`, `comparison: list[ComparisonRow]`, `gaps: list[GapItem]`, `notes: list[str]`, `scope: str`, `suggestions: list[str]` |
| `CheckFailure` | `part: str`, `item_index: int`, `reason: str`, `text: str`, `topic: str` |
| `CheckResult` | `failures: list[CheckFailure]`; property `passed: bool` (true when `failures` is empty) |
| `RemovedItem` | `part: str`, `text: str`, `reason: str`, `attempt: int` |
| `StepEvent` | `conversation_id: str`, `step: Step` |
| `AnswerEvent` | `conversation_id: str`, `selection: Selection`, `answer: CheckedAnswer`, `steps: list[Step]`, `limit_reached: bool` |
| `ErrorEvent` | `conversation_id: str \| None`, `code: str`, `message: str`, `steps: list[Step]` |
| `QuestionEvent` | Type alias: `StepEvent \| AnswerEvent \| ErrorEvent` |
| `TokenUsage` (added) | `input_tokens: int`, `output_tokens: int`, `total_tokens: int`; method `plus(other) -> TokenUsage`. Needed by `steps.token_usage()` in U3 and by `RunRecord` |
| `ToolCallRecord` (added) | `name: str`, `arguments: dict[str, object]`, `returned_ids: list[str]`, `error: str \| None`. One tool call in the run log (FR-10.1) |
| `RunRecord` | The fields of FR-10.1: `started_at: str`, `question: str`, `selection: Selection`, `conversation_id: str`, `steps: list[Step]`, `tool_calls: list[ToolCallRecord]`, `drafts: list[str]`, `check_results: list[CheckResult]`, `removed: list[RemovedItem]`, `final_answer: CheckedAnswer \| None`, `step_ms: list[int]`, `total_ms: int`, `token_usage_per_call: list[TokenUsage]`, `token_usage_total: TokenUsage`, `limit_reached: bool`, `second_attempt_used: bool`, `error: str \| None` |

`TokenUsage` and `ToolCallRecord` are not in `component-methods.md`. They are added here because `RunRecord` needs a typed form for "the token usage of each model call" and "every tool call with its arguments and the evidence IDs it returned" (FR-10.1). U3 may add fields to `RunRecord` in its Functional Design.

## 5. Selection

`Selection` is the only domain type that validates itself (Question 4, A):

| Rule | On failure |
| --- | --- |
| `ticker` matches `TICKER_PATTERN` | `ValueError` |
| `fiscal_years` has 1 to 3 values | `ValueError` |
| No fiscal year appears twice | `ValueError` |
| Each fiscal year is between 1990 and 2100 | `ValueError` |
| The years are stored in ascending order as a tuple, so `Selection("AAPL", (2025, 2023))` equals `Selection("AAPL", (2023, 2025))`. Typed code passes a tuple (for example `tuple(request.fiscal_years)` in the API); a list that reaches the constructor at run time is converted, not refused | (normalised, not an error) |

`is_comparison` is true when there are two or three years (FR-2.3). Whether the years exist for the company is not checked here: the API checks it against the library (NFR-3.3).

## 6. Settings (C2)

`Settings` is a Pydantic `BaseSettings` model, not a domain dataclass. Its fields are those of `component-methods.md` C2, with the defaults chosen in Question 1 (A):

| Field | Environment variable | Default | Required |
| --- | --- | --- | --- |
| `openai_api_key: SecretStr` | `OPENAI_API_KEY` | none | Yes |
| `openai_base_url: str` | `OPENAI_BASE_URL` | none | Yes |
| `llm_model: str` | `LLM_MODEL` | `openai.gpt-4o` | No |
| `embedding_model: str` | `EMBEDDING_MODEL` | `openai.text-embedding-3-large` | No |
| `embedding_backend: Literal["api", "local"]` | `EMBEDDING_BACKEND` | `api` | No |
| `embedding_check_ctx_length: bool` | `EMBEDDING_CHECK_CTX_LENGTH` | `true` | No |
| `sec_user_agent: str` | `SEC_USER_AGENT` | none | Yes |
| `data_dir: Path` | `DATA_DIR` | `data` | No |
| `backend_host: str` | `BACKEND_HOST` | `127.0.0.1` | No |
| `backend_port: int` | `BACKEND_PORT` | `8000` | No |
| `page_port: int` | `PAGE_PORT` | `8501` | No |

## 7. Change UC-1 (2026-12-15)

Requested by Xihe Xu during the members' review of U0 (cross-unit review, `audit.md`). It differs from `component-methods.md` C1 in two places:

| Change | Reason |
| --- | --- |
| `Selection.fiscal_years` is `tuple[int, ...]`, not `list[int]` | A list could be changed after the checks of Section 5 (for example by appending a fifth year), which also changed the hash of a selection used as a key. A tuple keeps a checked selection valid |
| `Figure` gains `concept: str \| None = None`, the last field | `line_item` and `filed_label` do not show which concept a value comes from, so Walmart's net sales and total revenues, or a company that changed concept between reports, look the same. The default `None` keeps U1 unchanged; U1 fills the field only after its own change |

## 8. Change UC-4 (2026-12-15)

Requested by the U3 Functional Design (plan Questions 18 and 22, review R1, and the approval of 2026-12-15) and applied in U3 Code Generation, Step 9.

**State of the approval.** UC-4 changes shared types, so it needs the approval of the four owners of U0. It was applied at the instruction of Xihe Xu of 2026-12-15T22:09:40Z. The approval of the other three owners (Zheng Kang, Chengcheng Chen, Jiayi Luo) is pending and is not recorded here. If an owner asks for a change, this section and `domain.py` are revised through the workflow.

Every new field has a default and stands after the earlier fields, so every call that built these types before keeps working. The types stay frozen. The meaning of each field is in `aidlc-docs/construction/u3-agent-and-question-service/functional-design/domain-entities.md`, Section 2.

| Type | Change | Reason |
| --- | --- | --- |
| `StepKind` | New value `ANSWER_CHECK = "answer_check"`; the seven earlier values are unchanged | One step for each answer check (U3 plan Question 18). U4 shows it like the other kinds |
| `ToolCallRecord` | New fields `call_id: str = ""`, `attempt: int = 1`, `status: str = "ok"`, `error_code: str \| None = None`, `started_ms: int = 0`, `duration_ms: int = 0` | The run log tells a call that ran from one that was refused, blocked, or failed, with its attempt and its time (FR-10.1, BR-U3-61, BR-U3-88) |
| `RunRecord` | New fields `log_version: int = 1`, `run_id: str = ""`, `finished_at: str = ""`, `model: str = ""`, `status: str = ""`, `error_code: str \| None = None`, `executed_tool_calls: int = 0`, `repeated_tool_calls: int = 0`, `blocked_tool_calls: int = 0`, `budget_used: int = 0`, `model_calls: int = 0`, `second_attempt_reason: str \| None = None`, `output_errors: list[str] = []`, `failures_per_attempt: list[int] = []`, `removed_statement_count: int = 0`, `anomalies: list[str] = []`, `faults: list[str] = []`, `question_length: int = 0`, `conversation_reset: bool = False` | One line for every request, with its outcome, its four counts of tool calls, and what the check removed (FR-10.1, FR-8.8, BR-U3-59 to BR-U3-62, BR-U3-85, BR-U3-88) |

Values. `ToolCallRecord.status` is `ok`, `error`, `repeated`, `blocked`, or `failed`. `RunRecord.status` is `answered`, `error`, or `cancelled`. The types do not check these values; the question service of U3 is their only producer.

Test: `test_uc4_adds_fields_with_defaults_and_one_step_kind` in `tests/unit/test_domain.py` (UT-D1). No existing test was changed.
