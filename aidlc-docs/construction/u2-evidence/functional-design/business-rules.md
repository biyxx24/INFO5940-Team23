# Business Rules: U2 Evidence

Each rule names the question in `u2-evidence-functional-design-plan.md` (all answered A by Chengcheng Chen) or the requirement it comes from. The rules of Section 12 were added by change request UC-3 (peer review by Xihe Xu, 2026-12-15); a rule of Sections 1 to 11 that they change carries a "Changed by UC-3" note and keeps its approved wording.

## 1. Rules for All Tools

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-1 | The company always comes from `runtime.context.selection.ticker`. No tool has a company argument | FR-2.4, US-3.x AC7 |
| BR-U2-2 | Each tool has a plain function that holds the logic and a thin `@tool` wrapper. The wrapper reads the context, calls the plain function, adds the result to `runtime.context.evidence`, and returns the formatted text. Tools never write to a store | NFR-6.4 |
| BR-U2-3 | Arguments are untrusted: each tool checks its own rules and raises `ToolError(code, message)`. The message says what was wrong and what is valid, so the model can correct itself. U3's middleware returns it to the model as a tool message | NFR-3.4, FR-3.6 |
| BR-U2-4 | An empty result is not an error: the tool returns a text that says nothing was found, and adds nothing to the evidence *Changed by UC-3 (peer review, 2026-12-15): one exception. When the index gives no usable passage although the library holds text for that year, `search_report` raises `LIBRARY_FAULT` (BR-U2-55).* | Question 3 |
| BR-U2-5 | `ALL_TOOLS` is `[search_report, read_section, find_financial_data, calculate]`, in that order | `component-methods.md` C5 |

## 2. `search_report` (Question 4)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-6 | `fiscal_year` must be one of the selected years, else `YEAR_NOT_SELECTED` listing the selected years. One call covers one year | FR-5.1, NFR-3.4 |
| BR-U2-7 | `query` is stripped; it must have 1 to 300 characters, else `EMPTY_QUERY` | NFR-3.4 |
| BR-U2-8 | The tool returns the top 5 passages of `PassageIndex.search(query, ticker, fiscal_year, 5)`. Any passage whose ticker or year differs from the request is dropped (a second guard on the U1 filter) *Changed by UC-3 (peer review, 2026-12-15): the index gives the IDs and their order only; the text is read from SQLite by evidence ID and every hit is checked against the library (BR-U2-54, BR-U2-55). `find_passages` also takes the `PassageStore` and returns a `SearchResult`.* | US-3.x AC6 |

## 3. `read_section` (Question 5)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-9 | `fiscal_year` must be selected (BR-U2-6) | NFR-3.4 |
| BR-U2-10 | The label is matched against the stored labels of that year after collapsing white space and ignoring case (`item 8, note 12` matches `Item 8, Note 12`). No match raises `UNKNOWN_SECTION` with the list of `label: title` lines for that year | NFR-2.2 |
| BR-U2-11 | The section's passages are returned in position order, at most 20. If there are more, the text ends with `[Section cut after 20 of N passages. Use search_report to find a specific part.]`. Only the returned passages go into the evidence *Refined during Code Generation: `read_section_passages` returns a `SectionResult` (passages plus total count) so the wrapper can write the cut note.* | NFR-2.2, Question 5 |

