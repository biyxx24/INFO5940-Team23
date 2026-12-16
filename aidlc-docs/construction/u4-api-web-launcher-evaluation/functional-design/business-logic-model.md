# Business Logic Model: U4 API, Web Page, Launcher, and Evaluation

This document describes how U4 works: the flows of the backend, of the page, of the Document Viewer, of evidence linking, of the evaluation, and of the launcher; the handling of conversations and errors; and the numbered tests. Rules are named as in `business-rules.md`. Schemas are defined in `domain-entities.md`. The page is described in `frontend-components.md`.

U4 contains no PDF feature of any kind (BR-U4-4, decision DD-1 of 2026-12-16).

## 1. Where U4 Sits

```text
launcher (C14)
  starts -> backend process:  uvicorn   -> reporttrace.api (C11)
  starts -> page process:     streamlit -> reporttrace.ui  (C12)

browser -> page (C12) -- HTTP on 127.0.0.1 --> api (C11) -> runtime -> QuestionService (U3) -> tools (U2) -> stores (U1)
browser -> frame of the viewer -- HTTP ------> api (C11) -> runtime -> stores (U1)

reporttrace-eval (C13) ----------------------> runtime -> QuestionService (U3) -> tools (U2) -> stores (U1)
```

Text alternative: the launcher starts two processes. The page process draws the page and calls the backend over HTTP. The frame of the Document Viewer is loaded by the browser from the backend. The backend and the evaluation command both build one runtime, which holds the stores of U1 and the one `QuestionService` of U3. Nothing in U4 calls a tool or a model directly (BR-U4-1).

| U4 adds | U4 does not add |
| --- | --- |
| HTTP endpoints over the service and the stores | No agent, no tool, no prompt, no retrieval step |
| A document page built from stored passages | No parser, no download, no PDF, no copy of the report text |
| Positions of marks, computed from stored text | No second answer check; no second rule for comparing quotes |
| A page, a launcher, an evaluation command | No database, no table, no field of `domain.py`, no setting of U0 |

## 2. Modules

The names follow `unit-of-work.md`. Modules marked "new" are not in the approved file tree (`domain-entities.md` Section 8). The final list of files is fixed in the Code Generation plan.

| Module | Content | Rules |
| --- | --- | --- |
| `reporttrace/runtime.py` (new) | `Runtime`, `RuntimeProblem`, `build_runtime` | BR-U4-9, BR-U4-10 |
| `api/app.py` | `create_app`: handlers of errors, routers, no CORS, no documentation pages | BR-U4-14, BR-U4-17 |
| `api/dependencies.py` | `get_runtime`, `require_library`, `require_questions` | BR-U4-11 |
| `api/errors.py` | `ApiError`, the codes with status and message, the handlers | BR-U4-17, BR-U4-18, BR-U4-19 |
| `api/schemas.py` | Every request, response, and stream schema | BR-U4-15, BR-U4-23 |
| `api/routers/health.py`, `library.py`, `questions.py`, `evidence.py` | The endpoints. `library.py` also holds the report, document, and search endpoints; `evidence.py` also the figure endpoints | Sections 2 to 6 of the rules |
| `api/sources.py` (new) | `build_sources`: the `sources` of an answer | BR-U4-24, BR-U4-25 |
| `api/locating.py` (new) | `quote_span`, `quoted_figure_mark`, and (priority 2) `locate_filed_figure` | BR-U4-45, BR-U4-47, BR-U4-49 |
| `api/reports.py` (new) | The composed report, its cache, and (priority 2) the search | BR-U4-35, BR-U4-40, BR-U4-120 |
| `api/document.py` (new) | `render_document` and its response headers | BR-U4-36, BR-U4-37, BR-U4-51 |
| `ui/app.py` | The page script | `frontend-components.md` |
| `ui/client.py` | `BackendClient`, `BackendError`, `BackendUnavailable` | BR-U4-81, BR-U4-97, BR-U4-101 |
| `ui/state.py` (new) | The session state and its pure transitions; the function that names the page state | BR-U4-68, BR-U4-91 |
| `ui/views.py` | The drawing functions | Sections 8 to 13 of the rules |
| `ui/texts.py`, `ui/theme.py` (new) | Every fixed English text; the style block | BR-U4-79 |
| `evaluation/question_set.py`, `runner.py`, `metrics.py`, `report.py`, `cli.py` | Section 7 | Section 15 of the rules |
| `reporttrace/launcher.py` | Section 8 | Section 16 of the rules |

## 3. API Flows

### 3.1 Start of the Backend

`create_app(settings=None, runtime=None)`:

1. Without settings, call `load_settings()`. A `SettingsError` stops the start (BR-U4-13).
2. Without a runtime, call `build_runtime(settings)` (below).
3. Build the FastAPI app with the documentation pages switched off (BR-U4-104) and without CORS middleware (BR-U4-14).
4. Register the handlers: `ApiError`; the validation error of FastAPI; the HTTP errors of Starlette for an unknown path and a wrong method; and every other exception, which becomes `INTERNAL_ERROR` (BR-U4-17, BR-U4-19).
5. Add the routers. When the app stops, close the runtime.

`build_runtime(settings)` checks in this order and stops at the first problem of the library; it never creates a file or a folder while it checks (BR-U4-10):

| Step | Check | Problem when it fails | What exists afterwards |
| --- | --- | --- | --- |
| 1 | `open_library(settings.library_path, read_only=True)` | `LIBRARY_MISSING` | Nothing; the reading endpoints answer 503 |
| 2 | Build `CompanyStore`, `PassageStore`, `FigureStore`, `LibraryInfoStore`; `list_companies()` is not empty | `LIBRARY_EMPTY` | The stores |
| 3 | `settings.chroma_dir` is a folder | `INDEX_MISSING` | The stores |
| 4 | `LibraryInfoStore.matches_embedding_model(embedding_model_name(settings))` | `EMBEDDING_MODEL_MISMATCH` | The stores; the index is not opened |
| 5 | Build the embeddings with `build_embeddings`, open `PassageIndex`, `count()` is above 0 | `INDEX_MISSING` | The stores |
| 6 | Build the chat model with `build_chat_model`, the checkpointer with `new_checkpointer()`, the `ConversationRegistry`, the `RunLogWriter` with the key, the base URL, and the SEC contact string as secrets, and one `QuestionService` | none | Everything; questions are accepted |

The endpoints are plain `def` functions and run in the thread pool of the server. The library connection is opened by U1 for use from several threads in read-only mode. The cache of composed reports has a lock.

### 3.2 `GET /api/health`

Builds the answer from the runtime: `status` is `ok` when there is no problem and `degraded` otherwise; the counts come from `list_companies` and `list_fiscal_years`; the date and the model name come from `LibraryInfoStore`. No model call, no index search (BR-U4-12).

### 3.3 `GET /api/companies`

`require_library`; then every company sorted by name, each with `list_fiscal_years`, sorted from the newest year to the oldest (BR-U4-34).

### 3.4 `POST /api/questions`

1. FastAPI validates the body as `AskRequest`. A failure is answered with 422 (BR-U4-15).
2. `require_questions`: with any problem of the start the answer is 503 `LIBRARY_NOT_READY` (BR-U4-11).
3. The company must be in the library and each year must have a report; otherwise 404 (BR-U4-16).
4. Build `Selection` and `QuestionRequest(question, selection, conversation_id)`.
5. Answer with a streaming response of the media type `application/x-ndjson` and `Cache-Control: no-store`, fed by the generator below (BR-U4-20).

```text
events = service.ask(request)
steps = []
try:
    for event in events:
        StepEvent   -> remember the step; send the step line
        AnswerEvent -> sources = build_sources(...), guarded; send the answer line; stop
        ErrorEvent  -> send the error line; stop
except any failure of the API code:
    log the type of the exception
    if no final line was sent: send an error line INTERNAL_ERROR with the steps remembered
finally:
    events.close()
```

- A line is the JSON of the schema of the event and one line feed. Nothing else is ever sent (BR-U4-21, BR-U4-22).
- `events.close()` in the `finally` block cancels the question in U3 when the client has gone, and does nothing after a normal end (BR-U4-27).
- U3 frees the conversation before it yields the final event, so the evidence record can be read while the answer line is built (BR-U4-33).

### 3.5 Building `sources`

`build_sources(answer, conversation_id, runtime)` runs after the answer event arrived and before the answer line is sent.

1. Collect the cited IDs in the order of the answer: the citations of the sentences, the `source_id` of the figure rows, the `evidence_id` of the quotes, the citations of the comparison cells.
2. Read the evidence record: `registry.get(conversation_id)`; when it is there, its `evidence`. A missing conversation gives no record (BR-U4-33).
3. For each ID, `id_kind` gives the kind:
   - passage: `PassageStore.get`; the item gets the ticker, the fiscal year, the report to open (the same year), the section, and its title.
   - figure: `FigureStore.get`; the item gets the ticker, the fiscal year of the value, the report to open (`source_fiscal_year`), the filed label, and the unit.
   - calculation: `EvidenceRecord.calculation`; the item gets the operation, the year, and the unit; a `CalculationSource` is added; each operand source is added as an item too, and a calculation that is an operand is followed in the same way.
   - An ID that is not found gets `found` false.
4. For each quote: `quote_span(quote.text, passage.text)` (Section 6.2).
5. For each figure row: when its `source_id` is an evidence ID, `quoted_figure_mark` (Section 6.3); otherwise the level is `none`.
6. Each part is built inside its own guard. A failure leaves that part empty, sets `complete` to false, and logs the type of the exception. The answer itself is never touched (BR-U4-25).

### 3.6 `DELETE /api/conversations/{conversation_id}`

Validates the ID by its pattern, calls `QuestionService.clear(conversation_id)`, answers 204. An unknown ID does nothing (BR-U4-30). The endpoint also works in the reduced state, where it has nothing to clear.

### 3.7 Evidence and Figure Endpoints

| Endpoint | Flow |
| --- | --- |
| `GET /api/evidence/{evidence_id}` | Pattern; `require_library`; `PassageStore.get`; `None` gives `EVIDENCE_NOT_FOUND`. The name of the company, the label of the year, and the title of the section are added from `CompanyStore` and `list_section_titles` (BR-U4-53) |
| `GET /api/evidence/{evidence_id}/context` | As above; then `PassageStore.neighbours`, which gives the passage before and after in the same section, or `None` for each (BR-U4-54) |
| `GET /api/figures/{figure_id}` | Pattern; `require_library`; `FigureStore.get`; `None` gives `FIGURE_NOT_FOUND`. The name of the line item comes from `line_item_labels`; the label of the source report from `list_fiscal_years`; `value` and `value_text` are the filed `Decimal` as text (BR-U4-56) |
| `GET /api/figures/{figure_id}/location` (priority 2) | As above; then `locate_filed_figure` (Section 6.4). The answer says `located` true or false; it is never an error for a figure that exists (BR-U4-49, BR-U4-50) |

### 3.8 Report, Document, and Search Endpoints

| Endpoint | Flow |
| --- | --- |
| `GET /api/reports/{ticker}/{fiscal_year}` | `require_library`; company and filing must exist; the composed report gives the sections in order (BR-U4-35) |
| `GET /api/reports/{ticker}/{fiscal_year}/document` | As above; validate the parameters (BR-U4-38); `render_document`; answer with the HTML and its headers (Section 5) |
| `GET /api/reports/{ticker}/{fiscal_year}/search` (priority 2) | As above; `q` of 2 to 100 characters; search the composed report without regard to case; at most 50 hits in the order of the report (BR-U4-120) |

