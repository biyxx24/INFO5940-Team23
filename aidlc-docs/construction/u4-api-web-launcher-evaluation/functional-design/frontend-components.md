# Frontend Components: U4 Web Page

This document describes the page of ReportTrace (C12): its layout, its components with their inputs, state, and events, the interaction flows, the design of the Evidence Card, the Document Viewer, the assistant, and the comparison, every English text that the page shows, the ten page states, and what Streamlit 1.68.0 can and cannot do. Rules are named as in `business-rules.md`; schemas and the session state are defined in `domain-entities.md`; tests are listed in `business-logic-model.md` Section 11.

**What this document is and is not.** It is a design. No code of the page exists. The static file `aidlc-docs/construction/plans/u4-ui-prototype.html`, which Xihe Xu accepted as the design baseline (answer to Question 17), shows the intended look in plain HTML and CSS; it is not a Streamlit page and proves nothing about one. Every statement below about how Streamlit behaves in a browser is marked as not verified unless it says otherwise.

## 1. Layout

One header, then three areas: the Report Library in the sidebar (about 20% of the width), and in the main area the Document Viewer and the AI Research Assistant in the proportion 45 to 35 (BR-U4-71).

```text
+--------------------------------------------------------------------------------------------------------------------------+
| ReportTrace   AI-Powered Financial Research Workspace                                                                    |
| <Company> (<TKR>) | <labels of the ticked years> | Single-Year or Comparison | status chip                               |
+------------------------------+------------------------------------------------+------------------------------------------+
| REPORT LIBRARY (sidebar)     | DOCUMENT VIEWER                                | AI RESEARCH ASSISTANT       [Clear]      |
| [ Search name or ticker ]    | <Company> Form 10-K, <label> (ended <date>)    | Using: <TKR> | <labels> | <mode>         |
|                              | Text as stored in the library                  |                                          |
| v <Company A> (<TKR>)        | [<label>] [<label>*] [<label>]     year tabs   |                   <question>  (you)      |
|   [x] <label>      reading   | Section [<section> v] [Previous] [Next]        | (AI) based on <TKR> <labels>             |
|       ended <date>           | [Back]  [Open the filing on sec.gov]           |  v Research steps (n)                    |
|   [ ] <label>                | v Evidence [n]            (expander, open)     |     1 <description written by U3>        |
|       ended <date>           |   kind | company | year | section | ID         |  notes of the answer, in full            |
| > <Company B> (<TKR>)        |   passage text with the marked words           |  ANSWER                                  |
| > <Company C> (<TKR>)        |   what is marked, or why nothing is            |     sentence ... [1] [2]                 |
|                              |   [Show context] [source line] [sec.gov]       |  FIGURES                                 |
| --------------------------   | ------ document page (frame) ------------      |     label | FY | value | unit | [3]      |
| AI may search:               |   <section label>  <section title>             |  WHAT THE COMPANY SAYS                   |
| <TKR> <labels>               |   passage text as stored ...                   |     "quote" [4]                          |
| n of 3 years ticked          | | cited passage: teal line at its left         |  NOT FOUND IN THE REPORTS                |
|                              | | ... [marked words, row, or cell] ...         |     Nothing is missing.                  |
| [x]   the AI may search it   |   passage text as stored ...                   |  suggested questions                     |
| name  opens it in viewer     |   ...                                          | (the turns scroll in this box)           |
|                              |                                                | ------------------------------------     |
|                              |                                                | [ Ask about the selected reports ]       |
| (scrolls by itself)          | (the frame scrolls by itself)                  |                                          |
+------------------------------+------------------------------------------------+------------------------------------------+
```

Text alternative: a header band names the product, the selected company, the ticked years, the mode, and the state of the library. Under it, the left area lists the companies with their reports; each report has a tick box (the AI may search it) and a name that opens it in the viewer. The middle area shows the open report: a toolbar, the Evidence Card, and the document. The right area is the chat: the turns in a box that scrolls, and the input under it.

| Area | Streamlit | Width | Scrolling |
| --- | --- | --- | --- |
| Header | A container at the top of the main area; the product name also stands at the top of the sidebar | Full width of the main area | Does not scroll away while the areas scroll inside themselves |
| Report Library | `st.sidebar` (`tech-env.md`: selection in the sidebar) | The width of the sidebar; the user can drag it; about 20% at 1440 px | By itself; collapses with the control of Streamlit |
| Document Viewer | First of `st.columns([45, 35])` | 45 parts of 80 of the main area | The document scrolls inside its frame |
| AI Research Assistant | Second column | 35 parts of 80 | The turns scroll inside a container of fixed height; the input stays under it |

Targets: 1440x900 and 1920x1080. On a narrower window the user collapses the library and the two columns keep their proportion.

## 2. Component Tree

```text
Page                                   ui/app.py  main()
+- StyleBlock                          st.html, style only (ui/theme.py)
+- Header                              views.render_header
|  +- ProductName, Tagline
|  +- SelectionSummary                 company, years, mode
|  +- StatusChip                       st.popover with the facts of the health answer
+- ReportLibrary                       st.sidebar; views.render_library
|  +- LibrarySearch                    st.text_input
|  +- CompanyGroup (one per company)   st.expander
|  |  +- ReportRow (one per year)      st.checkbox, st.button, caption, reading mark
|  +- SelectionFooter                  "AI may search", count, legend
+- DocumentViewer                      column 1; views.render_viewer
|  +- ViewerToolbar
|  |  +- DocumentTitle, StoredTextNote
|  |  +- YearTabs                      st.radio, horizontal
|  |  +- SectionSelect, Previous, Next st.selectbox, st.button
|  |  +- Back                          st.button
|  |  +- FilingLink                    st.link_button
|  |  +- (priority 2) Find, Zoom, Fit, Enlarge
|  +- EvidenceCard                     st.expander, open; views.render_card
|  |  +- PassageCard | FigureCard | CalculationCard | MissingCard
|  |  +- ContextToggle                 st.toggle
|  |  +- SourceLine                    st.code
|  |  +- FilingLink                    st.link_button
|  +- DocumentFrame                    st.iframe
|     or TextViewer                    fallback, Streamlit elements
|     or ViewerPlaceholder             welcome, no document, error
+- Assistant                           column 2; views.render_assistant
   +- AssistantHeader                  "Using" line, ClearButton
   +- TurnList                         st.container with a height
   |  +- NoteRow                       selection changed, new conversation
   |  +- Turn
   |     +- UserMessage                st.chat_message("user")
   |     +- AssistantMessage           st.chat_message("assistant")
   |        +- SelectionLabel
   |        +- ResearchSteps           st.status while live, st.expander afterwards
   |        +- AnswerNotes
   |        +- AnswerPart "Answer"     sentences, CitationButtons
   |        +- AnswerPart "Figures"    FiguresTable, CitationButtons
   |        +- ComparisonTable         comparison mode only
   |        +- AnswerPart "What the company says"
   |        +- AnswerPart "Not found in the reports"
   |        +- Suggestions             st.button each
   |        or ErrorBox                st.error, when the turn failed
   +- QuestionInput                    st.chat_input
```

