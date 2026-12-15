# Code Generation Plan: U2 Evidence

This plan is the single source of truth for the Code Generation of U2 (owner: Chengcheng Chen). It follows the approved design in `aidlc-docs/construction/u2-evidence/functional-design/` (BR-U2-1 to BR-U2-48).

- **Workspace root:** the repository root; application code under `src/reporttrace/tools/` and `src/reporttrace/agent/`, tests under `tests/` (never in `aidlc-docs/`)
- **Stories:** US-6.1 (AC1 to AC6), US-6.2 (AC1 to AC4), US-8.1 (AC1 to AC4); the U2 parts of US-3.x (AC6, AC7, tools for AC3 and AC5), US-5.x (AC1, AC4, AC5), US-8.2 (AC2, AC5, schema for AC1, removed items for AC3), US-9.1 (scope in the schema, AC5); D1, D2, D4; NFR-2.2, NFR-3.4, NFR-3.6, NFR-6.4, NFR-6.8
- **Dependencies:** U0 (`domain.py`, test fakes), U1 (`PassageIndex`, `PassageStore`, `FigureStore`, `FakePassageIndex`, `build_sample_library`)
- **Used by:** U3 (`ALL_TOOLS`, `AgentContext`, `EvidenceRecord`, `AgentAnswer`, `AnswerChecker`, `ToolError`), U4 (`CheckedAnswer` contents, `display_value`)
- **No new dependency:** `langchain`, `pydantic`, and `hypothesis` are already in `pyproject.toml`

## Steps

- [x] Step 1: Domain changes in `src/reporttrace/domain.py`: `CALCULATION_ID_PATTERN`; `Calculation.based_on_quoted` and `Calculation.fiscal_year` with defaults, so U0 code and tests keep working (domain-entities.md Section 2)
- [x] Step 2: Agent context and schema: `src/reporttrace/agent/context.py` (`EvidenceRecord`, `AgentContext`) and `src/reporttrace/agent/answer_schema.py` (`AgentAnswer` and its parts, with field descriptions)
- [x] Step 3: Tools: `src/reporttrace/tools/__init__.py` (`ALL_TOOLS`), `errors.py`, `formatting.py` (incl. `display_value`), `search_report.py`, `read_section.py`, `find_financial_data.py`, `calculate.py`; each a plain function plus a thin `@tool` wrapper with `ToolRuntime[AgentContext]` (BR-U2-1 to BR-U2-22)
- [x] Step 4: Answer check: `src/reporttrace/agent/checking.py` (`AnswerChecker.check`, `build_checked_answer`, `normalise_quote`, `number_matches`, `find_numbers`, `gap_line`) (BR-U2-23 to BR-U2-48)
- [x] Step 5: Unit tests: `tests/unit/tools/` (one file per tool plus formatting) and `tests/unit/agent/test_context.py`, `test_answer_schema.py`, `test_checking.py`; every `ToolError` code and every check reason has a test
- [x] Step 6: Property tests with `hypothesis` (NFR-6.8): `tests/unit/tools/test_calculate_properties.py` and `tests/unit/agent/test_checking_properties.py`
- [x] Step 7: Integration test `tests/integration/test_evidence.py`: the four tools on the U1 sample library through their wrappers, an answer built from what they returned passes the check; a changed number and a changed quote are removed and get neutral gap lines
- [x] Step 8: Run `uv run ruff check .`, `uv run mypy src`, `uv run pytest`; coverage of `tools` and `agent` at least 80% (NFR-6.7); no `eval`, `exec`, or `compile` in `src/` (NFR-3.6)
- [x] Step 9: Code summary in `aidlc-docs/construction/u2-evidence/code/code-summary.md` (files, how U3 uses U2, test results)