## 4. `find_financial_data` (Questions 6 and 7)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-12 | `line_item` must be one of the keys of `FigureStore.list_line_items()`, after lower-casing and turning spaces into `_`. Else `UNKNOWN_LINE_ITEM` listing `key: label` lines | FR-6.1 |
| BR-U2-13 | The candidates are `FigureStore.find(ticker, line_item, selected years)` with `fiscal_year` equal to the requested year. If no figure of any line item in the selected reports has that year, raise `YEAR_NOT_AVAILABLE`; if only this line item is missing, return `No filed value of {label} for FY{year} in the selected reports.` *Refined during Code Generation: `YEAR_NOT_AVAILABLE` is raised only when no line item at all has a value for that year.* | FR-6.2, US-6.1 AC6 |
| BR-U2-14 | One figure is chosen: the candidate whose `source_fiscal_year` equals `fiscal_year`, if any; otherwise the candidate with the smallest `source_fiscal_year`. Only that figure is returned and added to the evidence *Refined during Code Generation: `lookup_figures` returns a list with 0 or 1 figure.* *UC-3 (peer review, 2026-12-15): the rule is not changed. The values that other selected reports filed for the same line item and year are now reported next to the chosen figure (BR-U2-58). The requirements change RC-1 proposes another choice; it is not approved and not applied (BR-U2-66).* | FR-6.3, D1 |

## 5. `calculate` (Questions 1 and 2)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-15 | Operations, with `a` and `b` the first and second operand: `difference` = b - a (2 operands); `percent_change` = (b - a) / a x 100 (2); `ratio` = a / b (2); `percent_of` = a / b x 100 (2); `sum` = the total (2 to 10). Any other name raises `UNKNOWN_OPERATION` | FR-6.4 |
| BR-U2-16 | Operands arrive as text and are parsed with `Decimal` after removing `,`, `$`, and spaces; `NaN`, `Infinity`, and anything else that is not a finite number raises `BAD_OPERANDS`. `operands` and `operand_sources` must have the same length. Arithmetic uses a local `decimal` context with 28 significant digits. A zero divisor (`a` in `percent_change`, `b` in `ratio` and `percent_of`) raises `DIVISION_BY_ZERO`. No text is ever evaluated as code *Changed by UC-3 (peer review, 2026-12-15): an operand is read as one whole number by the shared number rules (BR-U2-49). A sign, `$`, thousands separators, a percent sign, and a scale (`104.2 billion`, `$999B`) may be part of it; anything else, also `NaN`, `Infinity`, and `1e5`, raises `BAD_OPERANDS`.* | FR-6.4, NFR-3.6 |
| BR-U2-17 | Each operand must match its source in the evidence: a figure ID whose `value` equals the operand; a calculation ID whose `result` equals the operand; or an evidence ID of a passage whose text, with commas removed, contains the operand's digits as written. Else `UNSUPPORTED_OPERAND` naming the operand *Changed by UC-3 (peer review, 2026-12-15): a number quoted from a passage must be a whole number of that passage with its scale, or the same amount written out in full (BR-U2-60); finding the digits anywhere in the text is withdrawn. The operands are also checked against each other (BR-U2-57, BR-U2-59).* | Question 2, US-6.2 AC4 |
| BR-U2-18 | The result is kept exact (US-6.2 AC2). `based_on_quoted` is true if any source is a passage, or a calculation that is itself based on a quoted figure. `fiscal_year` is the common year of the sources, or `None` *Changed by UC-3 (peer review, 2026-12-15): the calculation also carries the `unit` of its result (BR-U2-57).* | FR-6.5, US-6.2 AC3 |
| BR-U2-19 | The formula is written in words and numbers, for example `percent_change = (FY2025 Revenue 414530000000 - FY2024 Revenue 391035000000) / FY2024 Revenue 391035000000 x 100`. The calculation ID is the next `CALC-nnn` of the evidence record | FR-6.4, US-6.2 AC1 |

## 6. Tool Output Format (Question 3)

| ID | Rule |
| --- | --- |
| BR-U2-20 | Passage block: `[{evidence_id}] FY{year}, {section} ({title})` on the first line, then the text, then a blank line |
| BR-U2-21 | Figure block: `[{figure_id}] {label}, FY{year} (period {start} to {end}), {value} {unit}, filed label "{filed_label}", from the FY{source year} report` *Changed by UC-3 (peer review, 2026-12-15): `, us-gaap concept {concept}` follows the filed label when the library stores the concept, and one `Different value:` line follows for each selected report that filed another value (BR-U2-58).* |
| BR-U2-22 | Calculation block: `[{calculation_id}] {operation} = {result}` then `Formula: {formula}` and, if true, `Based on a quoted figure.` *Changed by UC-3 (peer review, 2026-12-15): a line `Unit: {unit}` follows the formula when the unit is known (BR-U2-57).* |

