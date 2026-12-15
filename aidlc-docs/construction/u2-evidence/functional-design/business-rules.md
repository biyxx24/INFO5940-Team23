# Business Rules: U2 Evidence

Each rule names the question in `u2-evidence-functional-design-plan.md` (all answered A by Chengcheng Chen) or the requirement it comes from.

## 1. Rules for All Tools

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-1 | The company always comes from `runtime.context.selection.ticker`. No tool has a company argument | FR-2.4, US-3.x AC7 |
| BR-U2-2 | Each tool has a plain function that holds the logic and a thin `@tool` wrapper. The wrapper reads the context, calls the plain function, adds the result to `runtime.context.evidence`, and returns the formatted text. Tools never write to a store | NFR-6.4 |
| BR-U2-3 | Arguments are untrusted: each tool checks its own rules and raises `ToolError(code, message)`. The message says what was wrong and what is valid, so the model can correct itself. U3's middleware returns it to the model as a tool message | NFR-3.4, FR-3.6 |
| BR-U2-4 | An empty result is not an error: the tool returns a text that says nothing was found, and adds nothing to the evidence | Question 3 |
| BR-U2-5 | `ALL_TOOLS` is `[search_report, read_section, find_financial_data, calculate]`, in that order | `component-methods.md` C5 |

## 2. `search_report` (Question 4)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-6 | `fiscal_year` must be one of the selected years, else `YEAR_NOT_SELECTED` listing the selected years. One call covers one year | FR-5.1, NFR-3.4 |
| BR-U2-7 | `query` is stripped; it must have 1 to 300 characters, else `EMPTY_QUERY` | NFR-3.4 |
| BR-U2-8 | The tool returns the top 5 passages of `PassageIndex.search(query, ticker, fiscal_year, 5)`. Any passage whose ticker or year differs from the request is dropped (a second guard on the U1 filter) | US-3.x AC6 |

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
| BR-U2-14 | One figure is chosen: the candidate whose `source_fiscal_year` equals `fiscal_year`, if any; otherwise the candidate with the smallest `source_fiscal_year`. Only that figure is returned and added to the evidence *Refined during Code Generation: `lookup_figures` returns a list with 0 or 1 figure.* | FR-6.3, D1 |

## 5. `calculate` (Questions 1 and 2)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-15 | Operations, with `a` and `b` the first and second operand: `difference` = b - a (2 operands); `percent_change` = (b - a) / a x 100 (2); `ratio` = a / b (2); `percent_of` = a / b x 100 (2); `sum` = the total (2 to 10). Any other name raises `UNKNOWN_OPERATION` | FR-6.4 |
| BR-U2-16 | Operands arrive as text and are parsed with `Decimal` after removing `,`, `$`, and spaces; `NaN`, `Infinity`, and anything else that is not a finite number raises `BAD_OPERANDS`. `operands` and `operand_sources` must have the same length. Arithmetic uses a local `decimal` context with 28 significant digits. A zero divisor (`a` in `percent_change`, `b` in `ratio` and `percent_of`) raises `DIVISION_BY_ZERO`. No text is ever evaluated as code | FR-6.4, NFR-3.6 |
| BR-U2-17 | Each operand must match its source in the evidence: a figure ID whose `value` equals the operand; a calculation ID whose `result` equals the operand; or an evidence ID of a passage whose text, with commas removed, contains the operand's digits as written. Else `UNSUPPORTED_OPERAND` naming the operand | Question 2, US-6.2 AC4 |
| BR-U2-18 | The result is kept exact (US-6.2 AC2). `based_on_quoted` is true if any source is a passage, or a calculation that is itself based on a quoted figure. `fiscal_year` is the common year of the sources, or `None` | FR-6.5, US-6.2 AC3 |
| BR-U2-19 | The formula is written in words and numbers, for example `percent_change = (FY2025 Revenue 414530000000 - FY2024 Revenue 391035000000) / FY2024 Revenue 391035000000 x 100`. The calculation ID is the next `CALC-nnn` of the evidence record | FR-6.4, US-6.2 AC1 |

## 6. Tool Output Format (Question 3)

| ID | Rule |
| --- | --- |
| BR-U2-20 | Passage block: `[{evidence_id}] FY{year}, {section} ({title})` on the first line, then the text, then a blank line |
| BR-U2-21 | Figure block: `[{figure_id}] {label}, FY{year} (period {start} to {end}), {value} {unit}, filed label "{filed_label}", from the FY{source year} report` |
| BR-U2-22 | Calculation block: `[{calculation_id}] {operation} = {result}` then `Formula: {formula}` and, if true, `Based on a quoted figure.` |

## 7. Answer Check: General (FR-8.1)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-23 | The check is plain code: no model call, no network | FR-8.1 |
| BR-U2-24 | An ID is valid only if it is in the `EvidenceRecord` of the conversation. Its kind comes from its pattern (evidence, figure, or calculation) | FR-8.4, FR-8.5 |
| BR-U2-25 | Each item is checked on its own; a failing item never removes another item. Every failure is a `CheckFailure(part, item_index, reason, text, topic)` with `part` one of `answer`, `figures`, `quotes`, `comparison`, `suggestions` | FR-8.6 |

