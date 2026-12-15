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

## Change Request UC-3: Peer Review by Xihe Xu (2026-12-15)

The peer review of the generated code (`audit.md`, "Peer Review of U2 Evidence") asked for the changes below. They change rules of the approved design; the changed rules are in Section 12 of `business-rules.md` and wait for the re-approval of Chengcheng Chen. The requirements change RC-1 (FR-6.3, D1) is a proposal only and is not applied by these steps.

- [x] Step 10: Domain additions in `src/reporttrace/domain.py`: `Calculation.unit` and `FigureRow.source_report`, both with defaults, so existing code keeps working
- [x] Step 11: `src/reporttrace/tools/numbers.py` (new): the number rules shared by `calculate` and the answer check. Whole numbers only, with sign, currency sign, percent, thousands separators, scale words and their short forms; years, dates, section numbers, and IDs are left out only when their context confirms them; a shown number matches with its sign (review items 1 and 2)
- [x] Step 12: Evidence consistency (review item 6): `search_report.py` takes the ranking from the index and the text from SQLite, checks company, year, and ID, records what it dropped or corrected, and raises `LIBRARY_FAULT` when SQLite has text for the year and the index gives nothing usable; `agent/context.py` keeps the latest copy of an item and records anomalies, faults, and differing figure values
- [x] Step 13: `find_financial_data.py` (review items 5 and 9): the selected years are passed as a list; the values that other selected reports filed for the same line item and year are found and reported; the rule proposed by RC-1 exists as an option that is switched off. `formatting.py` shows the concept, when stored, and the differing values
- [x] Step 14: `calculate.py` (review item 3): each operand is resolved to its value, unit, fiscal year, line item, and source report; a quoted figure must be a whole number of the passage with its scale; unit rules for each operation; inputs must be comparable; the result carries its unit
- [x] Step 15: `agent/answer_schema.py` (review item 8): every field required, no defaults, extra fields refused, no length keywords in the JSON schema *Done: the limits of the approved schema (600 characters, 1 to 6 citations, 5 sentences, 3 suggestions, 200 characters for a quoted figure, 120 characters for a topic, aspect, or label) are enforced by the check instead (BR-U2-65).*
- [x] Step 16: `agent/checking.py` (review items 1, 2, 4, 7): numbers matched with sign, direction words, unit, and scale; a filed figure's label, unit, year, and source report come from the evidence; the label of a calculated value must fit its operation and sources; a fiscal year named in a sentence must fit the figures it cites; the status of a comparison row follows the sentences that remain; notes on differing values
- [x] Step 17: Tests (review item 10): a regression test for every case of the list; reverse `hypothesis` properties (wrong sign, wrong scale, part of a number, units that do not fit); existing tests that asserted the faulty behaviour are changed and named in the code summary *Done: 256 tests before, 564 now; none removed or skipped. The changed expectations are named in the code summary.*
- [x] Step 18: Compatibility of the complete `AgentAnswer` schema: a strict JSON schema test, `ProviderStrategy(AgentAnswer)` in `create_agent` with the fake model, and one check through the Cornell API *Done: the schema equals its strict form; the fake-model agent parses a complete answer and refuses a missing or an extra field; live calls through the Cornell API returned a complete `AgentAnswer` (last call 2026-12-15T11:03:45Z, strict, final schema).*
- [x] Step 19: Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, and `uv run pytest`; no test removed or skipped *Done 2026-12-15T11:03:20Z: ruff check passed; 79 files formatted; mypy found no issues in 33 source files; 564 tests passed, coverage 99%.*
- [x] Step 20: Update `business-rules.md`, `domain-entities.md`, `business-logic-model.md`, the code summary, and `aidlc-state.md` *Done: Section 12 of `business-rules.md`, notes in `domain-entities.md`, Section 8 of `business-logic-model.md`, the UC-3 section of the code summary, `aidlc-state.md`.*

All UC-3 steps are done. The code and the changed rules wait for the approval of Chengcheng Chen (unit owner); nothing was committed, merged, or pushed.
