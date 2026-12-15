# Functional Design Plan: U2 Evidence

## Purpose

U2 (owner: Chengcheng Chen) builds the evidence layer: the four read-only tools (C5) that retrieve and calculate evidence, `agent/context.py` (`AgentContext`, `EvidenceRecord`), `agent/answer_schema.py` (`AgentAnswer`), and the answer check (C8, `agent/checking.py`), which decides what of the agent's answer is supported by the evidence.

**Inputs:** `unit-of-work.md` (U2 and its notes for Functional Design), `unit-of-work-story-map.md` (US-6.1, US-6.2, US-8.1 and the U2 parts of US-3.x, US-4.x, US-5.x, US-7.x, US-8.2, US-9.1), `component-methods.md` (C5, C6, C8), `requirements.md` (FR-2.4, FR-3.6, FR-5.1, FR-6.1 to FR-6.6, FR-7.1, FR-8.1 to FR-8.7, D1, D2, D4, NFR-2.2, NFR-3.4, NFR-3.6, NFR-6.4, NFR-6.8), `application-design.md` Section 8, `tech-env.md`, the approved U0 and U1 design and code (`domain.py`, the stores, `line_items.json`, the evidence and figure ID patterns), and the cross-unit review of U0 and U1 recorded in `audit.md` (2026-12-15).

**Outputs** (in `aidlc-docs/construction/u2-evidence/functional-design/`): `business-logic-model.md`, `business-rules.md`, `domain-entities.md`. U2 has no user interface, so no `frontend-components.md`.

**How to answer.** Write the letter of your choice after each `[Answer]:` tag, followed by a short reason. Each question marks one option as recommended; you may choose any option or describe another one under X.

---

## 0. How This File Was Put Together (2026-12-15)

This plan existed in two versions, written independently on 2026-12-15, and Git could not merge them.

| Version | Written | Content | Record in `audit.md` |
| --- | --- | --- | --- |
| Review session | 2026-12-15T08:19:24Z, in Xihe Xu's session, after the cross-unit review of U0 and U1 | 18 questions in seven parts, no answers | "Functional Design - U2 Evidence: Plan and Questions" |
| Owner's session | 2026-12-15T08:58:00Z, in Chengcheng Chen's session, on a branch that did not hold the review session's file | 13 questions in three parts, all answered A by Chengcheng Chen; the design and the code of U2 follow this version | "CONSTRUCTION - Functional Design U2 (Start, Questions Written)" and the four entries after it |

The owner's version is the plan that U2 followed, so its steps, questions, and answers are the plan of record (Sections 1 to 3). The review session's questions were never answered; they are kept in Section 4 with a table that says where each point stands.

**Damage found in the merged-in file (commit dff537b) and how it was repaired.** The 13 answers had been written into the first 13 places where the text `[Answer]:` occurs. Each question holds that text twice (once in its option X and once as the tag), and the "How to answer" paragraph holds it once. So the answer to Question 1 stood in the "How to answer" paragraph, the answers to Questions 2 and 3 stood in Question 1, and so on; the file ended inside Question 7, and the text of Questions 8 to 13 is not in the repository. In this file:

- each of the 13 reasons is placed under the question it was written for, in the order in which they stood in the damaged file (the topic of every reason fits its question, which confirms the order);
- the option X of Questions 1 to 7 and the "How to answer" paragraph read as they did before the answers were pasted into them;
- the text of Questions 8 to 13 is **not** written again. Section 3 gives, for each of them, only what the records show: the answer (A, from `audit.md`), the reason (from the damaged file), and the business rules that name the question.

No answer, approval, or question text was added that is not in the two versions or in `audit.md`. The damaged file is unchanged in commit dff537b. Section 5 lists what the existing records cannot confirm.

---

## 1. Plan Steps

Steps of the owner's session, as recorded there:

