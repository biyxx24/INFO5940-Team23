# Business Logic Model: U2 Evidence

## 1. Where U2 Sits

```
U3 agent  --calls-->  @tool wrappers (U2)  --plain functions-->  U1 stores (read only)
    |                        |
    |                        +--adds results--> EvidenceRecord (U2, one per conversation)
    v
AgentAnswer (U2 schema) --> AnswerChecker.check (U2) --> CheckResult
                                  |
                                  +--> build_checked_answer --> CheckedAnswer + RemovedItem list
```

U3 creates the `AgentContext`, runs the agent, calls the check, gives one second attempt if anything failed, and calls `build_checked_answer` with the final result. U2 has no state of its own besides the `EvidenceRecord` that U3 keeps.

## 2. Modules

| Module | Contents |
| --- | --- |
| `tools/errors.py` | `ToolError` |
| `tools/search_report.py` | `find_passages`, `search_report` |
| `tools/read_section.py` | `read_section_passages`, `read_section` |
| `tools/find_financial_data.py` | `lookup_figures`, `find_financial_data` |
| `tools/calculate.py` | `compute`, `calculate` |
| `tools/formatting.py` | `format_passages`, `format_figures`, `format_calculation`, `display_value` |
| `tools/__init__.py` | `ALL_TOOLS` |
| `agent/context.py` | `EvidenceRecord`, `AgentContext` |
| `agent/answer_schema.py` | `AgentAnswer` and its parts |
| `agent/checking.py` | `AnswerChecker`, `normalise_quote`, `number_matches`, `find_numbers`, `gap_line` |

`tools` imports `agent.context` only (a leaf module), so the layer rule `agent -> tools -> storage` of NFR-6.2 holds.

## 3. Tool Flows

### 3.1 `search_report(query, fiscal_year)`
1. Read `selection` from the context; check the year (BR-U2-6) and the query (BR-U2-7).
2. `find_passages` calls `PassageIndex.search(query, ticker, fiscal_year, 5)` and drops any passage of another company or year (BR-U2-8).
3. The wrapper adds the passages to the evidence and returns `format_passages` (BR-U2-20), or the "No passages found" text.

### 3.2 `read_section(section, fiscal_year)`
1. Check the year; match the label (BR-U2-10) against `PassageStore.list_section_titles`.
2. `PassageStore.list_section` gives the passages; keep the first 20 (BR-U2-11).
3. Add them to the evidence; return the text with the cut note if needed.

### 3.3 `find_financial_data(line_item, fiscal_year)`
1. Normalise and check the key (BR-U2-12).
2. `FigureStore.find(ticker, key, selected years)`; keep figures of the requested year (BR-U2-13).
3. Choose one by FR-6.3 and D1 (BR-U2-14); add it to the evidence; return `format_figures`.

### 3.4 `calculate(operation, operands, operand_sources)`
1. Check the operation and the operand count; parse each operand as `Decimal` (BR-U2-15, BR-U2-16).
2. Check each operand against its source in the evidence (BR-U2-17).
3. `compute` gives the exact result and the formula (BR-U2-18, BR-U2-19), with the next `CALC-nnn` ID.
4. Add the calculation to the evidence; return `format_calculation`.

## 4. Check Flow (`AnswerChecker.check`)

```
for each sentence in answer:                 citations -> numbers -> inline quotes
for each figure row:                         source -> (quoted text)
for each quote:                              citation is a passage -> normalised substring
for each comparison row, cell, sentence:     citations -> year of cell -> numbers -> quotes
for each suggestion:                         no digit, no quotation mark
-> CheckResult(failures)
```

A sentence stops at its first failure, so each item has at most one failure with one reason. The order of the checks for a sentence is: valid citation (BR-U2-26), year of cell (BR-U2-27), numbers (BR-U2-28), quotes (BR-U2-29).

