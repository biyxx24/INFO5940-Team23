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