The composed report: `list_section_titles(ticker, fiscal_year)` gives the sections in order; `list_section` gives the passages of each section by position. The result is kept in a cache of at most 8 reports (BR-U4-40).

## 4. Front-End Interaction Flows

### 4.1 How a Streamlit Page Runs

A Streamlit script runs again from top to bottom after every use of a control. State lives in `st.session_state`. Two things follow for this design:

- While the script reads a stream, any use of a control would stop it. So the page draws every control disabled while a question runs (BR-U4-85).
- A question is sent in two runs: the first run stores the question and sets the busy flag; the second run, with every control drawn disabled, reads the stream.

One run of the page:

1. Set the page configuration and the style block. Create the state when the session is new.
2. Get the client (one for the session). Ask `GET /api/health`. A failure gives state 9.
3. Ask `GET /api/companies` when the library can be read; the list is kept for the session and asked again after Retry or when the date of the library changes.
4. Name the page state (`frontend-components.md` Section 9).
5. Draw the header, the Report Library, the Document Viewer, and the assistant.
6. When a question is pending, read its stream inside the assistant (Section 4.2), store the turn, and run again.

### 4.2 Ask a Question

1. The user types into the input and sends. The page strips the text and refuses an empty text or more than 1,000 characters with a message (BR-U4-72).
2. The page stores `pending_question`, sets `busy`, and runs again.
3. In the next run every control is disabled. The page draws the question and an open box "Working ...".
4. `BackendClient.ask` posts the question with the Selected Reports and the conversation ID and yields each event as its line arrives (BR-U4-81).
5. A step line adds one row to the box (BR-U4-84).
6. The answer line ends the box. The page stores a `Turn` with the question, the selection of the line, the conversation ID, the steps of the line, the answer, and the sources (BR-U4-83). When the ID of the line differs from the one sent and the selection did not change, a note is added (BR-U4-31).
7. An error line stores a `Turn` with the error and the steps of the line (BR-U4-95). A refused request (status 4xx or 503), a broken stream, or a backend that cannot be reached stores a `Turn` with the message of that failure (BR-U4-96, BR-U4-92).
8. The page clears `pending_question` and `busy` and runs again. The turn is now drawn from the state (BR-U4-73).

### 4.3 Change the Selection

1. A tick box changes. `ui/state.py` computes the new Selected Reports: the same company with the year added or removed; another company with that one year; a fourth year is refused (BR-U4-61, BR-U4-62).
2. When the selection really changed and the chat has turns, a note is added to the chat (BR-U4-67).
3. The page forgets the conversation ID and asks the backend to clear the old conversation; a failure of this call is ignored (BR-U4-29).
4. When no document is open, the ticked report opens (BR-U4-69). Otherwise the viewer does not change (BR-U4-68).

### 4.4 Clear the Conversation

The page calls `DELETE` for the conversation ID, empties the turns, and forgets the ID. The selection, the open document, and the open card stay (BR-U4-30).

### 4.5 Open a Report, Switch the Year, Move by Section

A click on the name of a report, or on a year tab of the viewer, sets `active_document` and clears the target. A choice in the section list, Previous, or Next sets the target to the section. None of these touches the selection or the conversation (BR-U4-68, BR-U4-42).

### 4.6 Click a Citation

1. The page finds the citation in the `sources` of its turn. The kind comes from `sources.items`, never from the look of the ID or of the value (BR-U4-57).
2. The place that is open now is put on the history (BR-U4-70).
3. The card and the viewer are set by the kind (Section 6).
4. The Selected Reports and the conversation ID are not touched (BR-U4-68).

## 5. Document Viewer Flow

### 5.1 What the Viewer Shows

The viewer shows one report of the library as the library stores it: the passages that U1 wrote at ingestion, in their order, under the titles of their sections (option C1 of the plan). It is not the layout of the original filing, and the page says so. The original filing is one click away on sec.gov (BR-U4-41).

### 5.2 The Document Page

`render_document` writes one HTML page with Python:

1. A head with the character set, the title, and one style block. No script, no link to a style sheet, no font from the network.
2. A top block with the name of the company, "Form 10-K", the label of the fiscal year with its end date, and the sentence "Text as stored in the ReportTrace library. The layout of the original filing is not shown."
3. For each section, a heading with the anchor `s-<index>` and the label and title of the section.
4. For each passage, one block with the anchor `p-<evidence ID>`, a small caption with the evidence ID, and the text. The text is escaped character by character and shown with `white-space: pre-wrap`, so that every stored character, also line breaks and runs of spaces, is shown as stored (BR-U4-36, BR-U4-37).
5. The passage named by `evidence_id` gets the class of the target (a teal line at its left and a light tint). Inside it, the characters between the validated positions are wrapped in a mark: the words of a quote or the characters of a value (`mark`), a table row (`row`), a cell (`cell`) (BR-U4-51).

Response headers of the document:

| Header | Value | Why |
| --- | --- | --- |
| `Content-Type` | `text/html; charset=utf-8` | |
| `Content-Security-Policy` | `default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors http://127.0.0.1:<page port> http://localhost:<page port>` | Nothing can run or load; only the page of ReportTrace may frame the document |
| `X-Content-Type-Options` | `nosniff` | The browser must not guess another type |
| `Referrer-Policy` | `no-referrer` | No address leaves the laptop |
| `Cache-Control` | `no-store` | Every request is answered fresh |

### 5.3 Showing the Document in the Page

1. The page asks `GET /api/reports/{ticker}/{fiscal_year}` once for the open document and draws the toolbar: the name of the document, the year tabs, the section list, Previous and Next, Back, and the link to sec.gov (BR-U4-42).
2. `BackendClient.document_url` builds the address from the open document and the target: the path, the query parameters of the marks, the counter `n`, and the fragment (`#p-<evidence ID>` or `#s-<index>`).
3. The page shows the address in a frame with `st.iframe` and a fixed height. The browser loads the document from the backend and jumps to the fragment.
4. A new target gives a new address, so the frame loads again and jumps again. A second click on the same citation raises the counter, which also gives a new address (UT-P-14).

The frame is the only part of the design that needs a real browser to be proved (manual check MV-2). Section 5.4 is what the page does when it cannot be used.

### 5.4 The Fallback of the Viewer

With `REPORTTRACE_VIEWER_MODE=text` the viewer draws no frame. It shows the section list and, for the target, the cited passage with its neighbours from the context endpoint, as Streamlit elements, with the same marks (BR-U4-98). In both modes the Evidence Card shows the passage with its highlight, so a reviewer can always check a quote (BR-U4-52).

## 6. Interactive Evidence Linking Flow

The journey that the owner described: select a company and years; ask; watch the steps; read the checked answer; click a citation or a figure; the report opens; the section, the passage, or the table row is found; it is highlighted; the Evidence Card shows the details and the context; the original filing opens on sec.gov; back to the chat. Sections 4.2, 4.6, and 5 give the first steps and the last; this section gives the middle.

### 6.1 Citation of a Passage

1. Card: passage card, from `GET /api/evidence/{evidence_id}`.
2. Viewer: the Active Document becomes the report of the passage (`ticker` and `report_year` of the source item); the target is the passage with no positions (BR-U4-44).
3. The card says: "The cited passage is shown as a whole. The answer names no exact words."

### 6.2 Citation of a Quote

`quote_span(quote, text)`:

1. Build the comparison form of the passage one character at a time: each character of the stored text is given to `normalise_quote`; a character that comes back empty is white space, and a run of white space becomes one space. Each character of the comparison form remembers the character of the stored text it came from. The result equals `normalise_quote(text)` (contract test UT-A-18).
2. Build the needle: `normalise_quote(quote)`; when it starts and ends with the same quotation mark, that pair is removed, as the answer check does.
3. Find the first place of the needle in the comparison form, with the case kept.
4. Found: the span runs from the stored character of the first needle character to the stored character of the last one. Not found: no span.

Then: the card is the passage card with the words highlighted; the target is the passage with `mark`; the card says "The highlighted words are the quote." When there is no span, the passage is shown as a whole and the card says that the words could not be marked (BR-U4-45).

The answer check already proved that the quote stands in a passage of the evidence, so "not found" is rare: it can happen when the passage of the library changed after the answer, or when the quote was accepted from another passage. The page then shows less; it never guesses.

### 6.3 Citation of a Quoted Figure

`quoted_figure_mark(figure_row, passage)`:

1. Read the numbers of `display_value` with `find_numbers`, without numbers that look like a year. Go on with the table checks only when there is exactly one number, it is not a percentage, and it has no scale word, as the table guard of U3 does.
2. `cells_with(number.raw, table_rows(passage.text))` gives the cells that write the number.
3. Keep a cell when: `names(row, content_words(figure_row.label))`; and `row.years` is not empty, its newest year is the fiscal year of the passage, and the year at the place of the cell is `figure_row.fiscal_year`.
4. Exactly one cell is kept, and the line of its row stands exactly once in the stored text: level `cell` when the number stands once in that line as a whole number, otherwise level `row`. The spans are found by comparing each line of the stored text, after the white-space rule of `table_rows`, with `TableRow.line`; a row whose label stands on the line before covers both lines.
5. Otherwise: when the comparison form of `display_value` stands exactly once in the comparison form of the passage and `figure_quoted_in_passage` is true, level `value` with the span of these characters. Otherwise level `passage`.

Then: the card is a passage card labelled "Quoted from the report"; the target is the passage with `row` and `cell`, or with `mark` for level `value`; the sentence on the card is the one of `business-rules.md` Section 7.1 for the level (BR-U4-47, BR-U4-48).

### 6.4 Citation of a Filed Figure

Priority 1:

1. Card: figure card, from `GET /api/figures/{figure_id}`.
2. Viewer: does not move. The card says: "This value comes from the company's filed financial data. Its place in the report text was not located." and offers "Open the source report", which opens the report of `source_fiscal_year` at its top, and the link to the filing (BR-U4-50, BR-U4-56).

Priority 2 adds `locate_filed_figure(figure)`:

1. Read only the composed report of `figure.ticker` and `figure.source_fiscal_year`.
2. The words of the figure are `content_words(filed_label)` together with `content_words(name of the line item)`.
3. For each passage in the order of the report and each row of `table_rows`: the row passes when `names(row, words)`; the heading gives the years, its newest year is the source fiscal year, and one cell stands under `figure.fiscal_year`; that cell is not a percentage and not empty; the unit is per share, or the scale note and the label of the row name exactly one of thousands, millions, and billions; and the cell times the scale equals the filed value without its sign, as a `Decimal`.
4. No row: `located` false. One or more rows: the first row, with its spans as in Section 6.3, and the number of rows that passed.

When a row is located, the Active Document becomes the source report, the target is the row with its cell, and the card says: "This row of the report matches the filed value: label, fiscal year, scale, and amount agree." When more than one row passed, the card adds: "*n* rows of this report match; the first is shown." (BR-U4-49).

### 6.5 Citation of a Calculation

1. Card: calculation card, from `sources.calculations` of the turn: the formula, the result as the answer shows it, and each operand with its recorded value, its fiscal year, and its source.
2. Viewer: does not move.
3. Each operand is a citation. A click on it opens its own card by its kind: a figure card, a passage card for a quoted figure, or another calculation card (BR-U4-58).
4. When the calculation is not in the sources (the conversation was no longer there when the answer line was built), the card shows the formula of the figure row and says: "The inputs of this calculation cannot be listed."

