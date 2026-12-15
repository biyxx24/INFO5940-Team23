# U2 Evidence - Code Summary

Unit owner: Chengcheng Chen (cc3273). Generated from `aidlc-docs/construction/plans/u2-evidence-code-generation-plan.md` (9 steps) and the approved functional design in `../functional-design/`. Coding agent: Perplexity Computer (see audit.md).

## Files

| File | What it does |
|---|---|
| `src/reporttrace/domain.py` (changed) | Adds `CALCULATION_ID_PATTERN` (`CALC-001`) and two fields with defaults on `Calculation`: `based_on_quoted`, `fiscal_year`. U0 and U1 code is unchanged in behaviour |
| `src/reporttrace/agent/context.py` | `id_kind`, `EvidenceRecord` (what the agent has seen in one conversation, numbers calculations), `AgentContext` (selection, stores, evidence) |
| `src/reporttrace/agent/answer_schema.py` | Pydantic `AgentAnswer` the model must return: sentences with citations and topic, figures, quotes, comparison rows, gaps, suggestions, scope |
| `src/reporttrace/agent/checking.py` | `AnswerChecker`: plain-code check of every item (citations, year of comparison cells, numbers, quotes, figure rows) and `build_checked_answer`, which drops failed items, adds neutral gap lines and notes, and builds figure rows from the evidence |
| `src/reporttrace/tools/__init__.py` | `ALL_TOOLS = [search_report, read_section, find_financial_data, calculate]` |
| `src/reporttrace/tools/errors.py`, `_common.py` | `ToolError(code, message)`; selected-year check |
| `src/reporttrace/tools/formatting.py` | `round_half_up`, `display_value`, text blocks for passages, figures, calculations |
| `src/reporttrace/tools/search_report.py` | Top 5 passages of one selected year |
| `src/reporttrace/tools/read_section.py` | A whole section of one year, at most 20 passages |
| `src/reporttrace/tools/find_financial_data.py` | One filed SEC value for a line item and year |
| `src/reporttrace/tools/calculate.py` | difference, percent_change, ratio, percent_of, sum on numbers that must match the evidence; exact `Decimal` result and a formula in words |
| `tests/fakes/runtime.py` | `make_context`, `make_runtime` for calling the `@tool` wrappers in tests |
| `tests/unit/tools/*` | One test file per tool, formatting, calculate property tests |
| `tests/unit/agent/test_context.py`, `test_answer_schema.py`, `test_checking.py`, `test_checking_properties.py` | Context, schema, every check reason and every build rule; property tests for number matching and quotes |
| `tests/integration/test_evidence.py` | The four tools on the U1 sample library, then an answer built from their IDs passes; a changed number (6.5%) and a changed quote are removed and replaced by gap lines |

## How U3 uses U2

1. Build `AgentContext(selection, index, passages, figures, evidence=EvidenceRecord())` for each conversation.
2. `create_agent(model, tools=ALL_TOOLS, context_schema=AgentContext, response_format=AgentAnswer)`; pass the context at each call.
3. `checker = AnswerChecker(selection)`; `result = checker.check(answer, context.evidence)`. If `result.failures` is not empty, U3 may retry once with the failures.
4. `shown, removed = checker.build_checked_answer(answer, result, context.evidence, limit_reached, attempt)`. Show `shown`; write `removed` to the run log only.
5. Tools raise `ToolError`; U3 returns its message to the model as the tool result.

## Test results (2026-12-15)

- `uv run ruff check .` and `ruff format --check .`: clean
- `uv run mypy src`: no issues in 32 source files
- `uv run pytest`: 252 passed; total coverage 98%; `tools` 99-100%, `agent/checking.py` 99%, `context.py` and `answer_schema.py` 100%
- No `eval`, `exec`, or `compile` in `src/` (only `re.compile`)

## Refinements made during Code Generation

These were found while writing the code and tests. The affected rules in `business-rules.md` carry a "Refined during Code Generation" note.

- `build_checked_answer` takes `evidence` and `attempt`; `AnswerChecker` takes `selection` in its constructor (needed for comparison cells and the `other_company` note). (BR-U2-39)
- `read_section_passages` returns a `SectionResult`; `lookup_figures` returns a list of 0 or 1 figures. (BR-U2-11, BR-U2-14)
- Quotes inside a sentence have no 3-word minimum; the `quotes` part keeps it. (BR-U2-29)
- Numbers are compared by absolute value; `10-K` and `10-Q` are not read as numbers. (BR-U2-34, BR-U2-35)
- `check()` returns no failures when scope is not `answered`, so there is no pointless retry; `not_found` topics still become gap lines. (BR-U2-43)
- Suggestions dropped for a digit or a quotation mark are logged as `RemovedItem` "suggestion_with_claim", not as a failure. (BR-U2-46)
- For `difference` and `sum` the unit comes from the first source figure; a multi-year calculation shows the latest source year in its figure row. (BR-U2-38)
- `YEAR_NOT_AVAILABLE` is raised only when no line item has a value for that year. (BR-U2-13)