- [x] Analyse the unit definition, the story map, the component methods, and the U0/U1 code for U2
- [x] Write the questions (Section 3)
- [x] Chengcheng Chen answers the questions (2026-12-15T09:05:00Z: "全部按推荐选项回答 U2 的 13 道题，理由用你的话写"; she chose every recommended option and asked the AI to write the reasons)
- [x] Analyse the answers for ambiguities (none: each answer names one option)
- [x] Generate `domain-entities.md`
- [x] Generate `business-rules.md`
- [x] Generate `business-logic-model.md`
- [x] Present the completion message (waiting for approval)

Added after the merge:

- [x] Put the two versions of this plan together and list what the records cannot confirm (2026-12-15, peer review by Xihe Xu; Sections 0, 4, and 5)
- [ ] Chengcheng Chen confirms Section 5 (the answers to Questions 1 to 13 as placed here, and the text of Questions 8 to 13)

The changes that the peer review made to the design are tracked as change request UC-3 in `u2-evidence-code-generation-plan.md` (Steps 10 on) and in Section 12 of `business-rules.md`.

---

## 2. Context Found During Analysis

### 2.1 Owner's Session

| Fact | Source | Effect on U2 |
| --- | --- | --- |
| Evidence IDs look like `AAPL-FY2025-ITEM7-0003`; figure IDs like `AAPL-FIG-REV-FY2024-R2025`; both patterns are in `domain.py` | U1 code | Tools and the check can tell an ID's kind from its pattern; calculation IDs need a pattern of their own (Question 3) |
| `FigureStore.find` returns every filed value of a line item in the given reports; U1 does not choose between duplicates | U1 Question 6 | `lookup_figures` applies FR-6.3 and D1 (Question 7) |
| Section labels are `Item 7`, `Item 8, Note 12`, `Item 15, Note 3`, `Other`; `PassageStore.list_section_titles` returns each label with its title | U1 BR-U1-10 to BR-U1-12 | `read_section` takes a label and can list the valid labels in its error (Question 5) |
| Real sections are long: Item 1A and Item 7 often hold 40 to 120 passages of up to 1,500 characters | U1 demo library build | A whole Item 7 can pass 100,000 characters, so `read_section` needs a size cap (Question 5) |
| `CheckedAnswer`, `FigureRow`, `QuoteItem`, `ComparisonRow`, `GapItem`, `CheckFailure`, `RemovedItem` already exist in `domain.py` | U0 code | U2 fills these types; Functional Design may add fields |
| Construction ends on 2026-12-16 | `requirements.md` Section 10 | Prefer the simplest rule that meets the requirements |

### 2.2 Review Session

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

## 3. Questions of the Owner's Session (Plan of Record)

All 13 questions were answered A by Chengcheng Chen on 2026-12-15 ("全部按推荐选项回答 U2 的 13 道题，理由用你的话写"); at her request the AI wrote the reasons. The Functional Design was approved by her on 2026-12-15 ("批准 U2 设计").

### Part A: Tools

## Question 1

Which operations does `calculate` support (FR-6.4)?

A) A fixed list of five: `difference` (b - a), `percent_change` ((b - a) / a x 100), `ratio` (a / b), `percent_of` (a / b x 100, for margins and shares), and `sum` (two to ten operands). Each operation checks its number of operands. All arithmetic uses `decimal.Decimal` with 28 significant digits; division by zero is a tool error

B) Only `difference` and `percent_change`

X) Other (please describe after [Answer]: tag below)

[Answer]: A. A fixed list is safe and covers the questions in our test set (changes, growth rates, margins, totals); Decimal keeps the result exact

## Question 2

Where may the operands of `calculate` come from?

A) Every operand must name its source in `operand_sources`: a figure ID or calculation ID already in the evidence (its value must equal the operand exactly), or an evidence ID of a passage in the evidence whose text contains the operand as written (a quoted figure, FR-6.5). Any other operand is a tool error, so the model cannot invent an input. A result with a passage source is marked "based on a quoted figure"

B) Any number; only the result is checked later

X) Other (please describe after [Answer]: tag below)

