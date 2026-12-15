# Functional Design Plan: U2 Evidence

## Purpose

U2 (owner: Chengcheng Chen) builds the evidence layer: the four read-only tools (C5) that retrieve and calculate evidence, `agent/context.py` (`AgentContext`, `EvidenceRecord`), `agent/answer_schema.py` (`AgentAnswer`), and the answer check (C8, `agent/checking.py`), which decides what of the agent's answer is supported by the evidence.

**Inputs:** `unit-of-work.md` (U2 and its notes for Functional Design), `unit-of-work-story-map.md` (US-6.1, US-6.2, US-8.1 and the U2 parts of US-3.x, US-4.x, US-5.x, US-7.x, US-8.2, US-9.1), `component-methods.md` (C5, C6, C8), `requirements.md` (FR-2.4, FR-3.6, FR-5.1, FR-6.1 to FR-6.6, FR-7.1, FR-8.1 to FR-8.7, D1, D2, D4, NFR-2.2, NFR-3.4, NFR-3.6, NFR-6.4, NFR-6.8), `tech-env.md`, and the approved U0 and U1 design and code (`domain.py`, the stores, `line_items.json`, the evidence and figure ID patterns).

**Outputs** (in `aidlc-docs/construction/u2-evidence/functional-design/`): `business-logic-model.md`, `business-rules.md`, `domain-entities.md`. U2 has no user interface, so no `frontend-components.md`.

**How to answer.** Write the letter of your choice after each `[Answer]: A. A fixed list is safe and covers the questions in our test set (changes, growth rates, margins, totals); Decimal keeps the result exact` tag, followed by a short reason. Each question marks one option as recommended; you may choose any option or describe another one under X.

---

## 1. Plan Steps

- [x] Analyse the unit definition, the story map, the component methods, and the U0/U1 code for U2
- [x] Write the questions (Section 3)
- [x] Chengcheng Chen answers the questions (2026-12-15T09:05:00Z: "全部按推荐选项回答 U2 的 13 道题，理由用你的话写"; she chose every recommended option and asked the AI to write the reasons)
- [x] Analyse the answers for ambiguities (none: each answer names one option)
- [x] Generate `domain-entities.md`
- [x] Generate `business-rules.md`
- [x] Generate `business-logic-model.md`
- [x] Present the completion message (waiting for approval)

---

## 2. Context Found During Analysis

| Fact | Source | Effect on U2 |
| --- | --- | --- |
| Evidence IDs look like `AAPL-FY2025-ITEM7-0003`; figure IDs like `AAPL-FIG-REV-FY2024-R2025`; both patterns are in `domain.py` | U1 code | Tools and the check can tell an ID's kind from its pattern; calculation IDs need a pattern of their own (Question 3) |
| `FigureStore.find` returns every filed value of a line item in the given reports; U1 does not choose between duplicates | U1 Question 6 | `lookup_figures` applies FR-6.3 and D1 (Question 7) |
| Section labels are `Item 7`, `Item 8, Note 12`, `Item 15, Note 3`, `Other`; `PassageStore.list_section_titles` returns each label with its title | U1 BR-U1-10 to BR-U1-12 | `read_section` takes a label and can list the valid labels in its error (Question 5) |
| Real sections are long: Item 1A and Item 7 often hold 40 to 120 passages of up to 1,500 characters | U1 demo library build | A whole Item 7 can pass 100,000 characters, so `read_section` needs a size cap (Question 5) |
| `CheckedAnswer`, `FigureRow`, `QuoteItem`, `ComparisonRow`, `GapItem`, `CheckFailure`, `RemovedItem` already exist in `domain.py` | U0 code | U2 fills these types; Functional Design may add fields |
| Construction ends on 2026-12-16 | `requirements.md` Section 10 | Prefer the simplest rule that meets the requirements |

---

## 3. Questions

### Part A: Tools

## Question 1

Which operations does `calculate` support (FR-6.4)?

A) A fixed list of five: `difference` (b - a), `percent_change` ((b - a) / a x 100), `ratio` (a / b), `percent_of` (a / b x 100, for margins and shares), and `sum` (two to ten operands). Each operation checks its number of operands. All arithmetic uses `decimal.Decimal` with 28 significant digits; division by zero is a tool error

