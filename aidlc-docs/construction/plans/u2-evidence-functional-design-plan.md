# Functional Design Plan: U2 Evidence

## Purpose

U2 (owner: Chengcheng Chen) holds the four read-only tools (`search_report`, `read_section`, `find_financial_data`, `calculate`), `AgentContext` and `EvidenceRecord`, the output schema `AgentAnswer`, and the answer check (C5, part of C6, C8).

**Inputs:** `unit-of-work.md` (U2 and its notes for Functional Design), `unit-of-work-story-map.md` (22 acceptance criteria of U2), `component-methods.md` (C5, C6, C8), `requirements.md` (FR-2.4, FR-5.1, FR-6.1 to FR-6.6, FR-8.1 to FR-8.4, FR-8.7, D1, D2, D4, NFR-2.2, NFR-3.4, NFR-3.6, NFR-6.4, NFR-6.8), `application-design.md` Section 8, `tech-env.md`, the approved U0 and U1 designs and code, and the cross-unit review of U0 and U1 recorded in `audit.md` (2026-12-15).

**Outputs** (in `aidlc-docs/construction/u2-evidence/functional-design/`): `business-logic-model.md`, `business-rules.md`, `domain-entities.md`. U2 has no user interface, so no `frontend-components.md`.

**How the answers are given.** U2 belongs to Chengcheng Chen. Each question marks one option "(recommended)", but no answer is filled in by the AI. The answers come from Chengcheng Chen, or from another member with Chengcheng Chen's agreement, which is then recorded in `audit.md`.

---

## 1. Plan Steps

- [x] Analyse the unit definition, the story map, the component methods, the requirements, and the review findings that concern U2
- [x] Write the questions (Section 3)
- [ ] Collect the answers
- [ ] Analyse the answers for ambiguities (follow-up questions if needed)
- [ ] Generate `domain-entities.md`
- [ ] Generate `business-rules.md`
- [ ] Generate `business-logic-model.md`
- [ ] Present the completion message and wait for approval

---

## 2. Context Found During Analysis

| Fact | Source | Effect on U2 |
| --- | --- | --- |
| `FigureStore.find(ticker, line_item, source_fiscal_years)` returns every stored value, once per report that filed it, ordered by fiscal year and then by report; an unknown line item returns an empty list | U1 code summary; review F1.2 | `lookup_figures` chooses among the values (Questions 7, 8) and must tell an unknown line item from a missing value (Question 2) |
| Walmart's `revenue` is net sales (FY2025: 674,538 M), not total revenues (680,985 M); Pfizer's `revenue` changes concept between reports | Review F2.1, F2.6 (confirmed on SEC data) | The fix is in U1 (proposal UC-2, not approved). U2 shows the filed label and, once U1 records it, the concept (`Figure.concept`, added by U0 change UC-1, `None` until then) |
| Under FR-6.3 and D1, NVIDIA's diluted EPS FY2024 to FY2025 is -75.36% (the FY2024 value is from before the 10-for-1 split); with "the most recent selected report" it is +147.06% | Review F2.7 | Question 8. A different rule needs the requirements change RC-1 (not approved yet) |
| FR-2.4 and NFR-3.4 say the model chooses a year only from the selection; FR-6.2 allows an earlier-year figure printed in a selected report | `requirements.md` | Question 7 |
| `PassageIndex.search` builds passages from the index alone; after a failed rebuild the index text can differ from SQLite, and a year can have passages in SQLite but none in the index | Review F3.1, F3.2, F3.3 | Questions 3, 4 |
| Sections that are only a heading (for example "Item 6. [Reserved]") are listed with no passages | Review F1.3 | Question 6 |
| A long section (Item 1A, Item 7) can hold dozens of passages of up to 1,500 characters; tool results stay in the thread for follow-ups (FR-8.5) | U1 splitter; NFR-2 | Question 5 |
| `create_agent` uses native structured output for `openai.gpt-4o`; strict JSON schemas allow only fixed properties, so a dict keyed by year is a risk | Review F4.1, Part 5 | Question 12 |
| A low-precision number can match an unrelated evidence value by rounding (for example "3" and 2.94) | Review Part 5 | Questions 14, 15 |
| On Xihe Xu's laptop, Windows Smart App Control blocks the compiled extension of `hypothesis` | Review F4.3 | Question 17 |
| The sample library has one company (AAPL) with two adjacent years and one revenue concept | Review F4.2 | Question 18 |
| Construction ends on 2026-12-16 | `requirements.md` Section 10 | Prefer the simplest rule that meets the requirements |

---

## 3. Questions

### Part A: All tools

## Question 1

What text does a tool return to the model?