### 6.6 Back

Back takes the last place from the history and restores the document, the target, and the card that were open (BR-U4-70).

## 7. Evaluation Flow

### 7.1 The Question Set and Its Loader

`evaluation/questions.json` holds an `EvalSet` (`domain-entities.md` Section 6). `load_question_set(path)` validates it (BR-U4-105, BR-U4-106, BR-U4-107):

| Check | When it fails |
| --- | --- |
| The file is valid JSON and fits the schema | The load stops; the message names the question and the field |
| `question_id` is unique | The load stops |
| `follows` names a question of the set that stands before it and has the same company and years | The load stops |
| `kind` `figure` has at least one expected figure; `unanswerable` has none | The load stops |
| `author` is not empty; `checked_by`, when given, is another name than `author`, and `checked_on` is given with it | The load stops |
| `checked_by` is missing | The question is loaded and counted as "not verified" |
| The numbers of questions of each kind against 10, 8, 6, and 6 | Reported; a short kind does not stop the load |

The real questions and reference answers are written and cross-checked by the members of the team. The tool never fills in `author`, `checked_by`, or `checked_on`. Until the set exists, the tests use a fixture set that is marked with `test_data` true, and every output of a run on it says "TEST DATA - not an evaluation result" (BR-U4-108).

### 7.2 The Runner

`EvaluationRunner(service, registry, passages, figures).run(questions)`:

1. For each question in the order of the set: when the library does not hold the company or one of the years, the result is `not_run` with the reason, and the question is not sent (BR-U4-114).
2. Otherwise build the `QuestionRequest`. A question without `follows` starts a new conversation; a follow-up uses the conversation ID of the result of its parent. When the parent was not answered, the follow-up is `not_run` with that reason (BR-U4-109).
3. Call `service.ask` and read the events to the final one. The seconds run from the call to the final event.
4. After the final event, read the evidence record of the conversation through the registry: the sections of its passages are the retrieved sections (BR-U4-33).
5. Check every quote of the answer against the stored passage of its evidence ID with `quote_in_passage`.
6. An error event is kept in the result, and the run goes on (IT-E-02).

### 7.3 The Six Metrics

| Metric | Numerator / denominator | Target | Not available when |
| --- | --- | --- | --- |
| Quote accuracy | Quotes that `quote_in_passage` finds in the stored passage of their evidence ID / quotes shown in all answers | 100% | No answer shows a quote |
| Figure accuracy | Expected figures that the answer gives with the right value for the right year / expected figures of all questions that were run | at least 95% | No question that was run has an expected figure |
| Retrieval | Questions with at least one retrieved passage from an expected section / questions that were run and have expected sections. A passage of a note also matches its item (D8, FR-11.6) | at least 85% | No such question |
| Honest gaps | Unanswerable questions whose answer has no sentence, no figure, and no quote, and has a gap or a scope outside the reports (D9) / unanswerable questions that were run | at least 90% | No such question |
| Answer quality | Answers whose final rating is `correct` / answers that were rated | at least 80% | A rating is missing or a disagreement is open |
| Speed | The median of the seconds of the answered single-year questions; the same for the comparison questions | at most 30 s; at most 60 s | No answered question of that kind |

How an expected figure is compared, by `given_as`:

| `given_as` | The answer gives it when |
| --- | --- |
| `filed` | A figure row of the right fiscal year has a figure ID as its source, and the stored value of that ID equals the expected value |
| `calculated` | A figure row of the right fiscal year has a calculation ID as its source, and the recorded result of that calculation, rounded to the number of decimals of the expected value, equals it |
| `quoted` | A quoted figure row of the right fiscal year shows the characters of the expected value |

A question that ended with an error counts as failed in every metric it belongs to and is listed with its code. A question that was not run is counted in no metric and is listed (BR-U4-111, BR-U4-114).

### 7.4 Rating Sheets and the Report

1. `run` writes `results.jsonl`, `run.json` (time, model name, date of the library, number of questions, the mark for test data), and two rating sheets, one for each rater, with the question, the reference answer, the answer as plain text, and empty columns for the rating and a comment. The file of one rater does not hold the rating of the other (BR-U4-112).
2. Each rater fills in `correct`, `partly`, or `wrong`.
3. `report` reads both sheets. Equal ratings are final. For different ratings it writes the adjudication sheet with both ratings and an empty column for the agreed rating; the two members fill it in together; such a question is marked "disputed".
4. While a rating is missing or a disagreement is open, answer quality is `not available` with the count of what is missing.
5. `report.md` holds: a banner when the run is not complete; the six metrics with value, target, and `met`, `missed`, or `not available`; the group of the regression scenarios; every missed question with the facts the script knows and an empty line "Cause:" that a member writes (FR-11.7); the questions that were not run, with the reason; the facts of the run, with the model requests and the tokens from the run log; the numbers of questions of each kind against FR-11.1; and the names of the authors and checkers with the number of questions that are not verified (BR-U4-113, BR-U4-108).

A run is complete only when: the set is not test data; every kind reaches its number of FR-11.1; every question is verified; no question was "not run"; and every answer has its final rating. Otherwise the banner says which of these is not met, and the report must not be called the final evaluation.

### 7.5 Commands

| Command | Does | Model calls |
| --- | --- | --- |
| `uv run reporttrace-eval check` | Loads and validates the set; prints the counts by kind, by author, and of questions that are not verified; says which questions cannot be run on the library in use | None |
| `uv run reporttrace-eval run [--ids ...] [--kind ...]` | Prints the number of questions it would send and the highest possible number of model requests, then stops | None |
| `uv run reporttrace-eval run --confirm-real-model [...]` | Runs the questions against the real model and writes the files of the run | Yes; only by a person who holds the budget (BR-U4-110) |
| `uv run reporttrace-eval report <run folder>` | Reads the results and the rating sheets, computes the metrics, writes `report.md` and, when needed, the adjudication sheet | None |

No test and no step of this design runs the third command. A run with the real model needs the separate budget decision of Xihe Xu.

### 7.6 Regression Scenarios

The eight scenarios of the request are tags of questions in the set, so that the report can show them as a group. They are written by members, as every other question. Which of them can run depends on the library in use.

| Tag | Scenario | On the local library (3 companies, 7 reports) |
| --- | --- | --- |
| `revenue-total-vs-net-sales` | Total revenues and net sales of a retailer are not mixed | Can run |
| `revenue-basis-across-years` | The revenue basis of a pharmaceutical company across years | **Not run**: the company of this scenario is not in the local library |
| `stock-split-eps` | Diluted earnings per share before and after a stock split | Can run |
| `capex-share-of-ocf` | Capital expenditure as a share of operating cash flow | Can run |
| `metric-not-in-list` | A metric that the library does not have | Can run |
| `outside-reports` | A question that the reports cannot answer | Can run |
| `follow-up` | A follow-up that uses the earlier turn | Can run |
| `evidence-across-years` | Evidence linking across two fiscal years | Can run |

"Can run" means that the library holds the company and years that such a question needs. It does not mean that a question was run: no question of the real set exists yet, and no real model call was made in this stage.

## 8. Launcher Flow

`uv run reporttrace` calls `launcher.main()`:

1. `load_settings()`. A `SettingsError` is printed as it is (it names variables, never values); the launcher returns 1 (BR-U4-13).
2. Check that `BACKEND_PORT` and `PAGE_PORT` are free on `127.0.0.1` by binding a socket for a moment. A taken port is named; the launcher returns 1 (BR-U4-116).
3. Start the backend: the running interpreter with `-m uvicorn reporttrace.api.app:create_app --factory --host 127.0.0.1 --port <BACKEND_PORT>`. The backend inherits the environment and reads `.env` itself (BR-U4-117).
4. Ask `GET /api/health` every 0.5 seconds for at most 60 seconds. When the backend ends first, or the time passes, stop it, say why, and return 1.
5. Print the status. For each problem of the health answer print its message and its way to recover (BR-U4-119).
6. Start the page: the running interpreter with `-m streamlit run <path of ui/app.py>` and the options `--server.address 127.0.0.1`, `--server.port <PAGE_PORT>`, `--browser.gatherUsageStats false`, `--client.toolbarMode minimal`, and the options of the theme. Its environment is a copy of the environment of the launcher with `REPORTTRACE_BACKEND_URL` added and with `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `SEC_USER_AGENT` removed (BR-U4-99).
7. Print the address of the page. Wait until Ctrl+C or until one process ends.
8. Stop: ask each running process to end; wait up to 5 seconds; end by force what is still running. Return 0 after Ctrl+C and 2 when a process ended by itself (BR-U4-118).

No shell is used and no shell script exists; paths are built with `pathlib`; the same code runs on Windows 11 and macOS (NFR-7.1). How Ctrl+C reaches the two child processes differs between the two systems, so the stop is proved by the manual check MV-6 on both, in addition to the unit tests with test doubles.

## 9. Conversation State Management

The conversation is owned by U3: its thread, its evidence record, its selection, and its lifetime. U4 holds only the ID.

| Event | Page | Backend (U3 through the API) |
| --- | --- | --- |
| First question | Sends no ID; keeps the ID of the final line | Starts a conversation |
| Follow-up | Sends the kept ID | Continues the conversation; earlier turns and evidence count (FR-3.4, FR-8.5) |
| The selection changes | Adds the note; forgets the ID; calls `DELETE` for it | Clears the old conversation. The next question starts a new one |
| Clear Conversation | Empties the chat; forgets the ID; calls `DELETE` | Clears the conversation |
| Click on a citation, a report, a year tab, a section, Back | Changes only the Active Document, the target, and the card | Nothing |
| The backend restarted, or U3 closed the conversation | Sends the old ID | U3 starts a new conversation and returns its ID; the page keeps it and adds the note that earlier turns are not used (BR-U4-31) |
| A second request while a question runs | Cannot happen from one page (controls are locked) | U3 answers the second request with `CONVERSATION_BUSY`; the first is not disturbed (BR-U4-32) |
| The browser page is loaded again | A new session: the chat, the selection, and the ID are gone | The old conversation stays until U3 drops it by its own rules |
| The client closes the connection during a question | The stream ends | The iterator of `ask` is closed; U3 cancels the question and frees the conversation (BR-U4-27) |

What stays true in every row: the Selected Reports decide what the next question may search; the Active Document decides only what the viewer shows; a citation of any turn can be opened at any time, because a passage and a filed figure are read from the library by ID and the details of a calculation are kept with the turn (BR-U4-90).

## 10. Error Handling

| # | Failure | Where it is caught | What the user sees | Rules | Tests |
| --- | --- | --- | --- | --- | --- |
| E1 | A setting is missing or wrong | `load_settings` in the launcher or in `create_app` | The message of U0 in the terminal, with the names of the variables; nothing starts | BR-U4-13 | UT-L-03, UT-A-58 |
| E2 | A port is taken | Launcher | Which port; nothing starts | BR-U4-116 | UT-L-04 |
| E3 | The backend does not come up in time | Launcher | Why; the backend is stopped | BR-U4-116 | UT-L-05 |
| E4 | The library is missing, empty, without index, or built with another embedding model | `build_runtime` | State 10: the reason and the way to recover; the input is locked; reading still works when it can | BR-U4-10, BR-U4-11, BR-U4-93 | UT-A-57, IT-A-02, PT-49 |
| E5 | The backend cannot be reached | `BackendClient` | State 9: the message and Retry; the turns stay | BR-U4-92 | UT-P-19, PT-48 |
| E6 | A request is not valid | FastAPI and the handlers | In its place: the field and the reason | BR-U4-15, BR-U4-18 | IT-A-08, UT-A-09 |
| E7 | The company or a year is not in the library | The questions and report endpoints | The message of the code | BR-U4-16 | IT-A-09, IT-A-10 |
| E8 | The model fails after its retries | U3; passed on as the error line | An error box with the message of U3 and the steps so far; no answer | BR-U4-26, BR-U4-95 | IT-A-12, PT-21 |
| E9 | The answer of the model cannot be read; a tool or the library fails during a question | U3; passed on as the error line | As E8 | BR-U4-26 | IT-A-12 |
| E10 | The search limit is reached | U3; the answer carries a note | The answer with the note of the limit | BR-U4-77 | PT-14 |
| E11 | The API code fails during a stream | The wrapper of the stream | An error box with the general message and the steps so far | BR-U4-19 | IT-A-18 |
| E12 | The sources cannot be built | `build_sources` | The checked answer as usual; a citation whose details are missing opens a card that says so | BR-U4-25 | UT-A-53, IT-A-18 |
| E13 | The stream breaks, or a line cannot be read | `BackendClient` | The turn ends with the message of the client and the steps that arrived; the page unlocks | BR-U4-96 | UT-P-21, PT-51 |
| E14 | A cited passage or figure is not in the library | Evidence and figure endpoints | "Evidence not found" in the card | BR-U4-55 | IT-A-21, PT-36 |
| E15 | The words of a quote, or the cell of a quoted figure, cannot be found again | `quote_span`, `quoted_figure_mark` | The passage as a whole; the card says what could not be marked | BR-U4-43, BR-U4-45 | UT-A-15, PT-28 |
| E16 | A filed figure is not located in the text | `locate_filed_figure`, or the feature is not built | The figure card, the source report, the link; the viewer does not move | BR-U4-50 | PT-30 |
| E17 | The frame does not show the document | Seen by a person (MV-2) | The card still shows the passage with its highlight; the viewer mode `text` replaces the frame | BR-U4-52, BR-U4-98 | PT-40, PT-41 |
| E18 | A request of a card, a report, or a search fails | `BackendClient` raises `BackendError` | The message of the backend in the place of that element | BR-U4-94 | PT-50 |
| E19 | A conversation is busy or was closed | U3 | The message of U3 as an error box; the next question works | BR-U4-32, BR-U4-31 | IT-A-14 |
| E20 | The client goes away during a question | The wrapper of the stream | Nothing (the user left) | BR-U4-27 | IT-A-17, MV-5 |
| E21 | A process of the product ends by itself | Launcher | The other process is stopped; exit code 2 | BR-U4-118 | UT-L-08 |
| E22 | A question of the evaluation ends with an error, or cannot be run on the library | Runner | Listed in the report with its code or its reason | BR-U4-111, BR-U4-114 | IT-E-02, IT-E-03 |
| E23 | The evaluation set has a mistake | Loader | The question and the field; nothing runs | BR-U4-105 | UT-E-02 |
| E24 | Ratings are missing or differ | `report` | "not available" with the count; the adjudication sheet | BR-U4-112, BR-U4-108 | UT-E-10, UT-E-14 |
| E25 | Any other exception | The handler for every exception; in the page, the guard around each request | `INTERNAL_ERROR` with the fixed message; never a stack trace, a path, or a setting | BR-U4-19, BR-U4-18 | UT-A-10 |

In no row is an unchecked answer, a draft, or the text of an exception shown (BR-U4-3).

## 11. Test Plan

Every automated test is offline: no model call, no network, no real `.env` (NFR-2.4, NFR-6.9). The tests use the scripted model and the fake embeddings of the earlier units, FastAPI `TestClient`, `httpx.MockTransport`, and Streamlit `AppTest`. Tests of logic use data built for the test; no real company, number, or evidence ID stands in a test of logic. The acceptance tests read a copy of the real local library and are skipped when the laptop has none. **P** is the priority of the feature that the test belongs to.

| Family | What | Where | How | Tests |
| --- | --- | --- | --- | --- |
| UT-A | Unit tests of the backend | `tests/unit/api/`, `tests/unit/test_runtime.py` | Schemas, errors, location, document, reports, sources, runtime. No HTTP. | 63 |
| IT-A | Integration tests of the endpoints | `tests/integration/test_api.py` and further `test_api_*.py` files | FastAPI `TestClient`, the real `QuestionService`, the scripted model, the small test library in `tmp_path`. | 33 |
| UT-P | Unit tests of the page state and of the client | `tests/unit/ui/` | Pure functions of `ui/state.py`; `BackendClient` with `httpx.MockTransport`. | 23 |
| PT | Tests of the page | `tests/ui/` (`test_page_smoke.py` and further files) | Streamlit `AppTest`; the page talks to the real API in the same process through `BackendClient(http=TestClient(app))`. | 58 |
| UT-E | Unit tests of the evaluation | `tests/unit/evaluation/` | Loader, metrics, sheets, report, command line; results are constructed in the test. | 18 |
| IT-E | Integration tests of the evaluation | `tests/integration/test_evaluation_runner.py` | The runner with the scripted model on the test library and a fixture set marked as test data. | 3 |
| UT-L | Unit tests of the launcher | `tests/unit/test_launcher.py` | Processes, ports, and the health request are replaced by test doubles. No process is started. | 10 |
| AT-U4 | Offline acceptance tests on the local library | `tests/acceptance/` | A read-only copy of the real local library; skipped when the laptop has none. No model call. | 6 |
| MV | Manual verification in a real browser | Run verification of the Code Generation stage | Done by a person and recorded with date, browser, and result. Never automated, never claimed without a run. | 8 |

Total: 222 tests; 214 automated (197 of priority 1, 17 of priority 2) and 8 manual.

### 11.1 UT-A: Unit Tests of the Backend

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| UT-A-01 | `AskRequest` accepts 1 and 1,000 characters after stripping and refuses an empty text, white space only, and 1,001 characters | BR-U4-15 | 1 |
| UT-A-02 | `AskRequest` refuses 0 and 4 years, a repeated year, and a year outside 1990 to 2100; it accepts any 1 to 3 years in any order and keeps them in ascending order | BR-U4-15 | 1 |
| UT-A-03 | Good and bad values for the patterns of the ticker, the evidence ID, the figure ID, and the conversation ID | BR-U4-15 | 1 |
| UT-A-04 | A `StepEvent`, an `AnswerEvent`, and an `ErrorEvent` of U3 become their lines with every field; `kind` is its text value; the keys of `cells` are the years | BR-U4-20, BR-U4-23 | 1 |
| UT-A-05 | Contract: every field of `CheckedAnswer`, `AnswerSentence`, `FigureRow`, `QuoteItem`, `ComparisonRow`, `GapItem`, `Step`, and of the three events exists with the same name in its schema, and no schema has a field more, except `type` and `sources` | BR-U4-23 | 1 |
| UT-A-06 | Contract: `ConversationRegistry.get`, `Conversation.evidence`, and the read methods of `EvidenceRecord` that U4 calls exist and return the types that U4 expects | BR-U4-2, BR-U4-33 | 1 |
| UT-A-07 | Contract: `table_rows`, `cells_with`, `names`, `content_words`, `find_numbers`, `figure_quoted_in_passage`, and `id_kind` exist, and `TableRow` has `label`, `cells`, `percent`, `years`, `scale`, and `line` | BR-U4-2 | 1 |
| UT-A-08 | Each code of the error table gives its HTTP status and the one error shape | BR-U4-17 | 1 |
| UT-A-09 | A validation error names the field and the reason and never repeats the value that was sent | BR-U4-18 | 1 |
| UT-A-10 | An unexpected exception gives `INTERNAL_ERROR` with the fixed message; the answer and the log line hold no text of the exception | BR-U4-18, BR-U4-19, BR-U4-100 | 1 |
| UT-A-11 | An unknown path and a wrong method are answered in the one error shape | BR-U4-17 | 1 |
| UT-A-12 | A quote that stands in the passage is found at its exact positions | BR-U4-45 | 1 |
| UT-A-13 | A quote that differs from the passage in quotation marks, dashes, line breaks, and runs of spaces is found, and the positions cover the original characters of the passage | BR-U4-45 | 1 |
| UT-A-14 | A quote in another case is not found | BR-U4-45 | 1 |
| UT-A-15 | Words that are not in the passage give no positions | BR-U4-43, BR-U4-45 | 1 |
| UT-A-16 | Words that stand twice in the passage give the first place | BR-U4-45 | 1 |
| UT-A-17 | A quote sent inside quotation marks is found without them, as the answer check does | BR-U4-45 | 1 |
| UT-A-18 | Contract: for every passage of the test library and for generated text, the comparison form that U4 builds equals `normalise_quote` of U2; whenever `quote_in_passage` is true for words cut from a passage, U4 returns positions whose characters compare equal to the quote | BR-U4-46 | 1 |
| UT-A-19 | One cell of the cited passage writes the value, in the row that the label names and under the fiscal year of the figure row: the positions of the row and of the cell are returned, with the year of the column | BR-U4-47 | 1 |
| UT-A-20 | Two cells of the passage pass the checks: no row and no cell is returned | BR-U4-43, BR-U4-47, BR-U4-48 | 1 |
| UT-A-21 | The table has no heading with years: the column is not confirmed | BR-U4-47 | 1 |
| UT-A-22 | The value stands only in the column of another year: the column is not confirmed | BR-U4-47 | 1 |
| UT-A-23 | The newest year of the heading is not the fiscal year of the report of the passage: the column is not confirmed | BR-U4-47 | 1 |
| UT-A-24 | A cell with the value in a row that the label of the figure row does not name is not used | BR-U4-47 | 1 |
| UT-A-25 | A percentage cell is never matched | BR-U4-47 | 1 |
| UT-A-26 | The value stands in two columns of the same row: the row is returned with the confirmed year and no positions of a cell | BR-U4-47 | 1 |
| UT-A-27 | The positions that are returned cover exactly the characters of the row and of the cell in the stored text, also when the label of the row stands on the line before | BR-U4-47 | 1 |
| UT-A-28 | The line of the row stands twice in the passage: no row is returned | BR-U4-47 | 1 |
| UT-A-29 | The column cannot be confirmed and the value stands once in the passage as a whole number: only these characters are returned, with no claim about the row or the column | BR-U4-48 | 1 |
| UT-A-30 | Every row that `table_rows` returns for every passage of the test library is found again in the lines of the stored text | BR-U4-47 | 1 |
| UT-A-31 | All checks pass: the figure is located with the evidence ID, the row, and the cell | BR-U4-49 | 2 |
| UT-A-32 | A row with the same amount, year, and scale and another label is not located | BR-U4-43, BR-U4-49 | 2 |
| UT-A-33 | The amount stands only in the column of another year: not located | BR-U4-49 | 2 |
| UT-A-34 | No scale note, two scale words, or a word that is not thousands, millions, or billions: not located; a per-share figure needs no scale | BR-U4-49 | 2 |
| UT-A-35 | Another amount: not located; a payment printed in brackets matches its filed value | BR-U4-49 | 2 |
| UT-A-36 | A row that would match, in a report of another company or of another source year, is never read | BR-U4-49 | 2 |
| UT-A-37 | Two rows pass every check: the first one in the order of the report is returned and the count is 2 | BR-U4-49 | 2 |
| UT-A-38 | The document holds every passage of the report once and in order; taking the tags away and unescaping gives back each stored text exactly; there is no page number | BR-U4-4, BR-U4-36, BR-U4-51 | 1 |
| UT-A-39 | Stored text with `<script>`, `&`, quotation marks, and `onload=` is shown as text; the page has no `script`, `iframe`, `form`, `img`, `link`, `a`, `object`, or `embed` element and no event attribute | BR-U4-37, BR-U4-103, BR-U4-104 | 1 |
| UT-A-40 | Each passage has the anchor `p-` plus its evidence ID and each section `s-` plus its number; no anchor is used twice; the cited passage carries the class of the target | BR-U4-44 | 1 |
| UT-A-41 | The mark wraps exactly the characters between the positions, also when they cross a line break of the passage | BR-U4-38, BR-U4-51 | 1 |
| UT-A-42 | The row and the cell are marked and no other row changes | BR-U4-51 | 1 |
| UT-A-43 | The answer has the content type and the security headers of the rules; `frame-ancestors` names the address of the page from the settings | BR-U4-37 | 1 |
| UT-A-44 | Zoom and fit change only values of the style; a zoom that is not in the list is refused | BR-U4-121 | 2 |
| UT-A-45 | The search words are marked in every passage that holds them, with the case ignored; the stored characters are unchanged | BR-U4-120 | 2 |
| UT-A-46 | The sections come in the order of the library and the passages by position; the counts and the first evidence ID of each section are right | BR-U4-35, BR-U4-40 | 1 |
| UT-A-47 | A second request for a report reads no store again; the cache never holds more reports than its limit | BR-U4-40 | 1 |
| UT-A-48 | Hits come only from the report; at most 50; the positions of each piece of text are right; the case is ignored | BR-U4-120 | 2 |
| UT-A-49 | Each cited ID gets its kind from its pattern, with the ticker, the fiscal year, the report to open, and the section or label | BR-U4-24, BR-U4-57 | 1 |
| UT-A-50 | Each quote gets its positions, or none when the words are not found | BR-U4-24 | 1 |
| UT-A-51 | A row of a quoted figure gets its row and cell, or its characters, or nothing; a row of a filed figure or of a calculation gets no mark | BR-U4-24, BR-U4-48 | 1 |
| UT-A-52 | A cited calculation gets its operation, formula, result, unit, year, and operands with their sources; a calculation that is an operand of another one is included | BR-U4-24, BR-U4-58 | 1 |
| UT-A-53 | With no evidence record (the conversation was cleared) the calculations are left out, `complete` is false, and nothing fails | BR-U4-25, BR-U4-33, BR-U4-58 | 1 |
| UT-A-54 | A cited ID that the library does not hold is marked `found` false | BR-U4-25 | 1 |
| UT-A-55 | Building the sources changes no field of the answer | BR-U4-3, BR-U4-25 | 1 |
| UT-A-56 | `build_runtime` opens the library read-only, builds one service with the registry it returns, uses `new_checkpointer`, and gives the key, the base URL, and the SEC contact string to the run log as secrets | BR-U4-1, BR-U4-2, BR-U4-9, BR-U4-100, BR-U4-102 | 1 |
| UT-A-57 | A missing library, a library with no company, a missing or empty index, and another embedding model each give their problem code and no service; nothing is created on disk | BR-U4-10 | 1 |
| UT-A-58 | `create_app()` with wrong settings raises `SettingsError`, which names variables and no value | BR-U4-13 | 1 |
| UT-A-59 | Static check: no module of U4 imports `langchain.agents`, defines a tool, or holds a system prompt | BR-U4-1, BR-U4-109 | 1 |
| UT-A-60 | Static check: `api`, `evaluation`, `runtime`, and `launcher` import nothing of `ui`; nothing of U0 to U3 imports U4 | BR-U4-2, BR-U4-6 | 1 |
| UT-A-61 | Static check: the third-party imports of U4 are only fastapi, starlette, pydantic, httpx, and streamlit; no PDF library, no `st.pdf`, no `EdgarClient`, no `requests` | BR-U4-4, BR-U4-5, BR-U4-39 | 1 |
| UT-A-62 | Static check: the code of U4 has no `eval(`, `exec(`, `compile(`, no `pickle`, no `.execute(`, and no `async def` | BR-U4-8 | 1 |
| UT-A-63 | Static check: no source file of U4 holds the name or the ticker of a company of the test library, of the local library, or of FR-1.2 | BR-U4-7 | 1 |

### 11.2 IT-A: Integration Tests of the Endpoints

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| IT-A-01 | `GET /api/health` on the test library: status `ok`, the numbers of companies and reports, the date of the library; no model call | BR-U4-12 | 1 |
| IT-A-02 | For each problem of the start, the health answer has status `degraded`, the code, the message, and the way to recover | BR-U4-10, BR-U4-12 | 1 |
| IT-A-03 | No answer of any endpoint, with or without an error, holds the key, the base URL, the SEC contact string, or a path of the laptop | BR-U4-18, BR-U4-100 | 1 |
| IT-A-04 | `GET /api/companies` returns every company of the library by name, each with its fiscal years newest first, with label and end date | BR-U4-34 | 1 |
| IT-A-05 | Without a library the endpoint answers 503 `LIBRARY_NOT_READY` with the command that builds the library | BR-U4-11 | 1 |
| IT-A-06 | A question gives status 200 and `application/x-ndjson`; every line is one JSON object; step lines come first and exactly one answer line is last | BR-U4-20, BR-U4-21, BR-U4-22 | 1 |
| IT-A-07 | The steps of the step lines equal the steps of the final line, in the same order | BR-U4-21 | 1 |
| IT-A-08 | A question of wrong length, no year, four years, a repeated year, or a ticker of the wrong form gets 422 `VALIDATION_ERROR`; no stream starts and the model is not called | BR-U4-15, BR-U4-72 | 1 |
| IT-A-09 | A company that is not in the library gets 404 `TICKER_NOT_FOUND`; the model is not called | BR-U4-16 | 1 |
| IT-A-10 | A year that the company does not have gets 404 `YEAR_NOT_AVAILABLE`; the model is not called | BR-U4-16 | 1 |
| IT-A-11 | With a problem of the library or of the index a question gets 503 `LIBRARY_NOT_READY` | BR-U4-11 | 1 |
| IT-A-12 | A failure of the model after its retries gives status 200 and a last line `error` with the code, the message, and the steps so far; there is no answer line | BR-U4-22, BR-U4-26 | 1 |
| IT-A-13 | A second question with the returned ID continues the conversation; a question with another selection gets another ID | BR-U4-28, BR-U4-29 | 1 |
| IT-A-14 | A second request for a conversation that is busy ends with the error line `CONVERSATION_BUSY`, and the first question still gets its answer | BR-U4-32 | 1 |
| IT-A-15 | The answer line carries `sources` with the kind of each citation, the positions of a quote, and the details of a calculation | BR-U4-24 | 1 |
| IT-A-16 | The `answer` of the line equals the `CheckedAnswer` of the service field for field | BR-U4-3, BR-U4-23 | 1 |
| IT-A-17 | Closing the generator of the stream after the first line closes the iterator of `ask`: the run log has one line with the status cancelled and the conversation is free for the next question | BR-U4-27, BR-U4-123 | 1 |
| IT-A-18 | A failure in the code of the API while the stream runs gives a last line `error` with `INTERNAL_ERROR`; a failure while the sources are built still delivers the answer, with `complete` false | BR-U4-19, BR-U4-25 | 1 |
| IT-A-19 | `DELETE` answers 204 for a known and for an unknown ID; the next question with the old ID gets a new conversation | BR-U4-30 | 1 |
| IT-A-20 | `GET /api/evidence/{id}` returns the passage with the name of the company, the label of the year, the section with its title, the text, and the filing URL | BR-U4-41, BR-U4-53 | 1 |
| IT-A-21 | An unknown evidence ID gets 404 `EVIDENCE_NOT_FOUND`; an ID of the wrong form gets 422 | BR-U4-55 | 1 |
| IT-A-22 | The context endpoint returns the passage before and the passage after; the first passage of a section has none before and the last none after | BR-U4-54 | 1 |
| IT-A-23 | `GET /api/figures/{id}` returns the filed label, the name of the line item, the year, the value as filed, the unit, the period, the source report with its label, and the filing URL; for a figure of an earlier year filed in a later report the source report is the later one | BR-U4-50, BR-U4-56 | 1 |
| IT-A-24 | An unknown figure ID gets 404 `FIGURE_NOT_FOUND`; an ID of the wrong form gets 422 | BR-U4-55 | 1 |
| IT-A-25 | `GET /api/reports/{ticker}/{fiscal_year}` returns the facts of the report and its sections in order | BR-U4-35 | 1 |
| IT-A-26 | An unknown company gets `TICKER_NOT_FOUND` and a year without a report gets `YEAR_NOT_AVAILABLE` | BR-U4-16, BR-U4-35 | 1 |
| IT-A-27 | The document endpoint returns the page of a report; with a mark it returns the marked page; positions outside the passage get 422; an evidence ID of another report gets 404 | BR-U4-38 | 1 |
| IT-A-28 | The location endpoint returns the place of a figure that passes the checks and `located` false for one that does not; the figure card is the same in both cases | BR-U4-49 | 2 |
| IT-A-29 | The search endpoint returns the hits of the open report and refuses a text that is too short or too long | BR-U4-120 | 2 |
| IT-A-30 | No request changes the library file (its hash is the same before and after all requests), and a write through the connection of the backend fails | BR-U4-9, BR-U4-102 | 1 |
| IT-A-31 | No answer carries a CORS header, also not for a request with an `Origin` or for a preflight | BR-U4-14 | 1 |
| IT-A-32 | `/docs`, `/redoc`, and `/openapi.json` answer `NOT_FOUND` in the one error shape | BR-U4-104 | 1 |
| IT-A-33 | With a problem of the index only, the reading endpoints still answer and questions are refused | BR-U4-11 | 1 |

### 11.3 UT-P: Unit Tests of the Page State and of the Client

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| UT-P-01 | Ticking and unticking years of one company gives the selection in ascending order and the mode | BR-U4-62, BR-U4-63 | 1 |
| UT-P-02 | A tick in another company makes that company the selection with that one year | BR-U4-61 | 1 |
| UT-P-03 | A fourth tick is refused, the tick is taken back, and the message of the rule is set | BR-U4-62 | 1 |
| UT-P-04 | A change of the selection keeps the turns, adds the note, forgets the conversation ID, and names the old ID for clearing | BR-U4-29, BR-U4-67 | 1 |
| UT-P-05 | Opening a report changes only the active document and its history | BR-U4-68 | 1 |
| UT-P-06 | The first tick opens that report when no document is open, and never later | BR-U4-69 | 1 |
| UT-P-07 | A click on a citation sets the target and the card and pushes the place before on the history; the selection and the conversation ID are the same | BR-U4-68 | 1 |
| UT-P-08 | Back restores the document and the place before; with an empty history nothing changes; the history keeps at most 20 places | BR-U4-70 | 1 |
| UT-P-09 | Clear empties the turns and the conversation ID and keeps the selection, the document, and the card | BR-U4-30 | 1 |
| UT-P-10 | An answer with another conversation ID than the one sent, with no change of the selection, adds the note that earlier turns are not used | BR-U4-28, BR-U4-31 | 1 |
| UT-P-11 | Sending sets the busy flag and the pending question; the final line or a failure clears both | BR-U4-32, BR-U4-85 | 1 |
| UT-P-12 | The function that names the state of the page returns each of the ten states for its conditions, and exactly one state for any input | BR-U4-91 | 1 |
| UT-P-13 | The citations of a turn are numbered by first appearance, and one ID has one number in the whole turn | BR-U4-75 | 1 |
| UT-P-14 | The document address is built from the target: path, marks, and fragment; a second click on the same citation gives an address that differs in its counter | BR-U4-76 | 1 |
| UT-P-15 | Static check: the `ui` package imports nothing of `reporttrace` except `reporttrace.api.schemas` and its own modules | BR-U4-6, BR-U4-99 | 1 |
| UT-P-16 | Static check: the view modules of the page never turn a value of an answer or of a card into a number (no `float(`, `Decimal(`, `round(`, and no arithmetic on such a value) | BR-U4-60, BR-U4-88 | 1 |
| UT-P-17 | Every fixed text of `ui/texts.py` is English text in plain characters | BR-U4-79 | 1 |
| UT-P-18 | `BackendClient.ask` yields each event when its line arrives: with a transport that sends the lines one by one, the first event is received before the last line is sent | BR-U4-81 | 1 |
| UT-P-19 | A refused connection and a timeout raise `BackendUnavailable` | BR-U4-92, BR-U4-97 | 1 |
| UT-P-20 | An error answer raises `BackendError` with the code and the message of the backend; a body of another form gives the general message | BR-U4-94 | 1 |
| UT-P-21 | A line that is not a valid event, or a stream that ends without a final line, raises `BackendError` with the code `BAD_RESPONSE` | BR-U4-96 | 1 |
| UT-P-22 | The client reads the address of the backend from `REPORTTRACE_BACKEND_URL`, uses `http://127.0.0.1:8000` without it, and refuses an address that is not on this laptop | BR-U4-99, BR-U4-101 | 1 |
| UT-P-23 | The client sets a short limit for connecting and no overall limit for the stream | BR-U4-97 | 1 |

### 11.4 PT: Tests of the Page

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| PT-01 | The page loads and the Report Library lists the companies of the library | BR-U4-34, BR-U4-61, BR-U4-71 | 1 |
| PT-02 | With another test library the page lists the companies and years of that library; nothing on the page comes from code | BR-U4-7 | 1 |
| PT-03 | An open company shows its reports newest first, each with its label and end date | BR-U4-34, BR-U4-64 | 1 |
| PT-04 | The search box keeps the companies whose name or ticker holds the text, with the case ignored | BR-U4-61 | 1 |
| PT-05 | State 1: nothing ticked, the welcome text in the viewer, the input locked with the hint | BR-U4-65, BR-U4-91 | 1 |
| PT-06 | State 2: after the last tick is removed the input is locked with the hint and the earlier turns stay | BR-U4-65, BR-U4-91 | 1 |
| PT-07 | One tick shows Single-Year and two or three show Comparison, in the header and in the assistant | BR-U4-63 | 1 |
| PT-08 | Two years that are not next to each other can be ticked, and both are sent with the question | BR-U4-62 | 1 |
| PT-09 | The header and the line `Using` show the company and the ticked years | BR-U4-66 | 1 |
| PT-10 | An answer shows the four parts in the order of FR-3.7 with their English headings | BR-U4-73 | 1 |
| PT-11 | A part with no content is still shown and says so; the last part says `Nothing is missing.` | BR-U4-73 | 1 |
| PT-12 | The figures table has the columns of the rules; each value is the `display_value` character for character; the source report is named; a quoted figure and a value based on a quoted number are marked as such | BR-U4-60, BR-U4-74 | 1 |
| PT-13 | Every sentence, figure row, quote, and comparison cell has its citation controls | BR-U4-75 | 1 |
| PT-14 | Notes, gaps, and the note of the limit are shown in full, as the answer gives them | BR-U4-77 | 1 |
| PT-15 | State 8: an answer whose scope is outside the reports shows its note, its gap list, and its suggestions, and nothing else | BR-U4-78 | 1 |
| PT-16 | A click on a suggested question sends it as the next question | BR-U4-78 | 1 |
| PT-17 | The steps of a turn are listed in order with their answer and are still there after a second question | BR-U4-82 | 1 |
| PT-18 | A turn drawn from the final line alone shows all its steps | BR-U4-22, BR-U4-83 | 1 |
| PT-19 | A tool error, a second attempt, and a reached limit each have their own marker; a kind the page does not know is shown as a normal step | BR-U4-84 | 1 |
| PT-20 | The page draws exactly as many steps as step lines arrived, and no percentage | BR-U4-21, BR-U4-81, BR-U4-84 | 1 |
| PT-21 | An error line gives an error box with the message of the backend and the steps so far, and none of the four parts | BR-U4-3, BR-U4-26, BR-U4-95 | 1 |
| PT-22 | A question of more than 1,000 characters or of white space only is not sent, and the reason is shown | BR-U4-72 | 1 |
| PT-23 | While the busy flag is set, the input, the tick boxes, the citations, and the Clear control are drawn disabled | BR-U4-32, BR-U4-85 | 1 |
| PT-24 | Clear Conversation calls `DELETE` for the conversation and empties the chat; the selection and the document stay | BR-U4-30 | 1 |
| PT-25 | After a change of the selection the earlier turns stay with their own label, and the note stands between them and the next turn | BR-U4-67 | 1 |
| PT-26 | A click on a citation of a quote opens the report of the passage; the card shows company, year, section, evidence ID, and link; the address of the frame has the anchor and the positions of the quote | BR-U4-44, BR-U4-52, BR-U4-53, BR-U4-76 | 1 |
| PT-27 | A click on a citation of a passage with no quote gives an address with the anchor and no positions, and the card says that the passage is shown whole | BR-U4-44 | 1 |
| PT-28 | When the sources give no positions for a quote, the card says that the words could not be marked | BR-U4-43, BR-U4-53 | 1 |
| PT-29 | A citation of a quoted figure opens a passage card; the address has the row and the cell when the sources give them, and the card says what was confirmed | BR-U4-48, BR-U4-57 | 1 |
| PT-30 | A citation of a filed figure opens the figure card with label, year, value, unit, period, source report, and link; the viewer does not move when no place was located, and the card says so | BR-U4-50, BR-U4-56, BR-U4-76 | 1 |
| PT-31 | A citation of a calculation opens the calculation card with formula, result, and operands; a click on an operand opens its own card | BR-U4-58, BR-U4-76 | 1 |
| PT-32 | The selection and the conversation ID are the same before and after any click on a citation or on a report | BR-U4-68 | 1 |
| PT-33 | In a comparison a citation of the other year opens the report of that year | BR-U4-89 | 1 |
| PT-34 | A citation of a turn that was answered for another selection still opens its source | BR-U4-90 | 1 |
| PT-35 | Back restores the document and the place that were open before the click | BR-U4-70 | 1 |
| PT-36 | When the backend answers `EVIDENCE_NOT_FOUND`, the card says `Evidence not found` and the page shows no exception | BR-U4-55, BR-U4-94 | 1 |
| PT-37 | On request the card shows the passage before and the passage after | BR-U4-54 | 1 |
| PT-38 | The card offers one plain line with the source details and the link, in a block that can be copied | BR-U4-59 | 1 |
| PT-39 | The card and the toolbar link to the stored filing URL; a URL that does not start with `https://www.sec.gov/` is shown as text and not as a link | BR-U4-41 | 1 |
| PT-40 | The card shows the text of the passage with its highlight by itself, also when the frame is switched off | BR-U4-52, BR-U4-98 | 1 |
| PT-41 | With the viewer mode `text` the viewer shows the cited passage and its neighbours with Streamlit elements and draws no frame | BR-U4-98 | 1 |
| PT-42 | A click on the name of a report opens it; the report is marked as being read; the selection is unchanged | BR-U4-68 | 1 |
| PT-43 | The section list holds the sections in order with their titles; a choice, Previous, and Next set the anchor of the section | BR-U4-42 | 1 |
| PT-44 | The viewer names the company, the form, and the fiscal year with its end date, and says that the text is shown as stored in the library | BR-U4-41, BR-U4-42 | 1 |
| PT-45 | The tabs show the fiscal years of the company of the open document; a switch changes the document only | BR-U4-42, BR-U4-68 | 1 |
| PT-46 | The comparison has one column for each ticked year, the status of each row in words, the text `Nothing found for this year.` in an empty cell, and the year on every citation | BR-U4-86, BR-U4-87 | 1 |
| PT-47 | Figure rows with the same label share one row with a column for each year; rows with other labels stay apart; every value is the string that the backend sent | BR-U4-60, BR-U4-88 | 1 |
| PT-48 | State 9: when the health request fails the page shows the message and Retry, locks the input, keeps the turns, and shows no exception | BR-U4-92 | 1 |
| PT-49 | State 10: for each problem of the health answer the page shows the reason and the way to recover and locks the input; when the library can be read it is still listed | BR-U4-93 | 1 |
| PT-50 | An error answer of a card or of a report request is shown in its place with the message of the backend | BR-U4-94 | 1 |
| PT-51 | A stream that breaks before the final line ends the turn with the message of the rule and the steps so far, and the page unlocks | BR-U4-96 | 1 |
| PT-52 | When the backend answers with another conversation ID, the note that earlier turns are not used is shown | BR-U4-31 | 1 |
| PT-53 | Every heading, label, hint, and message that the page draws is one of the English texts of `ui/texts.py` | BR-U4-79 | 1 |
| PT-54 | Answer text and passage text that look like markup, or that hold dollar signs, are drawn as text | BR-U4-80, BR-U4-103 | 1 |
| PT-55 | A search lists the hits of the open report and a click opens the hit | BR-U4-120 | 2 |
| PT-56 | Zoom and fit change the address of the frame and nothing else | BR-U4-121 | 2 |
| PT-57 | Enlarge changes the widths of the two columns and back | BR-U4-122 | 2 |
| PT-58 | Stop ends a running question; the turn says that it was stopped; the next question works | BR-U4-123 | 2 |

### 11.5 UT-E: Unit Tests of the Evaluation

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| UT-E-01 | A valid set is read into `EvalQuestion` objects with every field | BR-U4-105 | 1 |
| UT-E-02 | The loader names the place of each mistake: a repeated ID, an unknown kind, a follow-up of an unknown question, an expected figure without a value, the same member as author and checker | BR-U4-105, BR-U4-106 | 1 |
| UT-E-03 | A question without a checker is loaded, counted as not verified, and listed in the report | BR-U4-106 | 1 |
| UT-E-04 | The report of the loader gives the number of questions of each kind against 10, 8, 6, and 6, and says which kind is short | BR-U4-107 | 1 |
| UT-E-05 | A set marked as test data makes every output say that it is test data and not an evaluation result | BR-U4-108 | 1 |
| UT-E-06 | Quote accuracy from constructed results: all quotes match; one does not; no quote at all gives `not available` | BR-U4-108, BR-U4-111 | 1 |
| UT-E-07 | Figure accuracy: a filed figure by the stored value of its ID; a calculation by its recorded result at the precision of the expected value; a quoted figure by its characters; a right value for the wrong year is wrong | BR-U4-111 | 1 |
| UT-E-08 | Retrieval: a passage from the expected item counts; a passage from a note counts for its item (D8); a question without expected sections is left out | BR-U4-111 | 1 |
| UT-E-09 | Honest gaps: an answer with no supported statement and a gap or a scope outside the reports counts (D9); an answer that states a fact does not | BR-U4-111 | 1 |
| UT-E-10 | Answer quality from final ratings; a disputed question is marked; with a rating missing or a disagreement open the value is `not available` with the count | BR-U4-108, BR-U4-112 | 1 |
| UT-E-11 | The median of the seconds of the single-year questions and of the comparison questions, for odd and even counts | BR-U4-111 | 1 |
| UT-E-12 | A question that ended with an error counts as failed in each of its metrics and is listed with its code | BR-U4-111 | 1 |
| UT-E-13 | The two rating sheets are written without ratings; reading refuses a rating that is not `correct`, `partly`, or `wrong` | BR-U4-112 | 1 |
| UT-E-14 | Equal ratings are final; different ratings need the adjudication sheet; an adjudicated question is marked disputed | BR-U4-112 | 1 |
| UT-E-15 | The report holds every metric with its target and `met`, `missed`, or `not available`, the list of missed questions with the facts the script knows, the group of the regression scenarios, the facts of the run, the names of authors and checkers, and the banner for an incomplete evaluation | BR-U4-106, BR-U4-107, BR-U4-108, BR-U4-113 | 1 |
| UT-E-16 | A regression scenario with no question, or whose company is not in the library, is listed as `Not run` with its reason | BR-U4-113, BR-U4-114 | 1 |
| UT-E-17 | `reporttrace-eval run` without the flag prints the number of questions and stops before the first model call; with `--ids` or `--kind` only that part is selected | BR-U4-110 | 1 |
| UT-E-18 | The files of a run are written under the data folder in a folder named by the time of the run, and no file of the repository is changed | BR-U4-115 | 1 |

### 11.6 IT-E: Integration Tests of the Evaluation

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| IT-E-01 | The runner answers the fixture questions with the scripted model on the test library: each result has the answer, the seconds, the retrieved sections from the evidence record, and its quotes checked; a follow-up uses the conversation of its parent | BR-U4-109, BR-U4-111 | 1 |
| IT-E-02 | An error event is kept in its result and the run goes on with the next question | BR-U4-111 | 1 |
| IT-E-03 | A question for a company or a year that the library does not hold is not sent; its result says `Not run` with the reason | BR-U4-114 | 1 |

### 11.7 UT-L: Unit Tests of the Launcher

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| UT-L-01 | The two commands use the running interpreter, `-m uvicorn` with the factory and `-m streamlit run` with the path of the page, the address `127.0.0.1`, the ports of the settings, usage statistics off, and no shell | BR-U4-14, BR-U4-104, BR-U4-117 | 1 |
| UT-L-02 | The environment of the page has `REPORTTRACE_BACKEND_URL` and none of `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `SEC_USER_AGENT` | BR-U4-99 | 1 |
| UT-L-03 | With wrong settings the launcher prints the names of the variables, starts no process, and returns 1 | BR-U4-13, BR-U4-116 | 1 |
| UT-L-04 | With a taken port the launcher names the port, starts no process, and returns 1 | BR-U4-116 | 1 |
| UT-L-05 | The launcher starts the page only after the health request answers; when the time limit passes or the backend ends first, it stops the backend, says why, and returns 1 | BR-U4-116 | 1 |
| UT-L-06 | With a health answer that reports a problem the launcher prints its message and its way to recover and still starts the page | BR-U4-119 | 1 |
| UT-L-07 | On Ctrl+C both processes are stopped and the launcher returns 0 | BR-U4-118 | 1 |
| UT-L-08 | When one process ends by itself the other is stopped and the launcher returns 2 | BR-U4-118 | 1 |
| UT-L-09 | A process that does not end after the request is ended by force after the wait | BR-U4-118 | 1 |
| UT-L-10 | `pyproject.toml` still names the three commands, and `reporttrace` and `reporttrace-eval` point to functions that exist | BR-U4-117 | 1 |

### 11.8 AT-U4: Offline Acceptance Tests on the Local Library

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| AT-U4-01 | The API lists exactly the companies and fiscal years that the local library holds | BR-U4-7 | 1 |
| AT-U4-02 | For every report of the local library the document holds every passage once, in order, with every character as stored | BR-U4-36 | 1 |
| AT-U4-03 | For passages of every report, words cut from the stored text are found at their exact positions, and the marked characters in the document are these words | BR-U4-45 | 1 |
| AT-U4-04 | Every table row that U3 reads in every passage of the local library is found again in the lines of the stored text | BR-U4-47 | 1 |
| AT-U4-05 | With the scripted model and the real tools, a question on a real report gives an answer whose citations open real passages, and each document address returns a page with the anchor of the citation | BR-U4-24 | 1 |
| AT-U4-06 | Every row that the location rule returns for the figures of the local library passes the checks when they are checked again one by one, and the report of the row is the source report of the figure | BR-U4-49 | 2 |

### 11.9 MV: Manual Verification

These checks are done by a person in the run verification of the Code Generation stage and recorded with the date, the system, the browser, and the result. Until then nothing in this list is claimed as verified.

| ID | Test | Rules | P |
| --- | --- | --- | --- |
| MV-1 | Three areas under the header at 1440x900 and 1920x1080; each area scrolls by itself; the library collapses and opens | BR-U4-71 | 1 |
| MV-2 | The frame loads the document; a click on a citation moves it to the passage; the mark is visible; a second click on the same citation moves it again | BR-U4-98 | 1 |
| MV-3 | The steps appear one by one while the agent works, and the input is locked until the answer is there | BR-U4-81 | 1 |
| MV-4 | The checks above in Chrome and Edge on Windows and in Safari and Chrome on macOS | BR-U4-71 | 1 |
| MV-5 | Closing the browser tab during a question: the backend logs the question as cancelled and accepts the next one | BR-U4-27 | 1 |
| MV-6 | `uv run reporttrace` starts both processes on `127.0.0.1` and Ctrl+C stops both, on Windows 11 and on macOS | BR-U4-117, BR-U4-118 | 1 |
| MV-7 | The Evidence Card shows the marked words with the tint, the source line has a copy control, and the link opens the filing on sec.gov in a new tab | BR-U4-53 | 1 |
| MV-8 | The network view of the browser shows requests only to `127.0.0.1`, apart from a link to sec.gov that the user clicks | BR-U4-39, BR-U4-101, BR-U4-104 | 1 |

## 12. Traceability of the Acceptance Criteria

### 12.1 The 31 Acceptance Criteria Assigned to U4

| Criterion | Text | Rules | Tests |
| --- | --- | --- | --- |
| US-2.1 AC1 | The panel lists every company; exactly one is picked | BR-U4-34, BR-U4-61 | IT-A-04, PT-01, PT-03, PT-04, UT-P-02 |
| US-2.1 AC2 | Each fiscal year shows its own label and end date | BR-U4-34, BR-U4-64 | IT-A-04, PT-01, PT-03 |
| US-2.1 AC3 | One year gives a single-year answer; two or three give a comparison | BR-U4-63 | PT-07, UT-P-01 |
| US-2.1 AC4 | Any two years can be ticked, including years not next to each other | BR-U4-16, BR-U4-62 | IT-A-09, IT-A-10, IT-A-26, PT-08, UT-P-01, UT-P-03 |
| US-2.1 AC5 | No question can be sent while no year is ticked | BR-U4-15, BR-U4-65 | IT-A-08, PT-05, PT-06, UT-A-01, UT-A-02, UT-A-03 |
| US-2.1 AC8 | The selection is always visible next to the chat | BR-U4-66 | PT-09 |
| US-2.2 AC1 | Earlier questions and answers stay on the page | BR-U4-67 | PT-25, UT-P-04 |
| US-2.2 AC2 | A visible note marks where the selection changed | BR-U4-67 | PT-25, UT-P-04 |
| US-2.2 AC3 | Each earlier answer shows the selection it was based on | BR-U4-67 | PT-25, UT-P-04 |
| US-3.1 AC1 | The chat sits beside the panel; a question of 1 to 1,000 characters is accepted, others are refused with a reason | BR-U4-15, BR-U4-71, BR-U4-72 | IT-A-08, MV-1, MV-4, PT-01, PT-22, UT-A-01, UT-A-02, UT-A-03 |
| US-3.1 AC2 | Every answer has the four parts in order | BR-U4-73 | PT-10, PT-11 |
| US-3.1 AC7 | If the answering part is not running, the page shows a clear message | BR-U4-92 | PT-48, UT-P-19 |
| US-3.1 AC8 | Median time for one year is at most 30 seconds, as measured by the evaluation | BR-U4-111 | IT-E-01, IT-E-02, UT-E-06, UT-E-07, UT-E-08, UT-E-09, UT-E-11, UT-E-12 |
| US-3.1 AC9 | The page, questions, and answers are in English | BR-U4-79 | PT-53, UT-P-17 |
| US-3.2 AC3 | The page has a control to clear the conversation | BR-U4-30 | IT-A-19, PT-24, UT-P-09 |
| US-4.1 AC3 | The steps stay visible with their answer after later questions | BR-U4-82 | PT-17 |
| US-4.2 AC1 | Each step appears while the chatbot is still working | BR-U4-20, BR-U4-21, BR-U4-81 | IT-A-06, IT-A-07, MV-3, PT-20, UT-A-04, UT-P-18 |
| US-4.2 AC2 | The steps stay with the answer in order | BR-U4-21, BR-U4-82 | IT-A-06, IT-A-07, PT-17, PT-20 |
| US-4.2 AC3 | If this story is cut, US-4.1 still holds | BR-U4-22, BR-U4-83 | IT-A-06, IT-A-12, PT-18 |
| US-5.1 AC2 | The answer shows the years side by side: changed, same, only in some years | BR-U4-86 | PT-46 |
| US-5.1 AC3 | Every citation in a comparison shows its fiscal year | BR-U4-87 | PT-46 |
| US-5.1 AC6 | Median time for a comparison is at most 60 seconds, as measured by the evaluation | BR-U4-111 | IT-E-01, IT-E-02, UT-E-06, UT-E-07, UT-E-08, UT-E-09, UT-E-11, UT-E-12 |
| US-7.1 AC2 | The card shows the passage with the quoted words highlighted, the company, year, section, and sec.gov link | BR-U4-45, BR-U4-53 | AT-U4-03, IT-A-20, MV-7, PT-26, PT-28, UT-A-12, UT-A-13, UT-A-14, UT-A-15, UT-A-16, UT-A-17 |
| US-7.1 AC3 | On request, the card shows the passages just before and just after | BR-U4-54 | IT-A-22, PT-37 |
| US-7.1 AC4 | The source details can be copied into a research note | BR-U4-59 | PT-38 |
| US-7.1 AC6 | A citation to a missing passage shows "evidence not found" instead of a crash | BR-U4-55 | IT-A-21, IT-A-24, PT-36 |
| US-7.2 AC1 | The figure card shows the label, year, value, unit, period, and filing link | BR-U4-56 | IT-A-23, PT-30 |
| US-7.2 AC2 | For an earlier-year figure, the card names the report the value came from | BR-U4-56, BR-U4-74 | IT-A-23, PT-12, PT-30 |
| US-7.2 AC3 | The details and link can be copied into a research note | BR-U4-59 | PT-38 |
| US-7.2 AC4 | A citation of a quoted figure opens a passage card | BR-U4-24, BR-U4-57 | AT-U4-05, IT-A-15, PT-29, UT-A-49, UT-A-50, UT-A-51, UT-A-52 |
| US-8.2 AC4 | When nothing is missing, the part is still shown and says so | BR-U4-73 | PT-10, PT-11 |

### 12.2 Criteria of Other Units That U4 Displays

The unit named in brackets implements and tests the criterion; U4 tests only that the page shows the result.

| Criterion | Text | Rules | Tests |
| --- | --- | --- | --- |
| US-3.1 AC4 | At the limit of 10 steps, an answer is still shown with a note (U3; U4 shows the note) | BR-U4-77 | PT-14 |
| US-3.1 AC6 | If the AI service fails after its retries, an error with the steps so far is shown and no unchecked answer (U3; U4 shows it) | BR-U4-26, BR-U4-95 | IT-A-12, PT-21 |
| US-6.1 AC1 | Each figure shows its fiscal year, value, unit, and label as reported (U2; U4 shows them) | BR-U4-60, BR-U4-74 | PT-12, PT-47, UT-P-16 |
| US-6.1 AC2 | Rounded figures equal the reported value rounded to the precision shown (U2; U4 shows the string unchanged) | BR-U4-60, BR-U4-74 | PT-12, PT-47, UT-P-16 |
| US-6.1 AC5 | A figure found only in the text is a labelled quote, exactly as written (U2; U4 shows the label) | BR-U4-57, BR-U4-74 | PT-12, PT-29, UT-A-49 |
| US-6.2 AC1 | Each calculated value shows its formula and its input figures with their years (U2; U4 shows them) | BR-U4-58, BR-U4-74 | PT-12, PT-31, UT-A-52, UT-A-53 |
| US-7.1 AC5 | The sec.gov link opens the filing that contains the passage (U1; U4 puts the link on the card) | BR-U4-41 | IT-A-20, PT-39, PT-44 |
| US-9.1 AC3 | The response suggests related questions the reports can answer (U3; U4 shows them) | BR-U4-78 | PT-15, PT-16 |

### 12.3 The 20 Criteria of Change Request RC-4

RC-4 is proposed; the approval of the team is pending (G6). The criteria are designed and tested as if accepted, at the instruction of Xihe Xu. Criteria marked "(Should)" belong to priority 2.

| Criterion | Text | Rules | Tests |
| --- | --- | --- | --- |
| US-10.1 AC1 | A click on the name of a report opens that report in the viewer; the selection and the conversation are the same as before | BR-U4-68 | PT-32, PT-42, PT-45, UT-P-05, UT-P-07 |
| US-10.1 AC2 | The viewer names the company, the form, and the fiscal year with its end date, says that the text is shown as stored, and links to the filing on sec.gov | BR-U4-35, BR-U4-41, BR-U4-42 | IT-A-20, IT-A-25, IT-A-26, PT-39, PT-43, PT-44, PT-45, UT-A-46 |
| US-10.1 AC3 | The viewer lists the sections in order with their titles; a choice goes to the first passage of the section; previous and next move by section | BR-U4-35, BR-U4-42 | IT-A-25, IT-A-26, PT-43, PT-44, PT-45, UT-A-46 |
| US-10.1 AC4 | The document holds every stored passage exactly once, in order, with every character as stored; it has no page numbers | BR-U4-36 | AT-U4-02, UT-A-38 |
| US-10.1 AC5 | The viewer has one tab for each fiscal year of the company of the open report; a switch changes only the report shown | BR-U4-42, BR-U4-68 | PT-32, PT-42, PT-43, PT-44, PT-45, UT-P-05, UT-P-07 |
| US-10.1 AC6 | Report text that looks like markup is shown as text; the document runs no script and loads no outside resource | BR-U4-37 | UT-A-39, UT-A-43 |
| US-10.2 AC1 | A click on a citation of a passage opens the report, goes to the passage, marks it, and shows its evidence card | BR-U4-44, BR-U4-76 | PT-26, PT-27, PT-30, PT-31, UT-A-40, UT-P-14 |
| US-10.2 AC2 | For a quote, exactly the characters that the answer check compared are highlighted; when the words cannot be found again, nothing is highlighted and the card says so | BR-U4-45 | AT-U4-03, UT-A-12, UT-A-13, UT-A-14, UT-A-15, UT-A-16, UT-A-17 |
| US-10.2 AC3 | A quoted figure is marked at its row and year column only when one cell writes the value and the heading confirms the year; otherwise no claim about row or column | BR-U4-47, BR-U4-48 | AT-U4-04, PT-29, UT-A-19, UT-A-20, UT-A-21, UT-A-22, UT-A-23, UT-A-24, UT-A-25, UT-A-26, UT-A-27, UT-A-28, UT-A-29, UT-A-30, UT-A-51 |
| US-10.2 AC4 | A click on a citation changes neither the selection nor the conversation | BR-U4-68 | PT-32, PT-42, PT-45, UT-P-05, UT-P-07 |
| US-10.2 AC5 | In a comparison, a citation of another fiscal year opens the report of that year | BR-U4-89 | PT-33 |
| US-10.2 AC6 | A citation of an earlier answer still opens its source after the selection has changed | BR-U4-90 | PT-34 |
| US-10.2 AC7 | "Back" returns the viewer to the place that was open before the click | BR-U4-70 | PT-35, UT-P-08 |
| US-10.2 AC8 | When the viewer cannot show the document, the evidence card still shows the passage with its highlight | BR-U4-52, BR-U4-98 | MV-2, PT-26, PT-40, PT-41 |
| US-10.3 AC1 | A citation of a calculated value opens a card with the formula, the result, and each operand with its year and source; each operand opens its own card; the page computes nothing | BR-U4-24, BR-U4-58 | AT-U4-05, IT-A-15, PT-31, UT-A-49, UT-A-50, UT-A-51, UT-A-52, UT-A-53 |
| US-10.3 AC2 | (Should) A filed figure is located only when company, source report, year of the column, label of the row, unit and scale, and amount all agree | BR-U4-49 | AT-U4-06, IT-A-28, UT-A-31, UT-A-32, UT-A-33, UT-A-34, UT-A-35, UT-A-36, UT-A-37 |
| US-10.3 AC3 | When no place is located, the card says so and still shows the figure, its source report, and the link | BR-U4-50 | IT-A-23, PT-30 |
| US-10.4 AC1 | (Should) A search returns hits only from the open report; a click on a hit opens it with the words marked | BR-U4-120 | IT-A-29, PT-55, UT-A-45, UT-A-48 |
| US-10.4 AC2 | (Should) Changing the size of the text or fitting the page changes only the look of the document | BR-U4-121 | PT-56, UT-A-44 |
| US-10.4 AC3 | (Should) The viewer can be enlarged and restored | BR-U4-122 | PT-57 |

## 13. Integration With the Other Units

| Unit | What U4 calls | What U4 must not do |
| --- | --- | --- |
| U0 | `load_settings`, `Settings`, the entities and patterns of `domain.py` | Add a setting or an entity; read `.env` by itself; load `Settings` in the page |
| U1 | `open_library(read_only=True)`; the read methods of `CompanyStore`, `PassageStore`, `FigureStore`, `LibraryInfoStore`; `PassageIndex` only to give it to the service and to count | Write to the library or the index; run the ingestion; call the EDGAR client; write SQL |
| U2 | `normalise_quote`, `quote_in_passage`, `figure_quoted_in_passage`, `find_numbers`, `id_kind`, the read methods of `EvidenceRecord` | Call a tool; change a rule of the answer check; format or round a value again |
| U3 | `QuestionService.ask` and `clear`; `ConversationRegistry` (build it, `get`); `new_checkpointer`; `RunLogWriter`; the builders of `agent/models.py`; `table_rows`, `cells_with`, `names`, `content_words` | Build an agent; change the prompt or the middleware; write to a conversation; use a private name |

Contract tests of U4 fail when one of these names changes: UT-A-05, UT-A-06, UT-A-07, UT-A-18, UT-A-30.

Order of the work after the approval of this design (priority 1 first, by the answer to Question 16): the runtime and the reading endpoints; the questions endpoint with the stream and the sources; the document page and the marks; the page with library, viewer, cards, and assistant; the launcher; the evaluation tooling; then, only when all of this is built and tested, the features of priority 2.

## 14. What This Design Does Not Verify

| Not verified | Why | Where it is verified |
| --- | --- | --- |
| The look and the behaviour of the Streamlit page | No code of U4 exists. The static HTML prototype shows the intended look only | Page tests (PT) for content and state; MV-1 and MV-4 for the look |
| The frame: loading, jumping to the anchor, jumping again | Needs a real browser | MV-2; fallback of Section 5.4 |
| Live steps as seen by a person | `AppTest` and `TestClient` do not show time | UT-P-18 for the client; MV-3 |
| What the server does when a browser tab is closed during a question | `TestClient` does not model a lost connection | IT-A-17 for the wrapper; MV-5 |
| Ctrl+C on Windows 11 and on macOS | Signals differ between the systems | MV-6 |
| The product on the full library of 10 companies | That library is not on this laptop | The same code with `DATA_DIR` set to it; no code names a company (BR-U4-7) |
| Any real model call, any evaluation result | Not authorized in this stage | A run that Xihe Xu authorizes with a budget |
| The sketch against a built page | The hand-drawn sketch arrived on 2026-12-16T03:51:38Z and is compared with the design in `frontend-components.md` Section 12; a built page does not exist yet | Run verification |

## 15. Change DD-2 of 2026-12-16: the Layout of the Page

Decided by Xihe Xu on 2026-12-16T04:38:55Z, with the approval of this design. The layout is described in `frontend-components.md` Section 14 and in rule BR-U4-71 as revised (`business-rules.md` Section 22). The text above is kept. No flow of Sections 3 to 10 changes: the layout moves areas, not behaviour.

| Where | Before | After DD-2 |
| --- | --- | --- |
| Section 4.1, step 5 | "Draw the header, the Report Library, the Document Viewer, and the assistant" | Draw the top bar, the Report Library in the sidebar, the assistant in the left area, and the Document Viewer in the right area |
| Section 4.1, step 1 | "Set the page configuration and the style block" | The same; the page configuration also carries the wanted state of the sidebar, which the control "Report library" of the top bar changes |
| Section 5.3 | The toolbar and the frame stand in the middle area | They stand in the right area |
| Section 6 | "The report opens" | The report opens in the right area, beside the answer that holds the citation |

Tests that name the layout, as revised:

| ID | Test as revised | Rules | P |
| --- | --- | --- | --- |
| PT-01 | The page loads; the Report Library in the sidebar lists the companies of the library; the assistant is drawn in the first area of the main part and the viewer in the second | BR-U4-34, BR-U4-61, BR-U4-71 | 1 |
| PT-09 | The top bar and the line `Using` show the company, its ticker, and the ticked years | BR-U4-66 | 1 |
| PT-57 | Enlarge changes the proportion of the two areas and back | BR-U4-122 | 2 |
| PT-59 (new) | The control "Report library" of the top bar changes the wanted state of the sidebar from open to closed and back; nothing else of the state changes | BR-U4-71 | 1 |
| MV-1 | At 1440x900 and 1920x1080: the thin top bar; the assistant at the left with about 55% and the viewer at the right with about 45% of the main area; each area scrolls by itself; the library collapses and opens, from its own control and from the control of the top bar, and the main area takes the free width | BR-U4-71 | 1 |
| MV-4 | The checks above in Chrome and Edge on Windows and in Safari and Chrome on macOS; the look agrees with the reference prototype in colours, panels, and type | BR-U4-71 | 1 |

Total after the change: 223 tests; 215 automated (198 of priority 1, 17 of priority 2) and 8 manual. The traceability of Section 12 holds; PT-59 serves US-3.1 AC1 through BR-U4-71.