## 3. Components: Responsibilities, Props, State, Events

"Props" are the arguments of the drawing function. "State" names the keys of the session state (`domain-entities.md` Section 5) that the component reads (R) or changes (W). Every event is handled by a pure function of `ui/state.py`, followed by a new run of the page. `locked` is true while a question runs (BR-U4-85).

| Component | Responsibility | Props | State | Events | Rules |
| --- | --- | --- | --- | --- | --- |
| Header | Product name; what is selected; the state of the backend | `health`, `companies` | R: `selected_ticker`, `selected_years` | Open the status details | BR-U4-66, BR-U4-63, BR-U4-93 |
| StatusChip | "Library ready", "Library problem", or "Backend not reachable", with the facts or the problems | `health` | none | Retry (states 9 and 10) | BR-U4-12, BR-U4-92 |
| ReportLibrary | List every company and report of the library; choose what the AI may search; open a report | `companies`, `locked` | R, W: `selected_ticker`, `selected_years`, `active_document`, `library_query` | Search; tick or untick a year; click a report name | BR-U4-61, BR-U4-62, BR-U4-64, BR-U4-68 |
| ReportRow | One report: tick box, name button, end date, the mark "reading" when it is the Active Document | `company`, `year`, `ticked`, `reading`, `locked` | none | Tick; open | BR-U4-64, BR-U4-69 |
| SelectionFooter | "AI may search" with the ticked reports, or "nothing"; the count; the legend that tells a tick from a click on the name | selection | R | none | BR-U4-66, BR-U4-65 |
| ViewerToolbar | Name the document; switch the year; move by section; go back; link to the filing | `report` (`ReportResponse`), `companies`, `locked` | R, W: `active_document`, `viewer_target`, `viewer_history` | Year tab; section; Previous; Next; Back | BR-U4-42, BR-U4-70, BR-U4-41 |
| EvidenceCard | Show one source: what it is, where it is from, what is marked, the context, the source line, the link | `card` (`CardRef`), the `sources` of its turn, the answer of the evidence or figure endpoint | R, W: `card`, `card_context` | Show context; open an operand; open the source report; close | BR-U4-52, BR-U4-53, BR-U4-56, BR-U4-58, BR-U4-55, BR-U4-59 |
| DocumentFrame | Show the document page of the backend at the target | `url` from `BackendClient.document_url` | R: `active_document`, `viewer_target`, `viewer_counter`; W: `viewer_url` | none (the frame is read by the browser) | BR-U4-36, BR-U4-51 |
| TextViewer | The fallback: the cited passage and its neighbours as Streamlit elements | `report`, target, context | R | Section | BR-U4-98 |
| ViewerPlaceholder | The welcome steps; "no report is open"; an error of the report request | page state | none | none | BR-U4-91, BR-U4-94 |
| AssistantHeader | "Using" line; Clear Conversation | selection, `locked` | R, W: `turns`, `conversation_id` | Clear | BR-U4-66, BR-U4-30 |
| TurnList | Every turn and note in order | `turns` | R | none | BR-U4-67, BR-U4-82 |
| Turn | The question; the label of the selection of the answer; the steps; the notes; the four parts; or the error | `turn` (`Turn`), `index`, `locked` | none | Citation; suggestion | BR-U4-73, BR-U4-95, BR-U4-83 |
| ResearchSteps | The steps of one turn, live or stored | `steps`, `live`, `limit_reached` | none | Open or close | BR-U4-81, BR-U4-84, BR-U4-82 |
| FiguresTable | One row for each figure row; in comparison mode one row for each label with a column for each year | `figures`, `sources`, `years` | none | Citation | BR-U4-74, BR-U4-60, BR-U4-88 |
| ComparisonTable | One row for each aspect; one column for each ticked year; the status in words | `comparison`, `years`, `sources` | none | Citation | BR-U4-86, BR-U4-87 |
| CitationButton | Open the source of one citation with one click | `number`, `source` (`SourceItem`), `turn`, `quote`, `figure_row`, `show_year`, `locked` | W: `card`, `active_document`, `viewer_target`, `viewer_history`, `viewer_counter` | Click | BR-U4-75, BR-U4-76, BR-U4-68 |
| Suggestions | The suggested questions of the answer | `suggestions`, `locked` | W: `pending_question`, `busy` | Click sends the suggestion | BR-U4-78 |
| QuestionInput | Take a question of 1 to 1,000 characters; locked with the reason otherwise | `enabled`, `reason` | W: `pending_question`, `busy`, `message` | Submit | BR-U4-72, BR-U4-65, BR-U4-85 |

## 4. Interaction Flows

The steps on the backend side are in `business-logic-model.md` Sections 4 to 6. This section says what the user sees.

### 4.1 First Use

1. The page opens in state 1: the library lists the companies; the viewer shows three short steps; the input is locked with the hint to tick a year.
2. The user opens a company and ticks a fiscal year. The header and the "Using" line show the selection; the report opens in the viewer; the input unlocks (state 3).
3. The user asks. Every control is drawn disabled; the question appears; the steps appear one by one under "Working ..." (state 5).
4. The answer appears with its four parts and its citations; the controls work again (state 6).

### 4.2 From an Answer to the Source

1. The user clicks a citation.
2. The Evidence Card opens at the top of the viewer with the kind of the source, the company, the fiscal year, the section or label, the ID, and one sentence that says what is marked.
3. For a passage, the viewer shows the report of the passage at the passage, with a teal line at its left; the quoted words, or the row and the cell, are tinted (state 7).
4. "Show the passages before and after" adds the neighbours to the card.
5. "Open the original filing on sec.gov" opens the filing in a new tab.
6. Back returns the viewer to where it was. The chat did not move: the selection and the conversation are the same, and the user goes on asking.

### 4.3 Reading Without Asking

A click on the name of any report opens it in the viewer, also a report that is not ticked and also a report of another company. The year tabs switch between the reports of the company of the open document. The mark "reading" in the library shows which report is open. None of this changes what the AI may search.