## Change Request UC-3: Peer Review by Xihe Xu (2026-12-15)

The sections above describe the code as it was generated in Chengcheng Chen's session; they are kept as written. The peer review (`audit.md`, "Peer Review of U2 Evidence") checked eleven points against that code, and plan steps 10 to 20 fixed what was confirmed. The changed rules are in Section 12 of `business-rules.md` and wait for the owner's re-approval. Coding agent for UC-3: Claude Code, in Xihe Xu's session.

### What was confirmed and fixed

| Review item | Fault in the generated code | Fix |
| --- | --- | --- |
| 1 Sign | `number_matches` compared absolute values: "grew 2.5%" passed for a result of -2.46 | The sign and the direction words are part of the match (BR-U2-51) |
| 2 Numbers and units | Numbers were found as text: `14` in `414.5`, `$414.5 million` for 414.5 billion, `2025` out of `FY2025`; `$999B` was not read | Whole numbers with sign, `$`, `%`, separators, and scale (BR-U2-49 to BR-U2-53); rounding kept |
| 3 `calculate` operands | Any units could be combined; a quoted operand passed when its digits stood anywhere in the passage; a result had no unit | Units, comparable inputs, unit of the result, whole quoted numbers with their scale (BR-U2-57, BR-U2-59, BR-U2-60) |
| 4 Labels | A figure row showed the label that the model wrote | Label, unit, year, and source report from the filed data; a calculation label must fit its operation and inputs (BR-U2-63) |
| 5 Comparability | A value from before a stock split or a restatement could be compared with a value from after it, with no notice | Different values are returned, stored, and shown; mixed bases are refused (BR-U2-58, BR-U2-59). FR-6.3 and D1 are unchanged; RC-1 is a proposal |
| 6 SQLite and Chroma | The text of the index was shown and kept for the conversation (`setdefault`); an empty index over a library with text looked like "nothing found" | Text from SQLite, hits checked, latest copy kept, `LIBRARY_FAULT` (BR-U2-54 to BR-U2-56) |
| 7 Years and status | A figure could be stated under another fiscal year or line item; a comparison row kept `changed` after it lost a year | Year and line-item checks in sentences, FR-6.2 kept (BR-U2-61, BR-U2-62); status set by code (BR-U2-64) |
| 8 Schema | Eight fields had defaults and were not required, extra fields were allowed, and the schema used length keywords: not a strict schema. The Cornell API accepted it in a trial call, but nothing forced a complete answer | Every field required, no defaults, extra fields refused; the limits moved to the check (BR-U2-65) |
| 9 mypy | 2 errors in `find_financial_data.py` (the tuple `Selection.fiscal_years` passed for `list[int]`) | `list(selection.fiscal_years)`; `Selection` stays immutable; no `type: ignore` |

### Files

| File | Change |
| --- | --- |
| `src/reporttrace/domain.py` | `Calculation.unit`, `FigureRow.source_report` (both with defaults) |
| `src/reporttrace/tools/numbers.py` (new) | The number rules shared by `calculate` and the check |
| `src/reporttrace/tools/errors.py` | `LibraryFault` |
| `src/reporttrace/tools/search_report.py` | `find_passages` reads the text from SQLite and checks every hit; `SearchResult` |
| `src/reporttrace/tools/find_financial_data.py` | `lookup`, `FigureLookup`, `other_values`; the RC-1 option, switched off; the mypy fix |
| `src/reporttrace/tools/formatting.py` | Unit-aware `display_value`; concept, different values, and unit in the tool text |
| `src/reporttrace/tools/calculate.py` | `read_operand`, `check_operands`, `result_unit`; codes `INCOMPATIBLE_UNITS`, `NOT_COMPARABLE` |
| `src/reporttrace/agent/context.py` | Latest copy; anomalies, faults, line item labels, different values; `source_figures`, `fiscal_years_of` |
| `src/reporttrace/agent/answer_schema.py` | Strict schema |
| `src/reporttrace/agent/checking.py` | Number, year, and line-item checks; labels; comparison status; limits; notes on different values |
| `tests/fakes/answers.py`, `tests/fakes/custom_library.py` (new) | `make_answer`, `make_figure`; a small library with chosen figures and passages |
| `tests/unit/tools/test_numbers.py` (new, 77 cases), `tests/unit/agent/test_checking_review.py` (new, 131), `tests/integration/test_figure_comparability.py` (new, 11) | Regression tests of the review |
| Existing test files | More cases in `test_calculate.py`, `test_answer_schema.py`, `test_checking.py`, `test_search_report.py`, `test_formatting.py`, `test_find_financial_data.py`, `test_context.py`; the two property test files keep their 8 properties and get 8 reverse properties |