B) Only `difference` and `percent_change`

X) Other (please describe after [Answer]: A. If the model could type any operand, it could invent an input and the result would look official; tying each operand to evidence closes that hole tag below)

[Answer]: A. Plain text with the ID first is easy for the model to read and to copy into citations; JSON would cost more tokens for no gain

## Question 2

Where may the operands of `calculate` come from?

A) Every operand must name its source in `operand_sources`: a figure ID or calculation ID already in the evidence (its value must equal the operand exactly), or an evidence ID of a passage in the evidence whose text contains the operand as written (a quoted figure, FR-6.5). Any other operand is a tool error, so the model cannot invent an input. A result with a passage source is marked "based on a quoted figure"

B) Any number; only the result is checked later

X) Other (please describe after [Answer]: A. A fixed number keeps cost and context size predictable; the agent can search again with other words, which FR-3.3 already allows tag below)

[Answer]: A. A whole Item 7 can pass 100,000 characters, which would waste tokens; 20 passages keep one call readable, and the note tells the model what to do next

## Question 3

What does each tool return to the model?

A) Plain text, one block per item, each starting with its ID in square brackets and its fiscal year, for example `[AAPL-FY2025-ITEM7-0003] FY2025, Item 7 (Management's Discussion and Analysis)` followed by the text; figures as `[AAPL-FIG-REV-FY2025-R2025] Revenue, FY2025, 414530000000 USD, filed label "Net sales", from the FY2025 report`; calculations as `[CALC-003] percent_change = 2.0213... from [ID1], [ID2]` with the formula. Calculation IDs are `CALC-{n:03d}`, numbered per conversation. An empty result is a normal text ("No passages found in the FY2025 report for 'xyz'"), not an error

B) JSON objects

X) Other (please describe after [Answer]: A. FR-6.2 asks for earlier-year figures printed in a selected report, so only-selected-years would break a requirement tag below)

[Answer]: A. Giving the model one value removes the chance of citing the wrong duplicate, and the rule stays in tested code instead of the prompt

## Question 4

How many passages does `search_report` return?

A) Always the top 5 for the one requested year (FR-5.1). The model cannot change the number; it searches again with other words if needed

B) The model chooses 1 to 10

X) Other (please describe after [Answer]: A. If code builds the shown value from the evidence, a figure in the Figures part cannot be wrong; the model only chooses what to show tag below)

[Answer]: A. FR-7.1 says every statement has a citation; one rule for all sentences is also simpler to check and to explain

## Question 5

What does `read_section` accept and return (NFR-2.2)?

A) A section label exactly as stored (`Item 7`, `Item 8, Note 12`), matched without regard to case and extra spaces. An unknown label is a tool error that lists the valid labels with their titles for that year. The section is returned in order up to 20 passages (about 30,000 characters); a longer section is cut there with a note that says how many passages were left out and suggests `search_report`

B) The whole section, however long

X) Other (please describe after [Answer]: A. This is exactly what FR-8.2 asks for; ignoring case would let a changed quote pass, and a minimum length stops one-word 'quotes' tag below)

[Answer]: A. Numbers in sentences can be wrong too; the rounding rule is FR-6.6, and skipping years and Item/Note numbers avoids false removals

## Question 6

Which years may `find_financial_data` be asked for (FR-6.2)?

A) Any fiscal year that has a value of that line item in one of the selected reports, including an earlier year printed in a selected report (for example FY2023 in the FY2024 report). The line item must be one of the fixed keys (`revenue`, `net_income`, ...); an unknown key is a tool error that lists the valid keys. A year with no value returns "No filed value", not an error

B) Only the selected years

X) Other (please describe after [Answer]: A. The line must make no claim (D4); cleaning the topic guarantees that no unchecked number or quote reaches the user through a gap line tag below)

[Answer]: A. Questions outside the reports must not get facts or advice (US-9.1); an empty answer with gap lines is honest and still tells the user what is missing

## Question 7

When a figure was filed more than once, which value does `find_financial_data` return (FR-6.3, D1)?

A) Exactly one value: the one from the fiscal year's own report if that report is selected; otherwise the one from the earliest filed selected report that contains it. Only the chosen figure goes into the evidence, so the answer cannot cite the other value

B) All values, and the model chooses

X) Other (please describe after 