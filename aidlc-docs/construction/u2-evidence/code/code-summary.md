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