## 7. Answer Check: General (FR-8.1)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-23 | The check is plain code: no model call, no network | FR-8.1 |
| BR-U2-24 | An ID is valid only if it is in the `EvidenceRecord` of the conversation. Its kind comes from its pattern (evidence, figure, or calculation) | FR-8.4, FR-8.5 |
| BR-U2-25 | Each item is checked on its own; a failing item never removes another item. Every failure is a `CheckFailure(part, item_index, reason, text, topic)` with `part` one of `answer`, `figures`, `quotes`, `comparison`, `suggestions` | FR-8.6 |

## 8. Sentences (Questions 9 and 11)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-26 | Every sentence of `answer` and of each comparison cell must have at least one citation, and every citation must be valid (BR-U2-24). Else reason `no_valid_citation` *Changed by UC-3 (peer review, 2026-12-15): the schema no longer carries the citation count (BR-U2-65); a sentence without a citation fails here with `no_valid_citation` and a sentence with more than six citations with `too_many_citations`. An empty sentence fails with `empty_text` and a sentence of more than 600 characters with `too_long`.* | FR-7.1, FR-8.4 |
| BR-U2-27 | A sentence in a comparison cell for year Y may only cite items of year Y (a calculation with no single year may be cited in any cell). Else reason `wrong_year` *Changed by UC-3 (peer review, 2026-12-15): the cell must be for a selected year. A calculation on filed figures may be cited only in the cells of the fiscal years of its inputs (a change from FY2024 to FY2025 in the FY2024 or the FY2025 cell); only a calculation with no filed figure behind it and no single year may still be cited in any cell.* | US-5.x AC4, AC5 |
| BR-U2-28 | Every number found in a sentence (BR-U2-34) must be supported by one of the items it cites (BR-U2-36). Else reason `unsupported_number` *Changed by UC-3 (peer review, 2026-12-15): the numbers are found by BR-U2-49. A number tied to a fiscal year that its support is not about fails with `wrong_year` (BR-U2-61); a number under the name of another line item fails with `wrong_metric` (BR-U2-62).* | FR-8.3 |
| BR-U2-29 | Text in double quotation marks inside a sentence counts as a quote and must pass BR-U2-31 against a cited passage. Else reason `quote_not_found` *Refined during Code Generation: quotes inside a sentence have no 3-word minimum; the `quotes` part keeps it (BR-U2-31).* | FR-8.2 |

## 9. Quotes (Question 10)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-30 | `normalise_quote(text)`: replace `“ ” „ ″` with `"`, `‘ ’ ′` with `'`, `– —` with `-`, non-breaking spaces with spaces; collapse runs of white space into one space; strip. Case is kept | FR-8.2 |
| BR-U2-31 | A quote passes when `normalise_quote(quote)` is a substring of `normalise_quote(passage.text)` for the passage it cites, the quote has at least 3 words, and it contains no `...` or `…`. Outer quotation marks around the whole quote are removed first | FR-8.2, US-8.1 AC1 |
| BR-U2-32 | The cited ID of a quote must be an evidence ID (a passage). Else reason `no_valid_citation` | FR-8.4 |

