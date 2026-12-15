# Functional Design Plan: U1 Report library

## Purpose

U1 (owner: Zheng Kang) builds the report library and gives read access to it: C3 storage and C4 ingestion, plus `FakePassageIndex` and the small-library helper for the tests of later units.

**Inputs:** `unit-of-work.md` (U1 and its notes for Functional Design), `unit-of-work-story-map.md` (US-7.1 AC5), `component-methods.md` (C3, C4), `requirements.md` (F1, FR-6.2, FR-6.3, FR-7.3, D1, D7, D10, NFR-2.1, NFR-3.7, NFR-4.3, NFR-7.4), `application-design.md` Section 8 (notes 5 and 6), `tech-env.md`, and the approved U0 design and code.

**Outputs** (in `aidlc-docs/construction/u1-report-library/functional-design/`): `business-logic-model.md`, `business-rules.md`, `domain-entities.md`. U1 has no user interface, so no `frontend-components.md`.

**How the answers were given.** Zheng Kang gave a standing instruction on 2026-12-14T19:10:00Z to complete all of U1 ("总之帮我把我的部分全部做好。批准"). Each answer below was therefore chosen by the AI: it is the recommended option, marked "(AI, recommended)". Zheng Kang can change any answer when reviewing; the design is then updated through the workflow.

---

## 1. Plan Steps

- [x] Analyse the unit definition, the story map, and the component methods for U1
- [x] Write the questions (Section 3)
- [x] Answer the questions (AI, recommended options, under the standing instruction)
- [x] Analyse the answers for ambiguities (none: each answer names one option)
- [x] Generate `domain-entities.md`
- [x] Generate `business-rules.md`
- [x] Generate `business-logic-model.md`
- [x] Present the completion message (passed under the standing instruction; reviewed at the end)

---

## 2. Context Found During Analysis

| Fact | Source | Effect on U1 |
| --- | --- | --- |
| EDGAR offers `company_tickers.json` (ticker to CIK), `submissions/CIK##########.json` (filings, with report date and primary document), and `api/xbrl/companyfacts/CIK##########.json` (every filed value with its accession number and fiscal year) | SEC EDGAR public APIs | Three JSON downloads plus one web page per report; no third-party library is needed (FR-1.1) |
| Each companyfacts value carries `accn` (the filing that reported it), `fy`, `fp`, `form`, `start`, `end` | SEC companyfacts format | The filing that reported a value and the company's own fiscal year can be read directly (FR-1.7, FR-1.8, FR-6.2) |
| Real 10-K pages repeat each item heading in the table of contents | EDGAR 10-K pages | The parser must tell the table of contents from the item itself (Question 3) |
| Note headings differ between companies: "Note 1 – ...", "NOTE 1: ...", "Note 1. ..." | `requirements.md` Section 12 | Note recognition needs a flexible rule and must keep unrecognised note text under "Item 8" (Question 4) |
| Construction ends on 2026-12-16 | `requirements.md` Section 10 | Prefer the simplest rule that meets the requirements |

---

## 3. Questions

### Part A: Sections and passages

## Question 1

What text is used as the section label of a passage?

A) The short labels of FR-1.6: "Item 1A", "Item 7", "Item 8", "Item 8, Note 12", "Other". The title of each section ("Risk Factors", "Income Taxes") is stored separately and returned with the list of sections, so the agent can see what each note is about

B) The label with its title in one string: "Item 1A Risk Factors", "Item 8, Note 12 Income Taxes"

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)

## Question 2

How is a section split into passages, and what is the evidence ID?

A) Paragraphs of a section are joined in order until a passage would pass 1,500 characters; a paragraph longer than that is split at sentence ends. A passage never crosses a section. The evidence ID is `{TICKER}-FY{year}-{section code}-{position:04d}`, with section codes `ITEM1A`, `ITEM7`, `ITEM8`, `I8N12`, `OTHER`; positions start at 0 in each section

B) Fixed windows of 1,000 characters with 200 characters of overlap

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)

## Question 3

How does the parser tell the table of contents from the item headings?

A) Every line that looks like an item heading starts a candidate section. When the same item appears more than once, the occurrence with the most text is kept; the text of the shorter occurrences (the table of contents) goes to "Other". Text before the first item (the cover page) also goes to "Other"

B) Skip every heading inside a `<table>`

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended). Refined during Code Generation: see BR-U1-11 (runs of item headings instead of the longest occurrence)

## Question 4

How are notes inside Item 8 recognised?

A) A line of at most 150 characters inside Item 8 that starts with "Note N" (any case) followed by a separator (`.`, `:`, `-`, en dash, em dash) or by a capitalised title, where N is larger than the last note number found. Text before the first note keeps the label "Item 8"

B) Only "Note N –" with an en dash, as in the sample report

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)

### Part B: Figures

## Question 5

What is the format of the line-item map (`ingestion/line_items.json`)?

A) A JSON list of the 13 fixed line items. Each has a key (`revenue`), a short code for figure IDs (`REV`), a display label, the kind (`duration` or `instant`), the unit (`USD` or `USD/shares`), the ordered list of `us-gaap` concepts to try, and optional per-company concept lists that come first for that ticker

B) A Python dictionary in the code

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)

## Question 6

Which values are stored when a figure was filed more than once?

A) Every value, once for each report that filed it. The figure ID is `{TICKER}-FIG-{code}-FY{fiscal year}-R{fiscal year of the report}`, for example `AAPL-FIG-REV-FY2024-R2025`. `lookup_figures` in U2 applies FR-6.3 and D1 to choose the value; U1 does not choose

B) Only the value from the most recent report

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)

## Question 7

Which filed values belong to a report?

A) Values in `companyfacts` whose `accn` is the report's accession number and whose `form` is `10-K`. For `duration` line items only periods of 330 to 400 days are kept (no quarters). Per report and line item, the first concept in the map that has any value wins, so concepts are never mixed within one report. The fiscal year of a value is the report's fiscal year minus the number of whole years between the two period ends

B) Every value with `fp = FY`, whatever filing reported it

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)

### Part C: Downloads, fiscal years, and the run

## Question 8

How is the company's own fiscal year found (FR-1.7)?

A) From the `fy` field of the companyfacts values reported in that 10-K. If the file has none, the year of the period end is used, minus one when the period ends in the first seven days of January (52/53-week years). The label is "FY2025 (ended Jan 31, 2025)"

B) Always the calendar year of the period end

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)

## Question 9

What happens on a second run of `reporttrace-ingest`?

A) Downloaded files are read from `data/raw/{ticker}/` and not downloaded again (FR-1.4). The SQLite rows of each ingested company are replaced. A filing is embedded again only if its passages changed or the embedding model changed; otherwise its vectors are kept (NFR-2.1). If the configured embedding model differs from the one recorded, the whole index is rebuilt and the new name is recorded (D10)

B) Delete `data/` and rebuild everything each time

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)

## Question 10

What does the run do with the tickers argument and failures?

A) `--tickers` defaults to the ten demo companies of FR-1.2 and `--years` to 3. A company that fails is rolled back, reported with its error, and the run continues (D7). The summary is printed and saved to `data/logs/ingestion_summary.json`. The exit code is 0 when every company succeeded, otherwise 1

B) Stop at the first failure

X) Other (please describe after [Answer]: tag below)

[Answer]: A (AI, recommended)