*Changed by UC-3 (peer review, 2026-12-15): more checks and reasons, see Section 8.3.*

## 5. Building the Shown Answer (`build_checked_answer`)

1. If `scope` is not `answered`: keep only the gap lines of `not_found`, the suggestions that pass, and the scope note (BR-U2-43).
2. Otherwise drop every failed item and turn each into a gap line (BR-U2-39, BR-U2-40) and a `RemovedItem` (BR-U2-47).
3. Build `FigureRow` values from the evidence (BR-U2-38), `AnswerSentence`, `QuoteItem`, and `ComparisonRow` values (BR-U2-48), dropping empty comparison rows (BR-U2-42).
4. Add the `not_found` gap lines, remove duplicate gap lines (BR-U2-41), and add the notes (BR-U2-44, BR-U2-45).
5. Return the `CheckedAnswer` and the removed items. The attempt number of each removed item is given by U3.

## 6. Worked Example

Selection AAPL, FY2024 and FY2025 of the sample library (`tests/fakes/sample_report/`). Question: "How much did revenue grow?"

1. `find_financial_data("revenue", 2025)` returns `AAPL-FIG-REV-FY2025-R2025` (414530000000 USD).
2. `find_financial_data("revenue", 2024)`: both reports hold a FY2024 value; the FY2024 report is selected, so `AAPL-FIG-REV-FY2024-R2024` is chosen (BR-U2-14).
3. `calculate("percent_change", ["391035000000", "414530000000"], [FY2024 ID, FY2025 ID])` returns `CALC-001` = 6.0084...
4. The agent answers "Revenue grew 6.0% from FY2024 to FY2025." citing `CALC-001`. The check finds `6.0%`, matches it with the calculation result rounded to one decimal, and the sentence passes.
5. If the agent had written "Revenue grew 6.5%", the number would fail; the sentence would be removed and replaced by `No supported statement on revenue growth.`

## 7. Test Plan

- Unit tests for every plain function, each `ToolError` code, the output formats, `display_value`, `normalise_quote`, `number_matches`, `find_numbers`, `gap_line`, every check reason, and every rule of `build_checked_answer`.
- `hypothesis` property tests (NFR-6.8): `difference` and `sum` agree with exact arithmetic; `percent_change(a, a)` is 0; `number_matches(display(x), x)` holds for any value and precision; any quote cut from a passage, with random changes to spacing and quotation marks, passes; any quote with one changed word fails.
- An integration test on the small U1 sample library: run the four plain functions through their wrappers with a fake runtime, build an `AgentAnswer` from what they returned, and check that it passes; then change one number and one quote and check that both are removed with neutral gap lines.

## 8. Changes by Change Request UC-3 (Peer Review, 2026-12-15)

The peer review by Xihe Xu changed the flows of Sections 2 to 5 as follows. The rules are in Section 12 of `business-rules.md`; they wait for the re-approval of Chengcheng Chen.

### 8.1 Modules

| Module | Change |
| --- | --- |
| `tools/numbers.py` (new) | The number rules shared by `calculate` and the answer check: `find_numbers`, `find_years`, `read_sentence`, `direction_of`, `fits`, `number_matches`, `same_as_written`, `written_in`, `ShownNumber` (BR-U2-49 to BR-U2-53) |
| `tools/errors.py` | `LibraryFault` (`LIBRARY_FAULT`) |
| `tools/search_report.py` | `find_passages(query, fiscal_year, selection, index, store)` returns a `SearchResult` |
| `tools/find_financial_data.py` | `lookup` returns a `FigureLookup`; `choose_figure`, `other_values`; `lookup_figures` keeps its signature; `USE_MOST_RECENT_REPORT = False` |
| `tools/calculate.py` | `read_operand`, `check_operands`, `result_unit`; `compute` takes the `unit` |
| `tools/formatting.py` | `display_value` reads the unit; `format_figures` writes the concept and the different values; `format_calculation` writes the unit |
| `agent/context.py` | `EvidenceRecord` keeps the latest copy and holds anomalies, faults, line item labels, and different values |
| `agent/answer_schema.py` | Strict schema (BR-U2-65) |
| `agent/checking.py` | Uses the number rules of `tools/numbers.py`; `supports_of`, `named_line_items`, `figure_label`, `calculation_label`, `label_fits_calculation` |