A) Plain text. Each item starts with its ID in square brackets, then its facts on one line, then its text. A passage: `[AAPL-FY2025-ITEM7-0003] FY2025 report, Item 7 (Management's Discussion and Analysis)` and the passage text. A figure: `[WMT-FIG-REV-FY2025-R2025] Revenue, FY2025 (Feb 1, 2024 to Jan 31, 2025): 674538000000 USD, filed as "Revenue from Contract with Customer, Excluding Assessed Tax" in the FY2025 report`. Values are the exact filed values, never rounded (recommended)

B) JSON text with one object per item

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 2

How does a tool report a call it cannot serve?

A) It raises `ToolError` with a fixed code and a message that says how to correct the call: `YEAR_NOT_SELECTED` (lists the selected years), `UNKNOWN_SECTION` (lists the sections of that year with their titles), `UNKNOWN_LINE_ITEM` (lists the line items with their labels), `UNKNOWN_OPERATION` (lists the operations), `BAD_OPERANDS`, `UNKNOWN_SOURCE`, and `LIBRARY_FAULT` (Question 3). Finding nothing is not an error: the tool returns one sentence, for example "No filed value of Gross profit for FY2025 in the selected reports." (recommended)

B) Every empty result is also a `ToolError`

X) Other (please describe after [Answer]: tag below)

[Answer]: 

### Part B: `search_report` and `read_section`

## Question 3

What does `search_report` do when the index returns nothing for a selected year? (The index returns the nearest passages whenever it holds any for that company and year, so an empty result means the year has no vectors.)

A) It checks SQLite. If the year has passages there, it raises `LIBRARY_FAULT` ("the search index has no passages for the FY2025 report; the library must be rebuilt"), which U3 turns into an error, not into "Not found in the reports". If SQLite has none either, it returns "No passages found" (recommended; review F3.1, F3.2)

B) It always returns "No passages found"

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 4

Where does the text of a search result come from?

A) From SQLite: the index supplies only the evidence IDs and their order, and each passage is read again with `PassageStore.get`. A hit whose ID is not in SQLite is dropped. So the quote that is checked is the text that the evidence card shows (recommended; review F3.3)

B) From the index, as `PassageIndex.search` returns it today

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 5

How much does `read_section` return for a long section?

A) The passages of the section in order, up to 12 passages (about 18,000 characters). When the section is longer, a last line says how many passages were left out and suggests `search_report` for the rest (recommended; NFR-2)

B) The whole section, with no limit (NFR-2.2 as written)

C) Pages of 12 passages, with a third argument `start` (changes the C5 signature)

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 6

What does `read_section` do with a section label that does not exist, and with a section that has no text?

A) An unknown label raises `UNKNOWN_SECTION` with the list of that year's sections and titles. A known section without text (for example "Item 6. [Reserved]") returns "Item 6 of the FY2025 report has no text." (recommended; review F1.3)

B) Both raise `ToolError`

X) Other (please describe after [Answer]: tag below)

[Answer]: 

### Part C: `find_financial_data`

## Question 7

Which fiscal years may the model ask `find_financial_data` for?

A) A selected year or an earlier year. The tool looks only in selected reports and raises `YEAR_NOT_SELECTED` when no selected report holds that year. NFR-3.4 is read for this tool as "the report that filed the value is selected", which meets FR-6.2 and US-6.1 AC3. The business rules record this reading of FR-2.4 together with FR-6.2 (recommended)

B) Selected years only. Earlier-year figures printed in a selected report are not offered, so FR-6.2 is not met

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 8

When several selected reports filed a value for the same year, which value is used?

A) As approved (FR-6.3, D1): the year's own report when it is selected, otherwise the earliest filed selected report. Known effects: NVIDIA diluted EPS FY2024 to FY2025 -75.36% instead of +147.06%; Pfizer revenue FY2023 to FY2024 +24.97% today, +8.77% after the U1 revenue fix, instead of +6.84%. No requirements change

B) The most recent selected report that holds the year. The tool names that report and adds a note when another selected report filed a different value. Comparisons then use one basis (NVIDIA +147.06%, Pfizer +6.84%). This needs the requirements change RC-1 (FR-6.3, D1), approved by the team through the workflow before U2 Code Generation (recommended)

C) As in A, plus the note of B whenever another selected report filed a different value. No requirements change, but the value used by default can still mislead

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 9

How does a row of the Figures part get its label, fiscal year, unit, and source?

A) The model gives only the source ID (a figure ID, a calculation ID, or the evidence ID of a quoted figure), the value as it is to be shown, and, for a calculated value, a short label. Code fills in the filed label, the fiscal year, the unit, the source report, and the formula from the evidence record, so a net-sales figure cannot be shown as "Total revenue" (recommended; review F2.2, F2.3)