[Answer]: A. If the model could type any operand, it could invent an input and the result would look official; tying each operand to evidence closes that hole

## Question 3

What does each tool return to the model?

A) Plain text, one block per item, each starting with its ID in square brackets and its fiscal year, for example `[AAPL-FY2025-ITEM7-0003] FY2025, Item 7 (Management's Discussion and Analysis)` followed by the text; figures as `[AAPL-FIG-REV-FY2025-R2025] Revenue, FY2025, 414530000000 USD, filed label "Net sales", from the FY2025 report`; calculations as `[CALC-003] percent_change = 2.0213... from [ID1], [ID2]` with the formula. Calculation IDs are `CALC-{n:03d}`, numbered per conversation. An empty result is a normal text ("No passages found in the FY2025 report for 'xyz'"), not an error

B) JSON objects

X) Other (please describe after [Answer]: tag below)

[Answer]: A. Plain text with the ID first is easy for the model to read and to copy into citations; JSON would cost more tokens for no gain

## Question 4

How many passages does `search_report` return?

A) Always the top 5 for the one requested year (FR-5.1). The model cannot change the number; it searches again with other words if needed

B) The model chooses 1 to 10

X) Other (please describe after [Answer]: tag below)

[Answer]: A. A fixed number keeps cost and context size predictable; the agent can search again with other words, which FR-3.3 already allows

## Question 5

What does `read_section` accept and return (NFR-2.2)?

A) A section label exactly as stored (`Item 7`, `Item 8, Note 12`), matched without regard to case and extra spaces. An unknown label is a tool error that lists the valid labels with their titles for that year. The section is returned in order up to 20 passages (about 30,000 characters); a longer section is cut there with a note that says how many passages were left out and suggests `search_report`

B) The whole section, however long

X) Other (please describe after [Answer]: tag below)

[Answer]: A. A whole Item 7 can pass 100,000 characters, which would waste tokens; 20 passages keep one call readable, and the note tells the model what to do next

## Question 6

Which years may `find_financial_data` be asked for (FR-6.2)?

A) Any fiscal year that has a value of that line item in one of the selected reports, including an earlier year printed in a selected report (for example FY2023 in the FY2024 report). The line item must be one of the fixed keys (`revenue`, `net_income`, ...); an unknown key is a tool error that lists the valid keys. A year with no value returns "No filed value", not an error

B) Only the selected years

X) Other (please describe after [Answer]: tag below)

[Answer]: A. FR-6.2 asks for earlier-year figures printed in a selected report, so only-selected-years would break a requirement

## Question 7

When a figure was filed more than once, which value does `find_financial_data` return (FR-6.3, D1)?

A) Exactly one value: the one from the fiscal year's own report if that report is selected; otherwise the one from the earliest filed selected report that contains it. Only the chosen figure goes into the evidence, so the answer cannot cite the other value

B) All values, and the model chooses

X) Other (please describe after [Answer]: tag below)

[Answer]: A. Giving the model one value removes the chance of citing the wrong duplicate, and the rule stays in tested code instead of the prompt

### Questions 8 to 13 (Answer Schema and Answer Check)

The text and the options of these six questions are lost (Section 0). What the records show:

| Question | Topic, as far as the rules that name the question show | Answer | Reason, as written in the damaged file | Rules that name the question |
| --- | --- | --- | --- | --- |
| 8 | How a row of the Figures part is built | A | If code builds the shown value from the evidence, a figure in the Figures part cannot be wrong; the model only chooses what to show | BR-U2-33, BR-U2-37, BR-U2-38; `AgentFigure` in `domain-entities.md` ("Question 8") |
| 9 | Citations of the sentences | A | FR-7.1 says every statement has a citation; one rule for all sentences is also simpler to check and to explain | BR-U2-26 to BR-U2-29; `AgentSentence` in `domain-entities.md` ("Question 9") |
| 10 | The quote check | A | This is exactly what FR-8.2 asks for; ignoring case would let a changed quote pass, and a minimum length stops one-word 'quotes' | BR-U2-30 to BR-U2-32 ("Question 10") |
| 11 | Numbers in sentences and the rounding rule | A | Numbers in sentences can be wrong too; the rounding rule is FR-6.6, and skipping years and Item/Note numbers avoids false removals | BR-U2-28, BR-U2-34 to BR-U2-36 ("Questions 8 and 11") |
| 12 | The neutral gap line | A | The line must make no claim (D4); cleaning the topic guarantees that no unchecked number or quote reaches the user through a gap line | BR-U2-40 ("Question 12, D4") |
| 13 | Answers outside the reports (scope) | A | Questions outside the reports must not get facts or advice (US-9.1); an empty answer with gap lines is honest and still tells the user what is missing | BR-U2-43, BR-U2-44, BR-U2-46 ("Question 13") |

---

## 4. Questions of the Review Session (Not Answered)

These 18 questions were written in Xihe Xu's session from the findings of the cross-unit review of U0 and U1. No answer to them is recorded in `audit.md`, and the design of U2 was not made from them. They are kept because they hold review findings. They are not open questions of this stage: the stage was completed with the owner's question set.

### 4.1 Where Each Point Stands

"Owner" refers to the questions of Section 3; "UC-3" to the change request of the peer review of 2026-12-15 (Section 12 of `business-rules.md`).

| Review question | Point | Where it stands |
| --- | --- | --- |
| 1 | Tool output as plain text with the ID first and exact values | Decided by the owner (Question 3, BR-U2-20 to BR-U2-22). UC-3 adds the concept and a note on differing values to the figure text |
| 2 | Tool errors with fixed codes; an empty result is not an error | Decided by the owner (BR-U2-3, BR-U2-4), with other code names. UC-3 adds `LIBRARY_FAULT`, `INCOMPATIBLE_UNITS`, and `NOT_COMPARABLE` |
| 3 | A selected year with text in SQLite and nothing in the index | Not in the owner's set. Changed by UC-3: `LIBRARY_FAULT` |
| 4 | The text of a search result comes from SQLite | Not in the owner's set. Changed by UC-3 |
| 5 | Size of a `read_section` result | Decided by the owner (Question 5): at most 20 passages. Whether a cut section meets NFR-2.2 as written is open (Section 5) |
| 6 | Unknown section label; section without text | Decided by the owner (BR-U2-10); a section without text returns one sentence |
| 7 | Years that `find_financial_data` accepts | Decided by the owner (Question 6, BR-U2-13) |
| 8 | Which value is used when several selected reports filed one | Decided by the owner (Question 7): as approved in FR-6.3 and D1. The other rule needs the requirements change RC-1, which is open (Section 5). UC-3 adds the note on differing values and refuses a calculation on values that are not on one basis; it does not change the value rule |
| 9 | Label, year, unit, and source of a Figures row | Decided by the owner (Question 8): the label came from the agent. Changed by UC-3: the label of a filed figure comes from the evidence |
| 10 | Operations of `calculate` | Decided by the owner (Question 1): the same five operations |
| 11 | How operands are checked | Decided by the owner (Question 2). Tightened by UC-3: whole numbers, scale, units, comparable inputs |
| 12 | Shape of `AgentAnswer` | Cells are a list in the owner's design. Changed by UC-3: every field required, no default, extra fields refused |
| 13 | What the quote check ignores | Decided by the owner (Question 10, BR-U2-30). BR-U2-30 also ignores the style of dashes, which FR-8.2 does not name (Section 5) |
| 14 | What counts as a number and when it matches | Decided by the owner (Question 11). Changed by UC-3: the sign is kept, short scale forms are read, a year is skipped only when its context confirms it |
| 15 | A number is checked against the items its sentence cites | Decided by the owner (BR-U2-28, BR-U2-36) |
| 16 | The neutral gap line | Decided by the owner (Question 12, BR-U2-40) |
| 17 | Running the `hypothesis` tests where Windows Smart App Control blocks them | Not in the owner's set. On 2026-12-15 `hypothesis` loads on Xihe Xu's laptop and the property tests run there, so nothing is skipped |
| 18 | Test data with two concepts, a restatement, and a split | Not in the owner's set. Added by UC-3 as tests on small libraries in `tmp_path` |