## 10. Numbers (Questions 8 and 11)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-33 | Display rule (`display_value`): USD values of at least 1 billion are shown as `$X.X billion`, of at least 1 million as `$X.X million`, otherwise with thousands separators and no decimals; `USD/shares` with two decimals (`$6.11`); calculation results of `percent_change` and `percent_of` with one decimal and `%`; `ratio` with two decimals. Rounding is half up. A negative value is shown with a leading `-` *Changed by UC-3 (peer review, 2026-12-15): the unit of the value decides the form (`percent`, `ratio`, `USD`, `USD/shares`); the operation is used only when a calculation carries no unit.* | FR-6.6, US-6.1 AC2 |
| BR-U2-34 | Number finding: a number is a run of digits with optional `,` thousands separators and an optional decimal part, with an optional `$` before it, and an optional `%`, `percent`, or scale word (`thousand`, `million`, `billion`, `trillion`) after it. Skipped: four-digit numbers from 1990 to 2100 that stand alone or follow `FY`; numbers right after `Item` or `Note`; numbers inside an ID *Refined during Code Generation: `10-K` and `10-Q` are skipped as well.* *Changed by UC-3 (peer review, 2026-12-15): replaced by BR-U2-49. Years, dates, section numbers, and IDs are left out only when their context confirms them.* | FR-8.3 |
| BR-U2-35 | `number_matches(shown, exact)`: let `d` be the decimals written in `shown` and `s` its scale (1, 10^3, 10^6, 10^9, 10^12). It matches when `exact / s` rounded half up to `d` decimals equals the shown number. A percent is compared with a percent calculation result; a currency or plain number with a figure value or a non-percent result *Refined during Code Generation: numbers are compared by absolute value, so "fell 2.0%" matches -2.0.* *Changed by UC-3 (peer review, 2026-12-15): the refinement "compared by absolute value" is withdrawn. The sign is part of the match (BR-U2-51), short scales such as `B` and `M` are read (BR-U2-49), and the percent and currency signs are checked against the unit (BR-U2-53). The function is `number_matches(shown, exact, *, change=False)`.* | FR-6.6 |
| BR-U2-36 | A number in a sentence is supported if it matches (BR-U2-35) the value of a cited figure or the result or an operand of a cited calculation, or if its text appears word for word in a cited passage (a quoted figure) *Changed by UC-3 (peer review, 2026-12-15): "word for word in a cited passage" now means a whole number of the passage in the same scale (BR-U2-52). A cited figure also supports the different value that another selected report filed for it (BR-U2-58).* | FR-8.3, FR-6.5 |
| BR-U2-37 | A figure row passes when its `source_id` is a figure or calculation in the evidence; or, for a quoted figure, when `source_id` is a passage in the evidence and `quoted_text` (normalised) appears in it and contains a number. Else reason `unsupported_figure` *Changed by UC-3 (peer review, 2026-12-15): every number of `quoted_text` must be a whole number of the passage at that place, and the text must not start or end inside a word (BR-U2-52). A year alone is not a figure.* | FR-8.3, US-6.1 AC5 |
| BR-U2-38 | The shown figure row is built by code: `label` from the agent, `fiscal_year`, `display_value` (BR-U2-33), and `unit` from the evidence, `formula` for calculations, `quoted=True` and `display_value = quoted_text` as written for quoted figures (D2), and `based_on_quoted` from the calculation *Refined during Code Generation: for `difference` and `sum` the unit comes from the first source figure; a multi-year calculation shows the latest source year.* *Changed by UC-3 (peer review, 2026-12-15): the label of a filed figure is built by code and the label of a calculation is checked (BR-U2-63); the row carries `source_report`; the unit of a calculation comes from `Calculation.unit` (BR-U2-57).* | Question 8, D2 |