### 4.4 Changing What the AI May Search

A tick changes the Selected Reports at once. The earlier turns stay; a note marks the change; each earlier answer keeps its label "Based on ...". The next question starts a new conversation. The viewer stays where it is.

### 4.5 Comparison

With two or three years ticked, the header shows "Comparison". The answer shows the figures by year and the comparison by year; every citation carries the label of its fiscal year; a click on a citation of the other year opens the report of that year.

## 5. Evidence Card Design

One card, in one open expander at the top of the viewer. The title of the expander is "Evidence" followed by the number of the citation and the kind. The text of a passage inside the card stands in a box of fixed height that scrolls, so a long passage does not push the document off the screen.

### 5.1 Passage Card (Also for a Quote and a Quoted Figure)

| Element | Content | From |
| --- | --- | --- |
| Kind | "Passage", or "Quoted from the report" for a quoted figure | `sources.items`, the figure row |
| Where | Company name; label of the fiscal year with the end date; section label and title | `EvidenceResponse` |
| ID | The evidence ID | `EvidenceResponse` |
| Text | The stored text of the passage, with the span tinted: the words of the quote, the row and the cell, or the characters of the value. Written as escaped text with marks | `EvidenceResponse.text`; `QuoteMark` or `FigureMark` |
| What is marked | One sentence of `business-rules.md` Section 7.1 | The level of the mark |
| Context | On request: "Passage before" and "Passage after", or the sentence that there is none | `EvidenceContextResponse` |
| Source line | One plain line in a code block: company, Form 10-K, fiscal year with end date, section, evidence ID, filing URL | `EvidenceResponse` |
| Link | "Open the original filing on sec.gov" | `filing_url` (BR-U4-41) |

### 5.2 Figure Card

| Element | Content | From |
| --- | --- | --- |
| Kind | "Filed figure" | `sources.items` |
| Label | The filed label; under it the name of the line item | `FigureResponse` |
| Fiscal year | The label of the year, or "fiscal year" and the number when the library has no report of that year | `FigureResponse` |
| Value as filed | `value_text` and the unit, as received | `FigureResponse` (BR-U4-60) |
| Period | Start and end date; the end date alone for a value at a date | `FigureResponse` |
| Source report | The label of the report that filed the value; when it is another year than the value, the sentence "Filed in the *label* report." | `FigureResponse` (BR-U4-56) |
| Place | "This value comes from the company's filed financial data. Its place in the report text was not located." With priority 2 and a located row: the sentence for a located row, and the viewer shows the row | BR-U4-50, BR-U4-49 |
| Actions | "Open the source report" (opens it in the viewer at its top); the link to the filing; the source line | |

### 5.3 Calculation Card

| Element | Content | From |
| --- | --- | --- |
| Kind | "Calculation"; with "based on a quoted figure" when the record says so | `CalculationSource` |
| Formula | The formula as U2 wrote it | `CalculationSource.formula`, or the `formula` of the figure row |
| Result | The `display_value` and the unit of the figure row that was clicked | The answer (BR-U4-60) |
| Inputs | One row for each operand: its value as recorded (`value_text`), its label and fiscal year, and a citation button that opens its own card | `CalculationSource.operands`, `sources.items` |
| Says | "Calculated by ReportTrace from the inputs below." or "The inputs of this calculation cannot be listed." | BR-U4-58 |

The page shows the formula and the values. It does not compute, check, or round anything.

### 5.4 Missing Card

"Evidence not found" with the ID, and the sentence "The library does not hold this source any more." No other element. The rest of the page goes on working (BR-U4-55).

## 6. Document Viewer Design

| Part | Design |
| --- | --- |
| Title | Company name, "Form 10-K", label of the fiscal year with "(ended *date*)" |
| Note | "Text as stored in the ReportTrace library. The layout of the original filing is not shown." Always visible, so that nobody takes the view for the original document (BR-U4-42) |
| Year tabs | One for each fiscal year of the company of the open document, newest first; the open one is selected. A switch changes only the document |
| Sections | A select box with every section in order ("label - title"); Previous and Next. A choice loads the document at the anchor of the section |
| Back | Enabled when the history is not empty |
| Filing link | "Open the original filing on sec.gov" |
| Document | A white reading page in a frame: serif type, a column of at most 820 px, section headings, each passage as a block with its evidence ID in small type. The target passage has a teal line at its left and a light tint; marked characters have the stronger tint |
| Target | The frame is loaded with the fragment of the passage, so the browser shows the passage without a script. A second click on the same citation loads it again (UT-P-14) |
| No page numbers | The stored reports have no pages. The viewer shows the section and the evidence ID as the place, never a page (BR-U4-4) |
| Priority 2 | Find in the document; text size; fit to width; enlarge the viewer (Section 10 of the plan, Question 16) |

The viewer is a reader for stored text. It is not a PDF viewer and has no PDF mode.

## 7. Assistant and Comparison Design

### 7.1 A Turn

1. The question, in a message of the user.
2. The answer, in a message of the assistant, in this order:
   - "Based on *company* (*ticker*), *years*", from the selection of the answer line (BR-U4-67).
   - "Research steps (*n*)": closed after the answer; each step with its number and the description of U3; a marker for a tool error, a second attempt, and a reached limit (BR-U4-84).
   - The notes of the answer, each as one line, in full (BR-U4-77).
   - **Answer**: each sentence as text, and under it one small button for each citation.
   - **Figures**: the table of Section 7.2.
   - In comparison mode, **Comparison by year**: the table of Section 7.3.
   - **What the company says**: each quote in quotation marks with its citation button; in comparison mode the label of the fiscal year stands before the quote.
   - **Not found in the reports**: each gap as one line, or "Nothing is missing."
   - "You could ask:" with one button for each suggestion of the answer.
3. For a turn that failed: an error box with the message and "Steps completed before the error" with the steps. No part of an answer (BR-U4-95).

A citation button shows the number of the citation in the turn. In comparison mode it also shows the label of the fiscal year of its source. Its help text names the kind: "Passage", "Quoted from the report", "Filed figure", or "Calculation", with the year and the section or label.

### 7.2 Figures Table

| Column | Content |
| --- | --- |
| Figure | `label` |
| Fiscal year | The label of `fiscal_year` |
| Value | `display_value`, character for character |
| Unit | `unit` |
| Source | The citation button of `source_id` |
| Note | "quoted from the report" when `quoted`; "based on a quoted figure" when `based_on_quoted`; the `formula` when there is one; "from the *label* report" when `source_report` is another year than `fiscal_year` |