### 4.2 The Questions, as Written in the Review Session

### Part A: All tools

## Question 1

What text does a tool return to the model?

A) Plain text. Each item starts with its ID in square brackets, then its facts on one line, then its text. A passage: `[AAPL-FY2025-ITEM7-0003] FY2025 report, Item 7 (Management's Discussion and Analysis)` and the passage text. A figure: `[WMT-FIG-REV-FY2025-R2025] Revenue, FY2025 (Feb 1, 2024 to Jan 31, 2025): 674538000000 USD, filed as "Revenue from Contract with Customer, Excluding Assessed Tax" in the FY2025 report`. Values are the exact filed values, never rounded (recommended)

B) JSON text with one object per item

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 2

How does a tool report a call it cannot serve?

A) It raises `ToolError` with a fixed code and a message that says how to correct the call: `YEAR_NOT_SELECTED` (lists the selected years), `UNKNOWN_SECTION` (lists the sections of that year with their titles), `UNKNOWN_LINE_ITEM` (lists the line items with their labels), `UNKNOWN_OPERATION` (lists the operations), `BAD_OPERANDS`, `UNKNOWN_SOURCE`, and `LIBRARY_FAULT` (Question 3). Finding nothing is not an error: the tool returns one sentence, for example "No filed value of Gross profit for FY2025 in the selected reports." (recommended)

B) Every empty result is also a `ToolError`

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

### Part B: `search_report` and `read_section`

## Question 3

What does `search_report` do when the index returns nothing for a selected year? (The index returns the nearest passages whenever it holds any for that company and year, so an empty result means the year has no vectors.)

A) It checks SQLite. If the year has passages there, it raises `LIBRARY_FAULT` ("the search index has no passages for the FY2025 report; the library must be rebuilt"), which U3 turns into an error, not into "Not found in the reports". If SQLite has none either, it returns "No passages found" (recommended; review F3.1, F3.2)

B) It always returns "No passages found"

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 4

Where does the text of a search result come from?

A) From SQLite: the index supplies only the evidence IDs and their order, and each passage is read again with `PassageStore.get`. A hit whose ID is not in SQLite is dropped. So the quote that is checked is the text that the evidence card shows (recommended; review F3.3)

B) From the index, as `PassageIndex.search` returns it today

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 5

How much does `read_section` return for a long section?

A) The passages of the section in order, up to 12 passages (about 18,000 characters). When the section is longer, a last line says how many passages were left out and suggests `search_report` for the rest (recommended; NFR-2)

B) The whole section, with no limit (NFR-2.2 as written)

C) Pages of 12 passages, with a third argument `start` (changes the C5 signature)

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 6

What does `read_section` do with a section label that does not exist, and with a section that has no text?

A) An unknown label raises `UNKNOWN_SECTION` with the list of that year's sections and titles. A known section without text (for example "Item 6. [Reserved]") returns "Item 6 of the FY2025 report has no text." (recommended; review F1.3)

B) Both raise `ToolError`

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

### Part C: `find_financial_data`

## Question 7

Which fiscal years may the model ask `find_financial_data` for?

A) A selected year or an earlier year. The tool looks only in selected reports and raises `YEAR_NOT_SELECTED` when no selected report holds that year. NFR-3.4 is read for this tool as "the report that filed the value is selected", which meets FR-6.2 and US-6.1 AC3. The business rules record this reading of FR-2.4 together with FR-6.2 (recommended)

B) Selected years only. Earlier-year figures printed in a selected report are not offered, so FR-6.2 is not met

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 8

When several selected reports filed a value for the same year, which value is used?