B) The model writes every field; the check verifies the value and the ID only

X) Other (please describe after [Answer]: tag below)

[Answer]: 

### Part D: `calculate`

## Question 10

Which operations does `calculate` support?

A) Five: `sum` (a + b + ...), `difference` (b - a), `percent_change` ((b - a) / a x 100), `ratio` (a / b), `percent_of` (a / b x 100, for margins and shares). Results are exact `Decimal` values; division by zero is `BAD_OPERANDS` (recommended)

B) The five of A plus `average` and `cagr` (compound annual growth over the years between two values)

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 11

How are the operands of a calculation checked?

A) `operands` and `operand_sources` stay as in C5. Each source must be in the evidence record: a figure ID or a calculation ID, whose exact value must equal the operand; or the evidence ID of a passage, for a quoted figure, whose text must contain the operand's number (the result is then labelled "based on a quoted figure"). Otherwise `BAD_OPERANDS` or `UNKNOWN_SOURCE` (recommended; operands cannot be mistyped)

B) `operands` is removed and the tool reads each value from its source (simpler for the model; changes the C5 signature; quoted figures need another argument)

C) The operands are trusted; the answer check finds wrong numbers later

X) Other (please describe after [Answer]: tag below)

[Answer]: 

### Part E: The answer schema

## Question 12

What shape does `AgentAnswer` take?

A) The fields of C6: `scope`, `answer` (sentences with `text`, `citations`, `topic`), `figures` (Question 9), `quotes` (`text`, `evidence_id`, `topic`), `comparison` (rows with `aspect`, `status` of "changed", "same", or "only_some_years", and `cells` as a list of fiscal year and sentences), `not_found` (topics), `suggestions`. A list instead of a dict keyed by year, and every field required with no defaults, so the schema works with native structured output (recommended; review F4.1)

B) The same fields with `cells` as a dict keyed by fiscal year, like `ComparisonRow` in C1

X) Other (please describe after [Answer]: tag below)

[Answer]: 

### Part F: The answer check

## Question 13

Which differences does the quote check ignore (FR-8.2)?

A) Spacing (any run of spaces, line breaks, or non-breaking spaces counts as one space; ends are trimmed) and the style of quotation marks and apostrophes (curly and straight are the same). Everything else must match exactly, including case, dashes, and punctuation. The quote must lie inside one passage of the evidence (recommended)

B) As A, and also case and dash style

C) As A, and an ellipsis ("...") may join two parts of the same passage

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 14

What counts as a number to check, and when does a shown number match a value (FR-6.6, FR-8.3)?

A) A number is a run of digits with its sign, decimal part, and any "$", "%", or scale word (thousand, million, billion, trillion). Not checked: fiscal years ("FY2025", a four-digit year from 1990 to 2100), item and note numbers ("Item 7", "Note 12"), and dates. A shown number matches when the exact value, converted to the shown scale and rounded half-up to the shown decimal places, equals it. A quoted figure matches only as written (D2) (recommended)

B) As A, but numbers are checked only in the Figures part; sentences of the Answer part may not hold other numbers than years

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 15

Against which evidence is a number in a sentence checked?

A) Against the items that the same sentence cites (figures, calculations, or passages); the Figures part is checked against each row's source ID. This stops a low-precision number from matching an unrelated value (recommended)

B) Against any item of the conversation's evidence (FR-8.3 read literally)

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 16

How is the neutral gap line built from a topic phrase (D4, FR-8.7)?

A) "No supported statement on {topic}." The topic is trimmed to 100 characters without a final full stop. A topic that holds a digit or a quotation mark is replaced by "one part of the question", so the line makes no claim (recommended)

B) "Not found in the selected reports: {topic}."

X) Other (please describe after [Answer]: tag below)

[Answer]: 

### Part G: Tests

## Question 17

How are the `hypothesis` tests of NFR-6.8 run on a laptop where Windows Smart App Control blocks it?

A) The property tests use `hypothesis` as required. They are run and recorded on a laptop where it loads; elsewhere pytest runs with `-p no:hypothesispytest` and those modules skip through `pytest.importorskip("hypothesis")` (recommended)

B) The property tests are replaced by table-driven tests (changes NFR-6.8, so a requirements change)

X) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 18

Where do the tests get figures with two concepts, a restatement, and a split?

A) The U2 tests write small figure sets into a library in `tmp_path` with `LibraryWriter`: a company with two revenue concepts (like Walmart), a value restated between reports (like Pfizer), and a split (like NVIDIA). The U0 sample files stay unchanged (recommended)

B) New sample companyfacts files under `tests/fakes/` (a U0 change)

X) Other (please describe after [Answer]: tag below)

[Answer]: 