The layer rule holds: `agent` imports `tools`; `tools` imports `agent.context` only, never `agent.checking`.

### 8.2 Tool Flows

- `search_report`, step 2: the index gives the IDs in order; each hit is read from SQLite and checked; what was dropped or corrected goes to the evidence and the log; `LIBRARY_FAULT` when nothing usable is left for a year that has text (BR-U2-54, BR-U2-55).
- `find_financial_data`, step 3 is unchanged (FR-6.3, D1). New step 4: the different values of other selected reports are stored in the evidence and written into the tool text (BR-U2-58).
- `calculate`, step 2: each operand is read as one whole number and matched with its source (BR-U2-17, BR-U2-60). New step 3: `result_unit` checks the basis, the units, and for a change the line item and the order of the years, and gives the unit of the result (BR-U2-57, BR-U2-59). Then `compute` as before.

### 8.3 Check Flow

```
for each sentence (answer and comparison cells):
    empty text -> length -> citations and their count -> year of the cell
    for each number: a support among the cited items (size, sign, direction, unit)
                     -> the fiscal year it is tied to -> the line item named
    for each fiscal year named: backed by a cited item
    inline quotes
answer sentences: at most five that pass
figure rows: source, quoted text as a whole number of the passage
quotes: citation is a passage -> length -> normalised substring
```

`build_checked_answer` also writes the label of a filed figure from the filed data, replaces a label that does not fit its calculation, sets the status of comparison rows, and adds the notes on different values (BR-U2-58, BR-U2-63, BR-U2-64). Section 12.6 of `business-rules.md` lists the reasons.

### 8.4 Worked Examples (`tests/integration/test_figure_comparability.py`)

1. NVIDIA, FY2024 and FY2025 selected. Diluted EPS for FY2024 is 11.93 in the FY2024 report and 1.19 in the FY2025 report (10-for-1 stock split); FY2025 is 2.94. BR-U2-14 returns 11.93 for FY2024, with the line `Different value: the FY2025 report files 1.19 USD/shares for FY2024.` `calculate("percent_change", ...)` on 11.93 and 2.94 raises `NOT_COMPARABLE`, so -75.36% never reaches an answer. The answer may state both values with their reports, and the note of BR-U2-58 is added. With only FY2025 selected, D1 takes FY2024 from the FY2025 report and the change is +147.06%. The rule proposed in RC-1 would give +147.06% for both years selected; it is not applied.
2. Pfizer, FY2023 and FY2024 selected. Revenue for FY2023 is 58,496 million in the FY2023 report and 59,553 million in the FY2024 report; FY2024 is 63,627 million. The change between the two reports (+8.77%) is refused with `NOT_COMPARABLE`; with only FY2024 selected the comparable change is +6.84%.
3. Walmart, FY2025. The revenue figure is filed as revenue from contracts with customers (net sales, 674,538 million). "Net sales were $674.5 billion" and "revenue was $674.5 billion" pass; "total revenues were $674.5 billion" fails with `wrong_metric`; the figure row is labelled `Revenue (filed as "Revenue from Contract with Customer, Excluding Assessed Tax")`.

### 8.5 Tests Added

- `tests/unit/tools/test_numbers.py`, `tests/unit/agent/test_checking_review.py`, `tests/integration/test_figure_comparability.py`, and more cases in the existing test files: one regression test for each case of the review.
- Reverse `hypothesis` properties: a number with the wrong sign, the wrong scale, or cut from a longer number is refused; operands of different units are refused.