A) As approved (FR-6.3, D1): the year's own report when it is selected, otherwise the earliest filed selected report. Known effects: NVIDIA diluted EPS FY2024 to FY2025 -75.36% instead of +147.06%; Pfizer revenue FY2023 to FY2024 +24.97% today, +8.77% after the U1 revenue fix, instead of +6.84%. No requirements change

B) The most recent selected report that holds the year. The tool names that report and adds a note when another selected report filed a different value. Comparisons then use one basis (NVIDIA +147.06%, Pfizer +6.84%). This needs the requirements change RC-1 (FR-6.3, D1), approved by the team through the workflow before U2 Code Generation (recommended)

C) As in A, plus the note of B whenever another selected report filed a different value. No requirements change, but the value used by default can still mislead

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 9

How does a row of the Figures part get its label, fiscal year, unit, and source?

A) The model gives only the source ID (a figure ID, a calculation ID, or the evidence ID of a quoted figure), the value as it is to be shown, and, for a calculated value, a short label. Code fills in the filed label, the fiscal year, the unit, the source report, and the formula from the evidence record, so a net-sales figure cannot be shown as "Total revenue" (recommended; review F2.2, F2.3)

B) The model writes every field; the check verifies the value and the ID only

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

### Part D: `calculate`

## Question 10

Which operations does `calculate` support?

A) Five: `sum` (a + b + ...), `difference` (b - a), `percent_change` ((b - a) / a x 100), `ratio` (a / b), `percent_of` (a / b x 100, for margins and shares). Results are exact `Decimal` values; division by zero is `BAD_OPERANDS` (recommended)

B) The five of A plus `average` and `cagr` (compound annual growth over the years between two values)

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 11

How are the operands of a calculation checked?

A) `operands` and `operand_sources` stay as in C5. Each source must be in the evidence record: a figure ID or a calculation ID, whose exact value must equal the operand; or the evidence ID of a passage, for a quoted figure, whose text must contain the operand's number (the result is then labelled "based on a quoted figure"). Otherwise `BAD_OPERANDS` or `UNKNOWN_SOURCE` (recommended; operands cannot be mistyped)

B) `operands` is removed and the tool reads each value from its source (simpler for the model; changes the C5 signature; quoted figures need another argument)

C) The operands are trusted; the answer check finds wrong numbers later

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

### Part E: The answer schema

## Question 12

What shape does `AgentAnswer` take?

A) The fields of C6: `scope`, `answer` (sentences with `text`, `citations`, `topic`), `figures` (Question 9), `quotes` (`text`, `evidence_id`, `topic`), `comparison` (rows with `aspect`, `status` of "changed", "same", or "only_some_years", and `cells` as a list of fiscal year and sentences), `not_found` (topics), `suggestions`. A list instead of a dict keyed by year, and every field required with no defaults, so the schema works with native structured output (recommended; review F4.1)

B) The same fields with `cells` as a dict keyed by fiscal year, like `ComparisonRow` in C1

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

### Part F: The answer check

## Question 13

Which differences does the quote check ignore (FR-8.2)?

A) Spacing (any run of spaces, line breaks, or non-breaking spaces counts as one space; ends are trimmed) and the style of quotation marks and apostrophes (curly and straight are the same). Everything else must match exactly, including case, dashes, and punctuation. The quote must lie inside one passage of the evidence (recommended)

B) As A, and also case and dash style

C) As A, and an ellipsis ("...") may join two parts of the same passage

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 14

What counts as a number to check, and when does a shown number match a value (FR-6.6, FR-8.3)?

A) A number is a run of digits with its sign, decimal part, and any "$", "%", or scale word (thousand, million, billion, trillion). Not checked: fiscal years ("FY2025", a four-digit year from 1990 to 2100), item and note numbers ("Item 7", "Note 12"), and dates. A shown number matches when the exact value, converted to the shown scale and rounded half-up to the shown decimal places, equals it. A quoted figure matches only as written (D2) (recommended)