In comparison mode, rows with the same `label` and `unit` share one row: the columns are the ticked years, each cell holds the value and its citation, and an empty cell says "Not in this answer". Rows are merged only when label and unit are equal; nothing is computed between the columns (BR-U4-88).

### 7.3 Comparison Table

| Column | Content |
| --- | --- |
| Aspect | `aspect` |
| One column for each ticked year, ascending | The sentences of `cells` for that year, each with its citation buttons, which show the year; "Nothing found for this year." when the cell is empty |
| Status | `changed` is shown as "Changed", `same` as "Same", `only_some_years` as "Only in some years", `incomplete` as "Incomplete"; another value is shown as it is |

### 7.4 Answers That the Reports Cannot Give

For the scope `outside_reports` the turn carries the small label "Outside the selected reports"; for `other_company`, "About another company". Under it the page shows what the answer holds: its notes, its gap list, and its suggestions. The four headings are still drawn, and the parts without content say so. The page writes no explanation of its own (BR-U4-78).

## 8. English Texts of the Page

Every fixed text lives in `ui/texts.py` (BR-U4-79). Words in braces are filled in from data of the backend. Text that comes from the backend (company names, labels, section titles, step descriptions, answers, error messages) is shown as it arrives and is not listed here.

### 8.1 Header and Status

| Key | Text |
| --- | --- |
| `APP_NAME` | ReportTrace |
| `TAGLINE` | AI-Powered Financial Research Workspace |
| `MODE_SINGLE` | Single-Year |
| `MODE_COMPARISON` | Comparison |
| `MODE_NONE` | No report selected |
| `STATUS_READY` | Library ready |
| `STATUS_PROBLEM` | Library problem |
| `STATUS_DOWN` | Backend not reachable |
| `STATUS_FACTS` | Companies: {companies}. Reports: {reports}. Library built: {built}. |
| `STATUS_QUESTIONS_OFF` | Questions are not accepted until the problem is solved. |
| `RETRY` | Retry |

### 8.2 Report Library

| Key | Text |
| --- | --- |
| `LIBRARY_TITLE` | Report Library |
| `LIBRARY_SEARCH` | Search name or ticker |
| `LIBRARY_NO_MATCH` | No company matches this search. |
| `LIBRARY_EMPTY` | The library holds no report. |
| `REPORT_ENDED` | ended {date} |
| `REPORT_READING` | reading |
| `REPORT_TICK_HELP` | Let the AI search this report |
| `REPORT_OPEN_HELP` | Open this report in the viewer |
| `MAY_SEARCH` | AI may search: |
| `MAY_SEARCH_NOTHING` | nothing - tick at least one fiscal year |
| `TICKED_COUNT` | {count} of 3 years ticked |
| `LEGEND` | A tick lets the AI search a report. A click on its name opens it in the viewer. |
| `MAX_YEARS` | You can select at most 3 fiscal years. Untick one first. |
| `MONTHS` | Jan, Feb, Mar, Apr, May, Jun, Jul, Aug, Sep, Oct, Nov, Dec |

### 8.3 Document Viewer

| Key | Text |
| --- | --- |
| `VIEWER_TITLE` | Document Viewer |
| `FORM_NAME` | Form 10-K |
| `VIEWER_STORED` | Text as stored in the ReportTrace library. The layout of the original filing is not shown. |
| `SECTION` | Section |
| `PREVIOUS` | Previous |
| `NEXT` | Next |
| `BACK` | Back |
| `OPEN_SEC` | Open the original filing on sec.gov |
| `WELCOME_TITLE` | Start here |
| `WELCOME_1` | 1. Open a company in the Report Library. |
| `WELCOME_2` | 2. Tick the fiscal years that the AI may search (1 to 3). |
| `WELCOME_3` | 3. Ask a question. Click a citation to see its source here. |
| `NO_DOCUMENT` | No report is open. Click the name of a report in the Report Library. |
| `FISCAL_YEAR_GENERAL` | fiscal year {year} |

### 8.4 Evidence Card

| Key | Text |
| --- | --- |
| `CARD_TITLE` | Evidence |
| `KIND_PASSAGE` | Passage |
| `KIND_QUOTED_FIGURE` | Quoted from the report |
| `KIND_FIGURE` | Filed figure |
| `KIND_CALCULATION` | Calculation |
| `MARK_WHOLE` | The cited passage is shown as a whole. The answer names no exact words. |
| `MARK_QUOTE` | The highlighted words are the quote. |
| `MARK_QUOTE_MISSING` | The quoted words could not be marked in this passage. The passage is shown as a whole. |
| `MARK_CELL` | The row and the fiscal-year column are confirmed by the table heading. |
| `MARK_ROW` | The row and the fiscal-year column are confirmed. The value stands more than once in the row. |
| `MARK_VALUE` | The value is marked where the passage writes it. The row and the column are not confirmed. |
| `MARK_VALUE_MISSING` | The value could not be marked. The passage is shown as a whole. |
| `FIGURE_NOT_LOCATED` | This value comes from the company's filed financial data. Its place in the report text was not located. |
| `FIGURE_LOCATED` | This row of the report matches the filed value: label, fiscal year, scale, and amount agree. |
| `FIGURE_PLACES` | {count} rows of this report match; the first is shown. |
| `FIGURE_FILED_IN` | Filed in the {label} report. |
| `FIELD_LABEL` | Filed label |
| `FIELD_LINE_ITEM` | Line item |
| `FIELD_YEAR` | Fiscal year |
| `FIELD_VALUE` | Value as filed |
| `FIELD_PERIOD` | Period |
| `FIELD_SOURCE_REPORT` | Source report |
| `OPEN_SOURCE_REPORT` | Open the source report |
| `CALC_SAYS` | Calculated by ReportTrace from the inputs below. |
| `CALC_NO_INPUTS` | The inputs of this calculation cannot be listed. |
| `CALC_FORMULA` | Formula |
| `CALC_RESULT` | Result |
| `CALC_INPUTS` | Inputs |
| `CALC_BASED_ON_QUOTED` | based on a quoted figure |
| `SHOW_CONTEXT` | Show the passages before and after |
| `CONTEXT_BEFORE` | Passage before |
| `CONTEXT_AFTER` | Passage after |
| `CONTEXT_FIRST` | This is the first passage of the section. |
| `CONTEXT_LAST` | This is the last passage of the section. |
| `SOURCE_LINE` | Source details |
| `EVIDENCE_NOT_FOUND` | Evidence not found |
| `EVIDENCE_GONE` | The library does not hold this source any more. |
| `CLOSE_CARD` | Close |