### Existing tests whose expectation changed

No test was deleted or skipped. These tests asserted behaviour that the review found faulty; each change follows one review item.

- `test_checking.py`, `number_matches`: `("2.5%", "-2.46")` was expected to match and is now expected not to; `("-2.5%", "-2.46")` was added (item 1).
- `test_checking.py`, figure row of a filed figure: the label expected is `Revenue (filed as "Net sales")`, not the label of the model (item 4).
- `test_answer_schema.py`: `test_a_sentence_needs_at_least_one_citation` and `test_the_answer_part_holds_at_most_five_sentences` expected a Pydantic error. The limits are now tested on the check: `test_a_sentence_needs_a_text_a_citation_and_a_reasonable_length` and `test_the_answer_part_shows_at_most_five_supported_sentences` in `test_checking_review.py` (item 8).
- `test_context.py`: `test_adding_an_item_twice_keeps_the_first_copy_and_the_order` is now `..._keeps_the_latest_copy_and_the_order` and also expects the anomaly (item 6).
- `test_calculate.py`: two tests gave a number quoted from "$104.2 billion" as `104.2` and `96.2`; they now give `104.2 billion` and `96.2 billion` (item 3).
- `test_search_report.py`: the tests pass the `PassageStore` to `find_passages`. `test_wrapper_returns_a_plain_text_when_nothing_is_found` used an empty index over a library that has text; that case now expects `LIBRARY_FAULT` (`test_wrapper_reports_a_library_fault_instead_of_nothing_found`), and the plain text is tested with a year that has no text (item 6).
- Tests that build an `AgentAnswer` give every field, through `make_answer` and `make_figure` (item 8).

### Test results (2026-12-15T11:03Z, final code)

- Before the changes, on the merged code: `ruff check` and `ruff format --check` clean; `mypy src` 2 errors; `pytest` 256 passed, coverage 98%.
- The unchanged tests against the new code: 224 passed, 32 failed; every failure is one of the changed expectations above or the new required fields.
- After the changes: `uv run ruff check .` all checks passed; `uv run ruff format --check .` 79 files already formatted; `uv run mypy src` no issues in 33 source files; `uv run pytest` 564 passed, total coverage 99% (`checking.py` 99%, `calculate.py` 99%, the other U2 modules 100%).
- Schema: the JSON schema of `AgentAnswer` equals its strict form; with the fake model, a complete answer is parsed and an answer with a missing or an extra field is refused. Live calls through the Cornell API with `ProviderStrategy(AgentAnswer)` on a small evidence prompt returned a complete `AgentAnswer` each time (three calls before the last wording change of the field descriptions, one strict call with the final schema).

### Notes for U3 and U4

- U3: pass `ProviderStrategy(AgentAnswer, strict=True)`; treat `LibraryFault` and `evidence.faults()` as an error of the library, not as "not found"; write `evidence.anomalies()` and the `RemovedItem` list to the run log; expect the reasons of Section 12.6 of `business-rules.md` in the second attempt; expect the codes `INCOMPATIBLE_UNITS`, `NOT_COMPARABLE`, `LIBRARY_FAULT`.
- U4: a comparison row may have the status `incomplete`; a figure row has `source_report`; `CheckedAnswer.notes` may hold the note on different values.
- `component-methods.md` (Application Design) still shows `find_passages(query, fiscal_year, selection, index)` and `compute(operation, operands, operand_sources)`. The code adds the `store` argument and keyword arguments with defaults. The Application Design document was not edited.

### Open points (not decided by this change)

- RC-1 (requirements, team): use the value of the most recent selected report instead of FR-6.3 and D1. Proposed in `audit.md`; not approved; the option in the code is off.
- UC-2 (U1, Zheng Kang): store the us-gaap concept of each figure. Until then `Figure.concept` is empty and the check reads the filed label (Section 12.7 of `business-rules.md`).
- RC-2 (requirements, team): NFR-2.2 and the limit of 20 passages of `read_section`.
- The limits of the check are listed in Section 12.7 of `business-rules.md`.
- Section 5 of `u2-evidence-functional-design-plan.md` lists the design points that the records cannot confirm; they wait for the team.