B) As A, but numbers are checked only in the Figures part; sentences of the Answer part may not hold other numbers than years

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 15

Against which evidence is a number in a sentence checked?

A) Against the items that the same sentence cites (figures, calculations, or passages); the Figures part is checked against each row's source ID. This stops a low-precision number from matching an unrelated value (recommended)

B) Against any item of the conversation's evidence (FR-8.3 read literally)

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 16

How is the neutral gap line built from a topic phrase (D4, FR-8.7)?

A) "No supported statement on {topic}." The topic is trimmed to 100 characters without a final full stop. A topic that holds a digit or a quotation mark is replaced by "one part of the question", so the line makes no claim (recommended)

B) "Not found in the selected reports: {topic}."

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

### Part G: Tests

## Question 17

How are the `hypothesis` tests of NFR-6.8 run on a laptop where Windows Smart App Control blocks it?

A) The property tests use `hypothesis` as required. They are run and recorded on a laptop where it loads; elsewhere pytest runs with `-p no:hypothesispytest` and those modules skip through `pytest.importorskip("hypothesis")` (recommended)

B) The property tests are replaced by table-driven tests (changes NFR-6.8, so a requirements change)

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

## Question 18

Where do the tests get figures with two concepts, a restatement, and a split?

A) The U2 tests write small figure sets into a library in `tmp_path` with `LibraryWriter`: a company with two revenue concepts (like Walmart), a value restated between reports (like Pfizer), and a split (like NVIDIA). The U0 sample files stay unchanged (recommended)

B) New sample companyfacts files under `tests/fakes/` (a U0 change)

X) Other (please describe after [Answer]: tag below)

[Answer]: (not answered; this question set was not used - see Section 4.1)

---

## 5. What the Existing Records Cannot Confirm (Waiting for the Team)

Nothing below was decided or approved in this file.

| No. | Open point | Who decides |
| --- | --- | --- |
| 1 | The text and options of Questions 8 to 13 of the owner's session are lost. Section 3 shows only the answer, the reason, and the rules that name each question | Chengcheng Chen (restore her file, or confirm Section 3) |
| 2 | The reasons of Questions 1 to 7 were put back under their questions by their order in the damaged file | Chengcheng Chen |
| 3 | The owner's entries in `audit.md` are not in time order: the approval of the design is recorded at 09:12:00Z, before the entry that records the answers and the artifacts (09:20:00Z); the approval of the code plan (09:13:00Z) stands before the entry that presents the plan (09:15:00Z); this plan gives 09:05:00Z for the answers. The entries were left as they are | Chengcheng Chen |
| 4 | Question 5: `read_section` cuts a section after 20 passages. NFR-2.2 says "`read_section` returns one section". Either the team confirms that a cut section with a note meets NFR-2.2, or NFR-2.2 is changed (proposal RC-2) | The team |
| 5 | Question 7 and FR-6.3, D1: with the approved rule, two selected reports can give values that are not on one basis (NVIDIA diluted EPS after the 2024 split, Pfizer revenue after the reclassification). The proposal RC-1 (the most recent selected report that holds the year) is recorded in `audit.md` and is not approved | The team |
| 6 | Walmart: the line item `revenue` holds net sales, not total revenues, and U1 does not store the concept of a figure. The proposal UC-2 (U1) is recorded in `audit.md` and is not approved | Zheng Kang, the team |
| 7 | Change request UC-3 changes rules that Chengcheng Chen approved (Section 12 of `business-rules.md`). The changed design and code wait for her approval | Chengcheng Chen |
| 8 | BR-U2-30 ignores the style of dashes in quotes; FR-8.2 names only spacing and quotation marks | The team |
| 9 | U2 added fields with defaults to `domain.py`, which belongs to U0: `Calculation.based_on_quoted` and `Calculation.fiscal_year` (owner's session), `Calculation.unit` and `FigureRow.source_report` (UC-3) | The four owners of U0 |