### 8.5 Assistant

| Key | Text |
| --- | --- |
| `ASSISTANT_TITLE` | AI Research Assistant |
| `USING` | Using: {company} ({ticker}) - {years} - {mode} |
| `USING_NONE` | Using: no report selected |
| `CLEAR` | Clear Conversation |
| `WELCOME_CHAT` | Ask a question about the selected reports. Every statement in an answer links to its source. |
| `INPUT_PLACEHOLDER` | Ask about the selected reports |
| `INPUT_NO_YEAR` | Tick at least one fiscal year to ask a question. |
| `INPUT_BUSY` | ReportTrace is working on your question. |
| `INPUT_NOT_READY` | Questions are not available until the library problem is solved. |
| `QUESTION_EMPTY` | Type a question first. |
| `QUESTION_TOO_LONG` | A question can have at most 1,000 characters. |
| `WORKING` | Working ... |
| `STEPS_TITLE` | Research steps ({count}) |
| `STEP_TOOL_ERROR` | Tool error |
| `STEP_SECOND_ATTEMPT` | Second attempt |
| `STEP_LIMIT` | Search limit reached |
| `BASED_ON` | Based on {company} ({ticker}), {years} |
| `PART_ANSWER` | Answer |
| `PART_FIGURES` | Figures |
| `PART_QUOTES` | What the company says |
| `PART_GAPS` | Not found in the reports |
| `EMPTY_ANSWER` | No statement in this answer. |
| `EMPTY_FIGURES` | No figures in this answer. |
| `EMPTY_QUOTES` | No quotes in this answer. |
| `EMPTY_GAPS` | Nothing is missing. |
| `COL_FIGURE`, `COL_YEAR`, `COL_VALUE`, `COL_UNIT`, `COL_SOURCE`, `COL_NOTE` | Figure, Fiscal year, Value, Unit, Source, Note |
| `NOTE_QUOTED` | quoted from the report |
| `NOTE_BASED_ON_QUOTED` | based on a quoted figure |
| `NOTE_FROM_REPORT` | from the {label} report |
| `CELL_NOT_IN_ANSWER` | Not in this answer |
| `COMPARISON_TITLE` | Comparison by year |
| `COL_ASPECT`, `COL_STATUS` | Aspect, Status |
| `STATUS_CHANGED`, `STATUS_SAME`, `STATUS_SOME`, `STATUS_INCOMPLETE` | Changed, Same, Only in some years, Incomplete |
| `CELL_NOTHING` | Nothing found for this year. |
| `SCOPE_OUTSIDE` | Outside the selected reports |
| `SCOPE_OTHER_COMPANY` | About another company |
| `SUGGESTIONS` | You could ask: |
| `CITE_HELP` | {kind}, {year}, {where} |
| `NOTE_SELECTION_CHANGED` | The selection changed to {company} ({ticker}), {years}. The next answer starts a new conversation and does not use the earlier turns. |
| `NOTE_SELECTION_EMPTY` | No report is selected now. Tick at least one fiscal year to go on. |
| `NOTE_NEW_CONVERSATION` | The backend started a new conversation. Earlier turns are not used for the next answers. |

### 8.6 Errors

| Key | Text |
| --- | --- |
| `ERROR_TITLE` | ReportTrace could not answer this question. |
| `ERROR_STEPS` | Steps completed before the error: |
| `BACKEND_DOWN` | The ReportTrace backend cannot be reached. Start it with "uv run reporttrace", then click Retry. |
| `BAD_RESPONSE` | The backend sent an answer that ReportTrace cannot read. |
| `STREAM_BROKEN` | The connection to the backend was lost before the answer arrived. No answer is shown. |
| `LIBRARY_PROBLEM` | The report library is not ready. |
| `REQUEST_FAILED` | This could not be loaded: {message} |
| `STOPPED` | You stopped this question. No answer is shown. (priority 2) |

The messages of the backend that the page passes on are fixed English sentences too (`business-rules.md` Sections 2.1 and 3.1).

## 9. The Ten Page States

One pure function, `page_state`, names the state from the health answer and the session state (BR-U4-91). A page can meet several conditions at once (for example an answer with citations, in comparison mode, with a card open). The function returns the first state that applies, in the order of the column "Order". The areas are always drawn from the session state itself, so the order hides nothing: it only names the situation.

| # | State | Order | Condition | Report Library | Document Viewer | Assistant | Input |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 9 | Backend unavailable | 1 | The health request failed | The companies of the last successful request, drawn disabled; or the message | The message `BACKEND_DOWN` and Retry | The turns already on the page stay | Locked |
| 10 | API or library error | 2 | The health answer has a problem; or the newest turn ended with an error | Listed when the library can be read; the status chip names the problem | The open document when the library can be read; otherwise the message with the way to recover | The error box of the turn, or the message of the problem; never an unchecked answer | Locked while questions are not accepted; open after an error of one question |
| 5 | Agent processing | 3 | `busy` | Every control disabled | Reading inside the frame still works | The question and the steps as they arrive under "Working ..."; no percentage | Locked: `INPUT_BUSY` |
| 8 | No evidence found | 4 | The open card got "not found"; or the newest answer has no sentence, figure, or quote, or its scope is outside the reports | Unchanged | The Missing Card; the document does not move | The notes, the gap list, and the suggestions of the answer; nothing invented | Open |
| 7 | Evidence highlighting | 5 | A card is open | The report of the source is marked "reading" | The card, and for a passage the document at the marked place | Unchanged | Open when a year is ticked |
| 1 | Initial / Welcome | 6 | No year ticked, no turn, no document | Companies listed, none open | The three welcome steps | `WELCOME_CHAT` | Locked: `INPUT_NO_YEAR` |
| 2 | No report selected | 7 | No year ticked | "AI may search: nothing" | Unchanged | The earlier turns stay | Locked: `INPUT_NO_YEAR` |
| 6 | Answer with citations | 8 | The newest turn has an answer | Unlocked | Unchanged until a citation is clicked | The four parts, the citations, the notes, the suggestions | Open |
| 4 | Multi-year comparison | 9 | Two or three years ticked | Two or three ticks | The year tabs switch between the reports | "Comparison" in the header and in the "Using" line | Open |
| 3 | Single-year research | 10 | One year ticked | One tick | A document can be open | "Single-Year" | Open |

Tests: UT-P-12 checks the function for every state; the page tests check what each state shows (PT-05, PT-06, PT-07, PT-23, PT-10, PT-26, PT-15, PT-36, PT-48, PT-49).