## 11. Building the Checked Answer (Questions 12 and 13)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-39 | Failed items are dropped. For each dropped sentence, quote, comparison sentence, or figure, one gap line is added from its topic (for a figure, its label) *Refined during Code Generation: `build_checked_answer(answer, result, evidence, limit_reached, attempt=1)` takes the evidence and the attempt number; `AnswerChecker(selection)` gets the selection in its constructor.* *Changed by UC-3 (peer review, 2026-12-15): a sentence removed as `too_many_sentences` gets no gap line (BR-U2-65).* | FR-8.7, D4 |
| BR-U2-40 | Gap line: `No supported statement on {topic}.` where `topic` is stripped, cut to 80 characters at a word end, and has no final full stop. If the topic contains a digit, a quotation mark, or an ID, the line is `No supported statement on part of the question.` | Question 12, D4 |
| BR-U2-41 | Each `not_found` topic of the agent becomes a gap line by the same rule. Identical gap lines are shown once, in order of first appearance | FR-3.7, US-8.2 AC1 |
| BR-U2-42 | A comparison row whose cells are all empty after the check is dropped; its aspect gives one gap line. A cell for a selected year that is empty gets the gap line `No supported statement on {aspect} for FY{year}.` *Changed by UC-3 (peer review, 2026-12-15): the status of a row that lost a year is set by code (BR-U2-64).* | FR-5.3, US-5.x AC4 |
| BR-U2-43 | If `scope` is `outside_reports` or `other_company`, every sentence, figure, quote, and comparison row is dropped without gap lines, and `notes` gets `The annual reports cannot answer this question.` or `The selection covers {ticker} only.` *Refined during Code Generation: `check()` returns no failures when `scope` is not `answered`, so there is no retry; the agent's `not_found` topics are still shown as gap lines.* | Question 13, US-9.1 |
| BR-U2-44 | If `scope` is `answered` and no answer sentence is left, `notes` gets `No supported answer was found in the selected reports.` | Question 13, US-8.2 AC5 |
| BR-U2-45 | If `limit_reached` is true, `notes` gets `The search limit of 10 steps was reached; the answer uses the evidence found so far.` | FR-3.5 |
| BR-U2-46 | Suggestions with a digit or a quotation mark are dropped silently (they are questions for the user, not statements) *Refined during Code Generation: dropped suggestions are logged as `RemovedItem` with reason `suggestion_with_claim` (not as a check failure).* *Changed by UC-3 (peer review, 2026-12-15): suggestions after the third are dropped and logged as `too_many_suggestions` (BR-U2-65).* | Question 13 |
| BR-U2-47 | Every dropped item becomes a `RemovedItem(part, text, reason, attempt)` for the run log; the removed text is never placed in the `CheckedAnswer` | FR-8.7, US-8.2 AC3 |
| BR-U2-48 | Shown sentences become `AnswerSentence` and shown quotes become `QuoteItem` with the `fiscal_year` of the cited passage | FR-5.2, US-5.x AC3 |

## 12. Rules Changed or Added by Change Request UC-3 (Peer Review, 2026-12-15)

These rules come from the peer review of the generated code by Xihe Xu (`audit.md`, "Peer Review of U2 Evidence"). They are implemented and tested. They change approved rules, so they wait for the re-approval of the unit owner, Chengcheng Chen. The requirements FR-6.3 and D1 are not changed (BR-U2-66).