## 8. Sentences (Questions 9 and 11)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-26 | Every sentence of `answer` and of each comparison cell must have at least one citation, and every citation must be valid (BR-U2-24). Else reason `no_valid_citation` | FR-7.1, FR-8.4 |
| BR-U2-27 | A sentence in a comparison cell for year Y may only cite items of year Y (a calculation with no single year may be cited in any cell). Else reason `wrong_year` | US-5.x AC4, AC5 |
| BR-U2-28 | Every number found in a sentence (BR-U2-34) must be supported by one of the items it cites (BR-U2-36). Else reason `unsupported_number` | FR-8.3 |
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
| BR-U2-33 | Display rule (`display_value`): USD values of at least 1 billion are shown as `$X.X billion`, of at least 1 million as `$X.X million`, otherwise with thousands separators and no decimals; `USD/shares` with two decimals (`$6.11`); calculation results of `percent_change` and `percent_of` with one decimal and `%`; `ratio` with two decimals. Rounding is half up. A negative value is shown with a leading `-` | FR-6.6, US-6.1 AC2 |
| BR-U2-34 | Number finding: a number is a run of digits with optional `,` thousands separators and an optional decimal part, with an optional `$` before it, and an optional `%`, `percent`, or scale word (`thousand`, `million`, `billion`, `trillion`) after it. Skipped: four-digit numbers from 1990 to 2100 that stand alone or follow `FY`; numbers right after `Item` or `Note`; numbers inside an ID *Refined during Code Generation: `10-K` and `10-Q` are skipped as well.* | FR-8.3 |
| BR-U2-35 | `number_matches(shown, exact)`: let `d` be the decimals written in `shown` and `s` its scale (1, 10^3, 10^6, 10^9, 10^12). It matches when `exact / s` rounded half up to `d` decimals equals the shown number. A percent is compared with a percent calculation result; a currency or plain number with a figure value or a non-percent result *Refined during Code Generation: numbers are compared by absolute value, so "fell 2.0%" matches -2.0.* | FR-6.6 |
| BR-U2-36 | A number in a sentence is supported if it matches (BR-U2-35) the value of a cited figure or the result or an operand of a cited calculation, or if its text appears word for word in a cited passage (a quoted figure) | FR-8.3, FR-6.5 |
| BR-U2-37 | A figure row passes when its `source_id` is a figure or calculation in the evidence; or, for a quoted figure, when `source_id` is a passage in the evidence and `quoted_text` (normalised) appears in it and contains a number. Else reason `unsupported_figure` | FR-8.3, US-6.1 AC5 |
| BR-U2-38 | The shown figure row is built by code: `label` from the agent, `fiscal_year`, `display_value` (BR-U2-33), and `unit` from the evidence, `formula` for calculations, `quoted=True` and `display_value = quoted_text` as written for quoted figures (D2), and `based_on_quoted` from the calculation *Refined during Code Generation: for `difference` and `sum` the unit comes from the first source figure; a multi-year calculation shows the latest source year.* | Question 8, D2 |

## 11. Building the Checked Answer (Questions 12 and 13)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U2-39 | Failed items are dropped. For each dropped sentence, quote, comparison sentence, or figure, one gap line is added from its topic (for a figure, its label) *Refined during Code Generation: `build_checked_answer(answer, result, evidence, limit_reached, attempt=1)` takes the evidence and the attempt number; `AnswerChecker(selection)` gets the selection in its constructor.* | FR-8.7, D4 |
| BR-U2-40 | Gap line: `No supported statement on {topic}.` where `topic` is stripped, cut to 80 characters at a word end, and has no final full stop. If the topic contains a digit, a quotation mark, or an ID, the line is `No supported statement on part of the question.` | Question 12, D4 |
| BR-U2-41 | Each `not_found` topic of the agent becomes a gap line by the same rule. Identical gap lines are shown once, in order of first appearance | FR-3.7, US-8.2 AC1 |
| BR-U2-42 | A comparison row whose cells are all empty after the check is dropped; its aspect gives one gap line. A cell for a selected year that is empty gets the gap line `No supported statement on {aspect} for FY{year}.` | FR-5.3, US-5.x AC4 |
| BR-U2-43 | If `scope` is `outside_reports` or `other_company`, every sentence, figure, quote, and comparison row is dropped without gap lines, and `notes` gets `The annual reports cannot answer this question.` or `The selection covers {ticker} only.` *Refined during Code Generation: `check()` returns no failures when `scope` is not `answered`, so there is no retry; the agent's `not_found` topics are still shown as gap lines.* | Question 13, US-9.1 |
| BR-U2-44 | If `scope` is `answered` and no answer sentence is left, `notes` gets `No supported answer was found in the selected reports.` | Question 13, US-8.2 AC5 |
| BR-U2-45 | If `limit_reached` is true, `notes` gets `The search limit of 10 steps was reached; the answer uses the evidence found so far.` | FR-3.5 |
| BR-U2-46 | Suggestions with a digit or a quotation mark are dropped silently (they are questions for the user, not statements) *Refined during Code Generation: dropped suggestions are logged as `RemovedItem` with reason `suggestion_with_claim` (not as a check failure).* | Question 13 |
| BR-U2-47 | Every dropped item becomes a `RemovedItem(part, text, reason, attempt)` for the run log; the removed text is never placed in the `CheckedAnswer` | FR-8.7, US-8.2 AC3 |
| BR-U2-48 | Shown sentences become `AnswerSentence` and shown quotes become `QuoteItem` with the `fiscal_year` of the cited passage | FR-5.2, US-5.x AC3 |