## 10. Loading, Empty, Error, and Fallback States

| Component | Loading | Empty | Error | Fallback |
| --- | --- | --- | --- | --- |
| Header | - | `MODE_NONE` when nothing is ticked | `STATUS_PROBLEM` or `STATUS_DOWN` with the details | - |
| Report Library | The spinner of Streamlit during the first request | `LIBRARY_EMPTY`; `LIBRARY_NO_MATCH` for a search without a match | The message of the backend; Retry | The list of the last successful request, disabled |
| Viewer toolbar | - | Hidden while no document is open | `REQUEST_FAILED` with the message of the backend | - |
| Document frame | The browser shows the frame as it loads | `NO_DOCUMENT`, or the welcome steps in state 1 | The frame shows the error of the backend as it answers it; the card is not affected | Viewer mode `text`: the passage and its neighbours as Streamlit elements (BR-U4-98) |
| Evidence Card | The spinner of Streamlit while the evidence or figure request runs | Not drawn while no card is open | The Missing Card for "not found"; `REQUEST_FAILED` for another error | The passage with its highlight is always part of the card (BR-U4-52) |
| Card: marks | - | `MARK_WHOLE` | `MARK_QUOTE_MISSING`, `MARK_VALUE_MISSING` | The lower level of `business-rules.md` Section 7.1 |
| Card: calculation | - | - | `CALC_NO_INPUTS` | The formula of the figure row |
| Card: context | The spinner | `CONTEXT_FIRST`, `CONTEXT_LAST` | `REQUEST_FAILED` | The card without the context |
| Research steps | "Working ..." with the steps so far | "Research steps (0)" | The steps so far stay with the error box | The steps of the final line (BR-U4-83) |
| Answer parts | - | `EMPTY_ANSWER`, `EMPTY_FIGURES`, `EMPTY_QUOTES`, `EMPTY_GAPS` | The error box instead of the parts | - |
| Comparison table | - | `CELL_NOTHING` in a cell; the table is not drawn when the answer has no comparison rows | - | - |
| Suggestions | - | Not drawn | - | - |
| Input | `INPUT_BUSY` | `INPUT_NO_YEAR` | `INPUT_NOT_READY`; `QUESTION_EMPTY`; `QUESTION_TOO_LONG` | - |
| Whole page | - | State 1 | State 9; state 10 | The turns on the page stay through every error |

## 11. Streamlit Feasibility

"Exists" means: the element and the named parameters were read from the installed package (Streamlit 1.68.0) on 2026-12-16. It does not mean that the behaviour was seen in a browser. Nothing in this table was run as a page.

| Need of the design | Streamlit | Exists | Open point | If it does not hold |
| --- | --- | --- | --- | --- |
| Library in the sidebar; collapse | `st.sidebar`; its own collapse control | Yes | The width is set by Streamlit and by the user, so "20%" is approximate | Accept the width of Streamlit |
| One header above everything | A container at the top of the main area, and the product name at the top of the sidebar | Yes | A native sidebar runs over the full height, so the band is made of two parts that line up; it is not one element across the full width | Accept; the sidebar cannot be moved under a header without leaving `tech-env.md` |
| Two columns 45 to 35 | `st.columns([45, 35])` | Yes | - | - |
| Each area scrolls by itself | The sidebar scrolls; the frame scrolls; `st.container(height=...)` for the turns | Yes (`height` exists) | The heights are fixed numbers of pixels, tuned for the two target sizes; on another size the page itself may also scroll | Two presets of heights |
| The input under the turns in the right column | `st.chat_input` inside the column, under the container | Yes | In a column the input is not pinned to the bottom of the window; it stands where it is drawn, which is what the design wants | - |
| Messages of user and assistant | `st.chat_message` | Yes | Both are aligned left; a user message at the right, as in the sketch, would need a style rule on the inner markup of Streamlit | Keep both left; they differ by avatar and label |
| Live steps | `st.status`; the page writes into it while it reads the stream | Yes | Seen only in a browser (MV-3) | The steps appear with the answer (BR-U4-83) |
| Lock every control during a question | `disabled` on every control | Yes | - | - |
| Citations | `st.button` with a key for each; small buttons in a horizontal container under the sentence | Yes (`horizontal` exists) | A button cannot stand inside a line of text; it stands under it | - |
| Figures and comparison tables with buttons in cells | Rows built from `st.columns` | Yes | `st.table` cannot hold a button, so the table is built from rows; long labels wrap | Values in `st.table` and the citations in a row under it |
| Evidence Card | `st.expander(expanded=True)` | Yes | - | - |
| Highlight inside the card | `st.html` with escaped text and `mark` elements | Yes | `st.html` cleans its input; that a `mark` element survives was not seen in a browser (MV-7) | Three text blocks: before, marked, after |
| The document in a frame | `st.iframe(src, height=...)` with the address of the backend | Yes | Loading from the other port, the jump to the fragment, and the second jump need a browser (MV-2) | Viewer mode `text` |
| Copy | `st.code`, which Streamlit shows with a copy control | Yes | Seen only in a browser | The line can still be selected by hand |
| Link to sec.gov in a new tab | `st.link_button` | Yes | - | - |
| Year tabs | `st.radio(horizontal=True)` | Yes | `st.tabs` is not used, because it would draw one viewer for each tab | - |
| Status details | `st.popover` | Yes | - | An expander |
| Text shown as text | `st.text`, or `st.markdown` after escaping | Yes | Streamlit reads a pair of dollar signs as a formula, so every dollar sign is escaped (PT-54) | `st.text` everywhere |
| Theme | Start options of Streamlit and one style block through `st.html` | Yes | A style rule that names inner markup of Streamlit can break with another version; the design uses such rules only for looks, never for function | Drop the rule |
| Page tests | `streamlit.testing.v1.AppTest` | Yes | `AppTest` has no accessor for a frame, so the page keeps the address of the frame in the session state (`viewer_url`) and the tests read it there | - |
| Stop (priority 2) | `st.chat_input(submit_mode=...)` has a stop mode; or an enabled Stop button | Yes | How a stopped run closes the stream needs a browser | Leave the feature out |
| No JavaScript | Nothing in this design writes a script; `st.html` is used with styles and marked text only | Yes | - | - |
| No PDF | `st.pdf` exists in Streamlit and is never called (UT-A-61) | - | - | - |

Streamlit limits that the design accepts and does not work around: the page runs again after every use of a control; a control cannot be used while a question streams; the user cannot drag the border between the two columns; the frame cannot tell the page where the reader scrolled, so the toolbar shows the section that was chosen, not the section that is on screen.