### 12.1 Numbers (`tools/numbers.py`, used by `calculate` and by the answer check)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-49 | A number is one whole token: an optional sign (`-`, the Unicode minus sign, `+`, or accounting brackets), an optional `$` (a table may print `$ 391,035`), digits with `,` thousands separators or plain digits, an optional decimal part, an optional scale, and an optional `%`, `percent`, or `percentage point(s)`. The scale is a word after one space (`thousand`, `million`, `billion`, `trillion`, `bn`, `mn`) or letters joined to the digits (`K`, `M`, `MM`, `mn`, `B`, `bn`, `T`, `tn`, in any case). A number never starts inside a word or another number: `14` is not a number of `414.5`, and `2025` is not a number of `FY2025`. Digits joined to a word (`Q4`, `COVID-19`, `5-year`, `5G`) are not numbers; `2x` is the number 2. A currency amount that ends in letters that are no scale (`$5Z`) matches nothing. Left out, and only when the context confirms it: text in square brackets, IDs, dates, form names (`10-K`, `10-Q`, `8-K`, `20-F`), ordinals, numbers after `Item`, `Note`, or `Part`, and years written as `FY2025`, `fiscal 2025`, `(2025)`, a range of years, or a year next to a word that confirms it (`in 2025`, `the 2025 report`). In a sentence of an answer, a bare four-digit number from 1990 to 2100 with no such context is read as a year and not as a value; such a number in a passage never supports a value | FR-8.3, review item 2 |
| BR-U2-50 | Size: let `d` be the decimals shown and `s` the scale shown. The number matches a value when the value divided by `s` and rounded half up to `d` decimals has the digits shown; the rounding of FR-6.6 is kept. `$414.5 million` does not match 414.5 billion, and `$999B` is 999 billion | FR-6.6, review item 2 |
| BR-U2-51 | Sign and direction: a written sign must be the sign of the value. Without a written sign the words of the clause decide. The clause ends at a comma, a semicolon, a colon, or `and`, `but`, `while`, `whereas`; up to six words before the number and three after it are read, and the nearest direction word counts. A change (the result of `difference` or `percent_change`) must be negative after a word such as `decreased`, `declined`, `fell`, `down`, or `lower`, and positive otherwise: `fell 2.5%` matches -2.46 and not 2.46; `grew 2.5%` and a plain `2.5%` match 2.46 and not -2.46. Any other value below zero needs `loss`, `losses`, `negative`, or `deficit` next to the number (three words before, two after), and a value above zero must not have one. A value that rounds to zero matches with any sign | FR-8.3, review item 1 |
| BR-U2-52 | A passage supports a number only when it writes the same whole number: the same digits, decimals, scale, and percent sign; a `$` in the answer needs a `$` in the passage. `14.5 billion` is not in `$414.5 billion`, and `$104.2` is not in `$104.2 billion`. A table number is used as the table writes it (`391,035`); the code does not add the scale of a table heading | FR-8.3, FR-6.5, review item 2 |
| BR-U2-53 | A number with a percent sign is compared only with values whose unit is `percent`, and a number without one is never compared with them. A number with `$` is compared only with values whose unit starts with `USD` | FR-8.3, review item 2 |

### 12.2 Evidence Consistency (`search_report`, `EvidenceRecord`)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-54 | `PassageIndex.search` gives the evidence IDs and their order only. `search_report` reads each hit again with `PassageStore.get(evidence_id)` and returns the text stored in SQLite, so the model, the answer check, and the evidence card use the same text | FR-8.2, review item 6 |
| BR-U2-55 | A hit is dropped when the index gives another company or year than the request, when its ID is not in SQLite, or when SQLite holds it for another company or year or its ID does not start with `{ticker}-FY{year}-`. A hit whose index text differs from SQLite keeps the SQLite text. Each case is recorded with `EvidenceRecord.add_anomaly` and logged as a warning. When no usable hit is left although SQLite holds text for that company and year, the tool raises `LibraryFault` (code `LIBRARY_FAULT`), records it with `add_fault`, and logs an error; the message tells the model not to report a gap in the report. When SQLite holds no text for that year, the tool returns the "No passages found" text (BR-U2-4) | NFR-3.4, review item 6 |
| BR-U2-56 | `EvidenceRecord.add_passages` and `add_figures` keep the latest copy of an item; its place in the order stays. When the text of a passage or the value of a figure differs from the copy held, an anomaly is recorded. An old text cannot stay in the evidence for the rest of the conversation | FR-8.5, review item 6 |

### 12.3 Calculations (`calculate`, `find_financial_data`)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-57 | Every operand has a unit: the unit of its figure, the unit of its calculation, or for a quoted number `USD` with `$`, `percent` with a percent sign, and unknown otherwise. `sum`, `difference`, `percent_change`, and `percent_of` need operands of one unit, else `INCOMPATIBLE_UNITS`; `ratio` may divide different units. An unknown unit is accepted only when all operands are quoted from one passage in one scale with no unit sign (one table); otherwise `INCOMPATIBLE_UNITS`. The result gets a unit, stored in `Calculation.unit`: `percent` for `percent_change` and `percent_of`; `ratio`, or `{unit a} per {unit b}`, for `ratio`; the common unit for `sum` and `difference` | FR-6.4, review item 3 |
| BR-U2-58 | When other selected reports filed a different value for the same line item and fiscal year, `find_financial_data` still returns the one figure of BR-U2-14 and adds a `Different value:` line for each such report. The values are stored with `EvidenceRecord.set_differences`. The answer check accepts such a value as supported by the figure's ID, so an answer can state both. `build_checked_answer` adds a note for every figure that the shown answer uses, directly or through a calculation, and that has different values: `The selected reports file different values of {label} for FY{year}: {value} in the FY{a} report, which this answer uses, and {value} in the FY{b} report. The values may not be on the same basis, for example after a restatement or a stock split.` | FR-6.2, FR-6.3, review item 5 |
| BR-U2-59 | `calculate` raises `NOT_COMPARABLE` when (a) an input figure has a different value in a selected report that another input figure comes from (NVIDIA: FY2024 diluted EPS 11.93 from the FY2024 report and FY2025 diluted EPS 2.94 from the FY2025 report, which files 1.19 for FY2024 after the stock split); (b) `percent_change` gets two different line items, or `difference` gets two different line items of different years; (c) two values of one line item are given with the later year first. `difference` of two line items of the same year is allowed (revenue minus cost of revenue). Inputs that are calculations are followed down to their figures. A quoted figure carries no line item and is not checked for (b) and (c) | FR-6.4, review items 3 and 5 |
| BR-U2-60 | A number quoted from a passage must be a whole number of that passage (BR-U2-52), given with its scale as written (`104.2 billion`, `23.5%`) or written out in full (`104200000000` for `$104.2 billion`). A part of a longer number, a year, a date, or a section number is not accepted. When the passage writes the number as negative, the operand needs a minus sign; a minus sign on the operand needs a negative amount or a word such as `loss` in the passage. Else `UNSUPPORTED_OPERAND`; the message says what the passage writes | FR-6.5, review item 3 |

### 12.4 Answer Check (`agent/checking.py`)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-61 | Years in a sentence. (a) A number is tied to a fiscal year when the sentence writes the number and then `in`, `for`, `during`, or `of` and the year (`$391.0 billion in FY2024`), or when its clause names exactly one year, or, if its clause names none, when the sentence names exactly one year before the clause. At least one support of the number (BR-U2-36) must be about that year, else `wrong_year`. A number after `from`, `with`, `to`, `versus`, `vs`, `than`, `over`, `against`, `since`, `after`, `before`, or `following` is the base of a comparison and is not tied. (b) Every fiscal year named in the sentence must be backed by a cited item, else `wrong_year`: a figure backs its fiscal year, a calculation the fiscal years of its input figures, and a passage any year, because code cannot read which years a passage writes about. A year after one of the words above is not checked on its own. (c) A year that names a report (`the FY2025 report`, `the 2025 Form 10-K`) is also backed by a figure that this report filed, or for which it filed a different value, so a figure of an earlier year printed in a selected report can be stated with its source report (FR-6.2) | FR-6.2, FR-8.3, review item 7 |
| BR-U2-62 | Line items in a sentence. The names of the 13 line items (their display labels and a fixed list of other names such as `net sales`, `cost of sales`, `diluted EPS`, `capex`) are found in the sentence, the longest name first. When the sentence names line items, each number needs a support that is a value of one of them, else `wrong_metric`. `total revenue(s)` is accepted for a revenue figure only when it was filed as total revenues: the us-gaap concept `Revenues` when the library stores the concept, else a filed label `Revenue(s)` or `Total revenue(s)`. Walmart's net sales cannot be stated as total revenues. A number supported by a passage is not checked, because a passage carries no line item | FR-8.3, review items 4 and 5 |