## 12. Comparison With the Hand-Drawn Sketch

Xihe Xu sent a photo of the hand-drawn sketch on 2026-12-16T03:51:38Z, after the answer to Question 17 had accepted the wireframe and the HTML prototype as the baseline. The table compares what the photo shows, as it was read, with this design. The photo is not stored in the repository by the AI.

| In the sketch | In this design | Result |
| --- | --- | --- |
| A box at the top with the words "ReportTrace" | The header with the product name (Section 1) | Same. Read as the header; if a separate start screen was meant, state 1 (Welcome) is the nearest element |
| Three columns under it | Library, viewer, assistant (Section 1) | Same |
| Left column: a narrow list of rows; one row reads "10-K" | The Report Library: one row for each report, named with "Form 10-K" in the viewer and by its fiscal year in the list | Same. The rows are grouped by company, which the sketch does not show |
| Middle column: a large box | The Document Viewer | Same place and size |
| The words in the middle box, in Chinese, name a PDF original text with an interactive view | The viewer shows the stored report text (option C1) and no PDF | **Differs from the label of the sketch.** Decision DD-1 of 2026-12-16T03:22:00Z removed every PDF feature, and the message with the sketch holds no instruction to bring it back. DD-1 is kept. The interactive part of the box is designed: one click on a citation opens the report at the cited place and marks it. To be confirmed by Xihe Xu at the approval |
| Small marks above the middle box, read as a magnifier, a minus, and a plus | Find in the document and text size, in the toolbar of the viewer | Same place. Priority 2 by the answer to Question 16 |
| Right column: two speech bubbles, one with a small circle at its left, one with a question mark and a circle at its right | The chat: answer and question with their avatars | Same content. In Streamlit both messages stand at the left; a question at the right is a style point that is not promised (Section 11) |
| Right column: a wide box at the bottom | The input under the turns | Same |
| The word "tool" under the drawing, and one more line that the edge of the photo cuts off | - | Not used: the AI cannot read the line with certainty and does not guess what it means |

No part of the layout had to change after the sketch arrived. The sketch was compared with the design documents and with the static prototype. It was not compared with a built page, because none exists.

## 13. Visual Design

The values are those of the plan (Section 5.6) and of the prototype.

| Token | Value | Use |
| --- | --- | --- |
| Background | `#F4F6F9` | The page behind the areas |
| Surface | `#FFFFFF` | Areas, cards, the paper of the document |
| Border | `#E1E6EE`, 1 px | Every separation |
| Navy | `#0B2545` | Header, product name, titles, the primary button |
| Teal | `#0F766E` | Citations, the Evidence Card, links, the line at the target passage |
| Teal tint | `#D7F2EE` | The target passage and the marked words, row, and cell |
| Text | `#1B2430`; muted `#5B6778` | Body; labels |
| States | error `#B42318`, warning `#B54708`, ready `#067647` | Status chip, error box, tool-error step |
| Interface type | The system font of the laptop | No font is loaded from the network |
| Document type | A serif at 15 px, line height 1.6, column of at most 820 px | The reading page |
| Numbers | Right-aligned in tables, with tabular digits | Figures and comparison |
| Shape | Corners of 6 px; spacing in steps of 4 px; dense rows | A research tool, not a landing page |

The marks never depend on colour alone: the target passage has a line at its left, and the card says in words what is marked. The tint on the text was chosen dark enough to read on white; contrast is checked by eye in the run verification, not claimed here.

## 14. Change DD-2 of 2026-12-16: Research Workspace Layout

**Decision.** Xihe Xu, acting owner of U4, approved this design on 2026-12-16T04:38:55Z and, in the same message, changed the layout of the page (decision DD-2). The hand-drawn sketch is withdrawn as a basis of design and of acceptance. The fixed layout of 20% / 45% / 35% is dropped. The page follows the research workspace of the reference prototype `aidlc-docs/construction/plans/u4-workspace-preview.html`, which Xihe Xu placed in the repository. That file is a design reference only: the product is built with Streamlit, real data of the backend, and real interaction, and never embeds the static file.

**What this section replaces.** Section 1 (layout), the order of the two main areas in Section 2, the rows of Section 11 that name the header and the two columns, Section 12 (the sketch), and Section 13 (visual design). Their text is kept above as the record of the earlier decisions. Everything else of this document holds as written: the components and their state, the flows, the cards, the viewer, the texts, the ten states, and the fallback.

### 14.1 Layout

A compact top bar, then three areas: the Report Library in the native sidebar of Streamlit, which the user can collapse; in the main area the AI Research Assistant at the left (about 55%) and the Document Viewer at the right (about 45%) (BR-U4-71 as revised).

```text
+-----------------------------------------------------------------------------------------------------------------------------+
| [mark] ReportTrace  [Report library]  <Company> <TKR>  <label> <label>  Single-Year or Comparison       [status]            |
+---------------------------+----------------------------------------------------+--------------------------------------------+
| REPORT LIBRARY            | AI RESEARCH ASSISTANT                    [Clear]   | DOCUMENT VIEWER                            |
| (native sidebar; it can   | Using: <Company> (<TKR>) - <labels> - <mode>       | <Company> - Form 10-K - <label>            |
|  be collapsed)            |                                                    | ended <date>     [filing on sec.gov]       |
| [ Search name or ticker ] | (you) <question>                                   | Text as stored in the library              |
|                           | (AI)  Based on <Company> (<TKR>), <labels>         | (o) <label> ( ) <label>   fiscal years     |
| v <Company A> <TKR>       |   > Research steps (n)            (expander)       | Section [<section> v] [Prev] [Next]        |
|   [x] <label>   reading   |   notes of the answer, in full                     | [Back to previous evidence]                |
|       ended <date>        |   ANSWER                                           | v Evidence [n] - <kind>  (expander)        |
|   [ ] <label>             |     sentence ...                       [1] [2]     |   company | year | section | ID            |
|       ended <date>        |   FIGURES                                          |   passage text with marked words           |
| > <Company B> <TKR>       |     figure | FY | value | unit | [3] | note        |   what is marked, or why nothing is        |
| > <Company C> <TKR>       |   COMPARISON BY YEAR   (two or three years)        |   [context] [source line] [sec.gov]        |
| ----------------------    |     aspect | <label> | <label> | status            | ---- document page (frame) ----------      |
| AI may search:            |   WHAT THE COMPANY SAYS                            |   <section label>  <section title>         |
| <TKR> <labels>            |     "quote"                               [4]      |   passage text as stored ...               |
| n of 3 years ticked       |   NOT FOUND IN THE REPORTS                         | | cited passage: teal line at left         |
|                           |     Nothing is missing.                            | | ... [marked words, row, cell] ...        |
| [x]  the AI may search    |   You could ask:  [suggestion] [suggestion]        |   passage text as stored ...               |
| name opens it at right    | (the turns scroll in this box)                     |                                            |
|                           | ------------------------------------------------   |                                            |
| (scrolls by itself)       | [ Ask about the selected reports            ]      | (the frame scrolls by itself)              |
+---------------------------+----------------------------------------------------+--------------------------------------------+
```