### 12.5 Figure Rows, Comparison Rows, and the Schema

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-63 | Figure rows. For a filed figure the label, unit, fiscal year, value, and source report (`FigureRow.source_report`) come from the evidence; the label is the display label of the line item, followed by the filed label when it differs and the us-gaap concept when stored: `Revenue (filed as "Net sales")`. The model's label is not shown. For a calculation the model's label is kept only when it has at most 120 characters, names no line item outside the inputs, has a word of its own operation (`growth`, `change` for a change; `margin`, `ratio`, `percent` for a relation; `total`, `sum` for a sum) and, when all inputs are filed figures, no word of another operation; otherwise the code writes the label (`Percent change in Revenue, FY2024 to FY2025`) and the replaced label is logged as `RemovedItem` with reason `label_replaced`. A quoted figure keeps the model's label, cut to 120 characters; its value is the quoted text and its source report is the report of the passage | FR-3.7, FR-6.2, review item 4 |
| BR-U2-64 | The status of a comparison row is set after the check: `changed` or `same` stays only when every selected year still has a sentence; otherwise the status is `incomplete`, and the gap lines of BR-U2-42 name the missing years. `only_some_years` stays | FR-5.3, review item 7 |
| BR-U2-65 | The provider can enforce the answer schema strictly: every field is required and has no default, `quoted_text` is required and may be `null`, extra fields are refused (`additionalProperties: false`), and the JSON schema has no length or count keywords. The limits of the approved schema stay in force, and the check enforces them: an empty sentence (`empty_text`), a sentence or a quote of more than 600 characters (`too_long`), no citation (`no_valid_citation`), more than six citations (`too_many_citations`), a quoted figure text of more than 200 characters (`unsupported_figure`), a sixth or later passing answer sentence (`too_many_sentences`, no gap line), a fourth or later suggestion (`too_many_suggestions`, logged only). A topic, an aspect, and a figure label are shown with at most 120 characters; an empty aspect is shown as `Comparison` and an empty label of a quoted figure as `Quoted figure`. U3 passes the schema as `ProviderStrategy(AgentAnswer, strict=True)` | FR-3.7, review item 8 |
| BR-U2-66 | `find_financial_data.USE_MOST_RECENT_REPORT` is `False`. It holds the rule proposed by the requirements change RC-1 (the value of the most recent selected report). The option stays off, and BR-U2-14 applies, until the team approves RC-1 and FR-6.3 and D1 are changed | FR-6.3, D1, review item 5 |

### 12.6 Reasons

A failed item has one reason (BR-U2-25). `CheckFailure` reasons: `empty_text`, `too_long`, `no_valid_citation`, `too_many_citations`, `wrong_year`, `unsupported_number`, `wrong_metric`, `quote_not_found` (sentences and comparison sentences); `unsupported_figure` (figure rows); `no_valid_citation`, `too_long`, `quote_not_found` (quotes); `too_many_sentences` (answer sentences). Reasons that are only logged as `RemovedItem`: `label_replaced`, `too_many_suggestions`, `suggestion_with_claim`, `outside_scope`, `not_a_comparison`.

The order of the checks for a sentence is: empty text, length, citations and their count (BR-U2-26), year of the cell (BR-U2-27), numbers with their year and line item (BR-U2-28, BR-U2-61, BR-U2-62), the years named (BR-U2-61), quotes (BR-U2-29), and for answer sentences the count (BR-U2-65).

### 12.7 What the Check Cannot Decide

- A passage backs any fiscal year and any line item (BR-U2-61, BR-U2-62): code cannot read what a passage is about. Figures should come from `find_financial_data`.
- A number after a base word is not tied to a year, and the direction word of a sentence is not compared with two levels. "Revenue rose from $414.5 billion to $391.0 billion", citing the figures of both years, passes although the two values are swapped. A stated change ("grew 6.0%") is checked with its direction (BR-U2-51).
- A sentence that leaves the second year out ("$391.0 billion in FY2024, then $414.5 billion") may be removed as `wrong_year`; the second attempt can name the year.
- Until the library stores the us-gaap concept (change request UC-2 to U1, not decided), `total revenue(s)` is refused for a revenue figure whose filed label is not `Revenue(s)` or `Total revenue(s)`, also when the company's net sales equal its total revenues.