Text alternative: a thin bar at the top shows the product mark and name, a control that opens and closes the Report Library, the selected company with its ticker, the ticked fiscal years, the mode, and the state of the backend and the library. The sidebar lists the companies with their reports; each report has a tick box (the AI may search it) and a name that opens it in the viewer. The left area of the main part is the chat: the turns in a box that scrolls, and the input under it. The right area shows the open report: its name, the link to the filing, the fiscal years, the section list, the Evidence Card, and the document.

| Area | Streamlit | Width | Scrolling |
| --- | --- | --- | --- |
| Top bar | One row of `st.columns` at the top of the main area, with a border under it | The width of the main area | It is short and does not scroll away while the areas scroll inside themselves |
| Report Library | `st.sidebar` (`tech-env.md`: selection in the sidebar) | The width of the sidebar; the user can drag and collapse it | By itself |
| AI Research Assistant | First of `st.columns([55, 45])` | About 55% of the main area | The turns scroll inside a container of fixed height; the input stays under it |
| Document Viewer | Second column | About 45% of the main area | The document scrolls inside its frame |

Targets: 1440x900, 1920x1080, and a usual laptop screen. With the library collapsed the two areas take the whole width.

### 14.2 The Top Bar

| Element | Content | Streamlit |
| --- | --- | --- |
| Brand | A small mark drawn as an inline SVG, and the name "ReportTrace" | `st.html` with style and markup only, no script |
| Library entry | The control "Report library": it opens the sidebar when it is closed and closes it when it is open | `st.button`; the page gives the wanted state to `st.set_page_config(initial_sidebar_state=...)`. The native control of the sidebar keeps working beside it |
| Scope | The name of the selected company, its ticker as a chip, one chip for each ticked fiscal year (the label of the company), and the mode "Single-Year" or "Comparison"; "No report selected" when nothing is ticked | `st.html` with escaped text |
| Status | "Library ready", "Library problem", or "Backend not reachable", with the details and Retry | `st.popover` |

The top bar replaces the header of Section 3; its inputs, its state, and its rules (BR-U4-66, BR-U4-63, BR-U4-93) are the same. The tagline "AI-Powered Financial Research Workspace" stands in the title of the browser tab and at the top of the sidebar, so that the bar stays thin.

### 14.3 Components

The component tree of Section 2 holds with these changes: `Header` is the top bar with the new child `LibraryToggle`; in the main area `Assistant` is drawn first (left) and `DocumentViewer` second (right). No component is removed. The contents that the owner listed for each area map to existing components:

| Area | Content named by the owner | Component of Section 2 or 3 |
| --- | --- | --- |
| Report Library | Search; name and ticker; fiscal years with the end date; tick boxes for up to three years; what the AI may search; the mark of the report being read | `LibrarySearch`, `CompanyGroup`, `ReportRow`, `SelectionFooter` |
| Assistant | History; question; answer; live steps in an area that opens and closes; the four parts; figures table; comparison table; quotes; gaps; citation buttons; suggestions; input; Clear | `TurnList`, `Turn`, `ResearchSteps`, `FiguresTable`, `ComparisonTable`, `CitationButton`, `Suggestions`, `QuestionInput`, `AssistantHeader` |
| Document Viewer | Company, fiscal year, form; link to the filing; switch of the fiscal year; section list; Evidence Card; text; highlight; Previous and Next; back to the evidence before | `ViewerToolbar`, `EvidenceCard`, `DocumentFrame` or `TextViewer` |

### 14.4 Visual Design

The look follows the reference prototype: a light page, white panels, dark blue text, blue for controls, teal for evidence and sources, and a light yellow mark for the cited characters.

| Role | Value |
| --- | --- |
| Page background | `#f3f6fa` |
| Panel background | `#ffffff`, border `#dbe2eb`, corner radius 10 to 14 px |
| Main text | `#13243d`; secondary text `#51647a` |
| Controls and citations | `#2a54bb` on `#edf3ff` |
| Evidence and sources | `#066854` on `#edf9f4`, border `#b5e4d2`; the cited row `#e2f6ee` with a line `#0c8868` at its left |
| Marked characters | `#ffe493` with text `#322506` |
| Type | The system sans-serif of the laptop for the page; a serif face for the report text; numbers with equal widths in tables |

- The colours go to Streamlit through its theme options, which the launcher passes at the start, and through one style block that the page writes with `st.html`. A style rule that names inner markup of Streamlit is used only for looks, never for function.
- Icons are small inline SVG marks or plain words. No emoji stands for an icon.
- No font, image, or style is loaded from the network (BR-U4-104). No script is written (BR-U4-5).
- The document page of the backend uses the same colours for the cited passage, the row, and the mark.

### 14.5 Texts

One text is added to `ui/texts.py`: `LIBRARY_TOGGLE` = "Report library". The other texts of Section 8 are unchanged. The titles of the two areas stay "AI Research Assistant" and "Document Viewer".

### 14.6 Feasibility

| Need | Streamlit | Exists | Open point | If it does not hold |
| --- | --- | --- | --- | --- |
| Assistant left, viewer right, 55 to 45 | `st.columns([55, 45])` | Yes | - | - |
| A thin top bar | A row of `st.columns` and one style rule for its border | Yes | The native sidebar runs over the full height beside it | Accept |
| Open and close the sidebar from the top bar | `st.set_page_config(initial_sidebar_state=...)`, set again in the run after the click | Yes (the parameter exists; the installed front end applies a changed value) | To be seen in a browser (MV-1) | The native control of the sidebar |
| Styled panels and chips | One style block through `st.html`; keys on containers | Yes | Rules on inner markup can break with another version | Drop the rule; the page still works |

### 14.7 Tests and Manual Checks

The tests of `business-logic-model.md` Section 11 hold. The ones that name the layout are read as revised in `business-logic-model.md` Section 15 (PT-01, PT-09, PT-57, MV-1, MV-4), and one page test is added there (PT-59, the library control of the top bar).
