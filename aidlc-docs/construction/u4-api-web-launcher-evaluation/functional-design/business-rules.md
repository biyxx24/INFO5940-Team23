# Business Rules: U4 API, Web Page, Launcher, and Evaluation

Each rule names the requirements it implements, the acceptance criteria it serves, and the planned tests that check it. The tests are listed with their text in `business-logic-model.md` Section 11. The column **P** is the priority of the answer to Question 16: 1 is Must, 2 is built only after every rule of priority 1 is built and tested.

**Decisions this design is built on.** Xihe Xu, acting owner of U4, answered the 17 questions of `u4-api-web-launcher-evaluation-functional-design-plan.md` on 2026-12-16T03:22:00Z. Where a rule names "Q" and a number, it means the answer to that question. DD-1 is the decision of the same message that removes every PDF feature. DC-1 and DC-2 are design changes approved by Xihe Xu as acting owner of U4; UC-9 is a change approved by Xihe Xu as owner of U3.

**Pending approvals.** Feature F12 (FR-12.1 to FR-12.11) and stories US-10.1 to US-10.4 are change request RC-4, proposed by Xihe Xu; the approval of the team is open (G6). The confirmation that Xihe Xu is the owner of U4 is open (G5). The earlier open items G2, G3, and G4 are unchanged. Section 21 lists them. No rule of this document records an approval of another member.

**Baseline.** The design is built on the code of U0 to U3 as it stands in the working tree on 2026-12-16 (HEAD `beec25f` plus the U3 code that is not committed yet). No file of U0 to U3 is changed by this design.

**Numbers.** 123 rules (118 of priority 1, 5 of priority 2) and 222 planned tests (214 automated, 8 manual).

---

## 1. Scope and Reuse

U4 shows what U1, U2, and U3 already do. It adds no second way to answer a question.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-1 | U4 builds no agent, defines no tool, and holds no system prompt. Every question is answered by the one `QuestionService` of U3, built once for the process. | FR-3.2, DC-2 | - | UT-A-56, UT-A-59 | 1 |
| BR-U4-2 | U4 uses of the other units only public names: of U0 `domain` and `settings`; of U1 `open_library` and the read methods of the stores and of `PassageIndex`; of U2 `normalise_quote`, `quote_in_passage`, `figure_quoted_in_passage`, `find_numbers`, `id_kind`, and the `EvidenceRecord` read methods; of U3 `QuestionService.ask` and `clear`, `ConversationRegistry`, `new_checkpointer`, `RunLogWriter`, the builders of `agent/models.py`, and `table_rows`, `cells_with`, `names`, `content_words` of `agent/tables.py`. It changes no file of U0 to U3 and never writes through any of these names, except the run log lines that U3 itself writes. | NFR-6.2, NFR-6.3, UC-9 | - | UT-A-06, UT-A-07, UT-A-56, UT-A-60 | 1 |
| BR-U4-3 | The user sees only an answer that passed the answer check of U2: the `CheckedAnswer` of the final answer event. The API changes no field of it, adds no sentence, and removes none. A question that ends with an error shows no answer at all. | FR-8.1, NFR-5.2 | - | IT-A-16, PT-21, UT-A-55 | 1 |
| BR-U4-4 | No PDF is produced, read, rendered, annotated, or shown, and no PDF library is used. The stored reports have no pages, so nothing in U4 names a page number or a coordinate on a page (decision DD-1). | FR-12.7, DD-1, NFR-6.5 | - | UT-A-38, UT-A-61 | 1 |
| BR-U4-5 | U4 uses only the packages that `pyproject.toml` already declares (fastapi, uvicorn, streamlit, httpx, pydantic) and the standard library. It uses nothing from the "Do NOT Use" table of `tech-env.md` and writes no JavaScript. | NFR-6.5, NFR-6.1, NFR-3.8 | - | UT-A-61 | 1 |
| BR-U4-6 | The layers go one way. The page reaches the backend only over HTTP and imports of the package only `reporttrace.api.schemas`. `api`, `evaluation`, `runtime`, and `launcher` import nothing of `ui`. | NFR-6.2 | - | UT-A-60, UT-P-15 | 1 |
| BR-U4-7 | No company, ticker, fiscal year, number of reports, financial number, evidence ID, or answer stands in the code or in a fixed text of U4. Everything that names a report comes from the library at run time. Another library is selected with `DATA_DIR` and the embedding settings, with no change of code. | FR-2.1, FR-1.2, Q15 | - | AT-U4-01, PT-02, UT-A-63 | 1 |
| BR-U4-8 | The code of U4 has no `eval`, `exec`, `compile`, and no `pickle`. It holds no SQL text: the library is read only through the stores of U1. The endpoints are plain `def` functions. | NFR-3.6, NFR-3.7, tech-env.md | - | UT-A-62 | 1 |

## 2. Backend Start and Health

The backend can start in a reduced state, so that the page can always explain what is wrong.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-9 | At its start the backend calls `build_runtime(settings)` once. It opens the library read-only and builds the stores, the two models, the index, the checkpointer, the conversation registry, the run log, and one `QuestionService`. All requests share them. The evaluation uses the same function. | NFR-3.7, NFR-6.3, DC-2 | - | IT-A-30, UT-A-56 | 1 |
| BR-U4-10 | A problem of the library does not stop the start. `build_runtime` reports it as a problem code: `LIBRARY_MISSING` (the library file is not there or cannot be opened), `LIBRARY_EMPTY` (no company), `INDEX_MISSING` (the index folder is not there or holds no passage), `EMBEDDING_MODEL_MISMATCH` (the index was built with another embedding model than the settings name). While checking, it creates no file and no folder. | NFR-7.4, NFR-5.1, Q10 | - | IT-A-02, UT-A-57 | 1 |
| BR-U4-11 | The reduced state has two levels. When the library can be read, every reading endpoint works. Questions are accepted only when there is no problem at all; otherwise `POST /api/questions` answers `LIBRARY_NOT_READY` with the first problem and its way to recover. A search index is never used with another embedding model than the one that built it. | NFR-7.4, Q10 | - | IT-A-05, IT-A-11, IT-A-33 | 1 |
| BR-U4-12 | `GET /api/health` always answers 200. It gives the status (`ok` or `degraded`), the three flags, whether questions are accepted, the numbers of companies and reports, the date the library was built, the two names of the embedding models, and for each problem its code, a fixed message, and the way to recover. It makes no model call. | NFR-7.4, NFR-5.3 | - | IT-A-01, IT-A-02 | 1 |
| BR-U4-13 | With a missing or wrong setting `create_app()` raises the `SettingsError` of U0, which names variables and never a value. The launcher shows it and starts nothing. | NFR-3.2 | - | UT-A-58, UT-L-03 | 1 |
| BR-U4-14 | The backend and the page bind to `127.0.0.1` only. The backend adds no CORS middleware and answers no preflight with an allow header. | NFR-3.1 | - | IT-A-31, UT-L-01 | 1 |

### 2.1 Problem Codes of the Start

The messages are fixed English sentences. The way to recover names commands and variables, never a value of a setting and never a path of the laptop.

| Code | When | Message | Way to recover | Reading endpoints | Questions |
| --- | --- | --- | --- | --- | --- |
| `LIBRARY_MISSING` | The library file is not there or cannot be opened as a library | The report library was not found. | Build it with `uv run reporttrace-ingest --tickers <TICKERS> --years 3`, or set `DATA_DIR` to the folder that holds the library, then start ReportTrace again. | 503 | 503 |
| `LIBRARY_EMPTY` | The library holds no company | The report library holds no report. | Run `uv run reporttrace-ingest` for at least one company, then start ReportTrace again. | Work (empty lists) | 503 |
| `INDEX_MISSING` | The index folder is not there, or the index holds no passage | The search index of the library was not found or is empty. | Run `uv run reporttrace-ingest` again; it builds the index. | Work | 503 |
| `EMBEDDING_MODEL_MISMATCH` | `LibraryInfoStore.matches_embedding_model` is false for the model that the settings name | The search index was built with another embedding model than the one in the settings. | Set `EMBEDDING_BACKEND` and `EMBEDDING_MODEL` to the model that built the library, or build the library again. | Work | 503 |

The health answer also gives the two model names (`library_embedding_model`, `configured_embedding_model`), which are not secrets, so that the user can see which setting to change. The order of the checks is the order of the table; the index is opened only when its folder exists, so the check creates nothing.

## 3. Validation and Errors

The codes, their HTTP status, and their fixed messages are in Section 3.1 below.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-15 | Every request is validated with Pydantic before any work is done: the question has 1 to 1,000 characters after stripping; the ticker, the evidence ID, the figure ID, and the conversation ID match their patterns; there are 1 to 3 different fiscal years between 1990 and 2100; every query parameter of the document and search endpoints has its type and its range. A request that fails gets 422 `VALIDATION_ERROR`. | NFR-3.3, FR-3.1, FR-7.5 | US-3.1 AC1, US-2.1 AC5 | IT-A-08, UT-A-01, UT-A-02, UT-A-03 | 1 |
| BR-U4-16 | Before the service is called, the backend checks the selection against the library: an unknown company gets `TICKER_NOT_FOUND`, a fiscal year without a report gets `YEAR_NOT_AVAILABLE`. Any 1 to 3 years that exist are accepted, also years that are not next to each other. The model is not called for a refused request. | NFR-3.3, FR-2.3, FR-2.4 | US-2.1 AC4 | IT-A-09, IT-A-10, IT-A-26 | 1 |
| BR-U4-17 | Every error of every endpoint, also for an unknown path and a wrong method, has the one shape `{"error": {"code": "...", "message": "..."}}`. Each code has one HTTP status. | NFR-5.1 | - | UT-A-08, UT-A-11 | 1 |
| BR-U4-18 | A message is a fixed English sentence. A validation message names the field and the reason and never repeats the value that was sent. No message, on any path, holds the text of an exception, a path of the laptop, a setting, the key, the base URL, or the SEC contact string. | NFR-5.1, NFR-3.2 | - | IT-A-03, UT-A-09, UT-A-10 | 1 |
| BR-U4-19 | An unexpected failure inside the API becomes `INTERNAL_ERROR`: status 500 before a stream starts, the final error line inside a stream. Only the type of the exception is logged. The user never sees a stack trace. | NFR-5.1, FR-3.6 | - | IT-A-18, UT-A-10 | 1 |

### 3.1 Error Codes

Codes of the API. Each has one HTTP status and one fixed message.

| Code | Status | Message | When |
| --- | --- | --- | --- |
| `VALIDATION_ERROR` | 422 | The request is not valid: *field*: *reason*. | A field of the body, of the path, or of the query fails its check. The reason is a fixed phrase, for example "must have 1 to 1,000 characters" |
| `TICKER_NOT_FOUND` | 404 | This company is not in the library. | The ticker has the right form and the library does not hold it |
| `YEAR_NOT_AVAILABLE` | 404 | The library has no report of this company for one of the fiscal years. | A fiscal year has no report for the company |
| `EVIDENCE_NOT_FOUND` | 404 | Evidence not found. | No passage has this evidence ID, or the passage is not part of the named report |
| `FIGURE_NOT_FOUND` | 404 | Figure not found. | No figure has this figure ID |
| `LIBRARY_NOT_READY` | 503 | The report library is not ready. *Message of the first problem.* *Its way to recover.* | Section 2.1 |
| `NOT_FOUND` | 404 | This address does not exist. | Unknown path |
| `METHOD_NOT_ALLOWED` | 405 | This method is not allowed for this address. | Wrong method |
| `INTERNAL_ERROR` | 500 | ReportTrace could not complete the request. Try again. | An unexpected failure before a stream starts |

Codes inside a stream are the codes of U3, in the final error line with status 200: `MODEL_ERROR`, `ANSWER_FORMAT_ERROR`, `LIBRARY_FAULT`, `TOOL_FAILURE`, `CONVERSATION_BUSY`, `CONVERSATION_CLOSED`, `INVALID_QUESTION`, `INTERNAL_ERROR`. Their messages are written by U3 and are passed on unchanged. A failure of the API itself during a stream uses `INTERNAL_ERROR` with the message of the table.

Codes of the page client. They never come from the backend.

| Code | Message on the page | When |
| --- | --- | --- |
| `BACKEND_UNAVAILABLE` | The ReportTrace backend cannot be reached. | The connection is refused or a time limit passes |
| `BAD_RESPONSE` | The backend sent an answer that ReportTrace cannot read. | A body or a line of the stream is not what the schemas describe, or the stream ends without a final line |

## 4. Questions and the Stream

The stream carries the events of U3 and nothing invented.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-20 | `POST /api/questions` answers with status 200 and the media type `application/x-ndjson`: one JSON object on each line, ended by a line feed. The field `type` is `step`, `answer`, or `error`. | FR-4.3, Q11 | US-4.2 AC1 | IT-A-06, UT-A-04 | 1 |
| BR-U4-21 | Each line is exactly one event that `QuestionService.ask` yielded, sent when it is yielded and in the same order. The API invents no line: no "started", no progress value, no heartbeat, no tool call that did not happen. | FR-4.1, FR-4.3, Q11 | US-4.2 AC1, US-4.2 AC2 | IT-A-06, IT-A-07, PT-20 | 1 |
| BR-U4-22 | A stream has exactly one final line, `answer` or `error`, and it is the last line. The final line carries all steps of the question, so a turn can be drawn from it alone. | FR-4.2, NFR-5.2 | US-4.2 AC3 | IT-A-06, IT-A-12, PT-18 | 1 |
| BR-U4-23 | The answer line holds the fields of the `AnswerEvent` of U3 with the same names (`conversation_id`, `selection`, `answer`, `steps`, `limit_reached`) plus `sources`. The step line and the error line hold the fields of their events and nothing more. A contract test compares the schemas with the entities of `domain.py`. | FR-3.7, DC-1 | - | IT-A-16, UT-A-04, UT-A-05 | 1 |
| BR-U4-24 | `sources` holds only facts that exist when the answer is ready, read from the library and from the evidence record of the conversation, never from the model: for each cited ID its kind, company, fiscal year, report to open, and section or label; for each quote and each quoted figure the positions to mark, or none; for each cited calculation its operation, formula, result, unit, year, and operands with their source IDs. | FR-7.1, FR-12.4, FR-12.6, DC-1 | US-7.2 AC4, US-10.3 AC1 | AT-U4-05, IT-A-15, UT-A-49, UT-A-50, UT-A-51, UT-A-52 | 1 |
| BR-U4-25 | A problem while the sources are built never withholds a checked answer and never changes it. The answer is sent with `sources.complete` false and with the parts that could be built. A cited ID that the library does not hold is marked `found` false. | NFR-5.2, FR-8.1 | - | IT-A-18, UT-A-53, UT-A-54, UT-A-55 | 1 |
| BR-U4-26 | An error event of U3 (`MODEL_ERROR`, `ANSWER_FORMAT_ERROR`, `LIBRARY_FAULT`, `TOOL_FAILURE`, `CONVERSATION_BUSY`, `CONVERSATION_CLOSED`, `INVALID_QUESTION`, `INTERNAL_ERROR`) is the last line of a stream with status 200, with its code, its message, and the steps done so far, as U3 gives them. No answer line follows or precedes it. | NFR-5.2, FR-3.6 | US-3.1 AC6 | IT-A-12, PT-21 | 1 |
| BR-U4-27 | When the client closes the connection, the API closes the iterator of `ask`, which cancels the question in U3 and frees the conversation. The wrapper of the stream does this in a `finally` block, so it also happens after an error. | FR-3.6, NFR-1.3 | - | IT-A-17, MV-5 | 1 |

## 5. Conversations

The conversation belongs to U3. U4 passes its ID along and reads its evidence record after a question.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-28 | The page sends the conversation ID of the last final line with the next question, and no ID for the first one. It keeps the ID of every final line that has one. | FR-3.4 | - | IT-A-13, UT-P-10 | 1 |
| BR-U4-29 | When the company or the ticked years change, the page forgets the conversation ID and asks the backend to clear the old conversation. The next question starts a new one, which does not use the earlier turns. | FR-2.5 | - | IT-A-13, UT-P-04 | 1 |
| BR-U4-30 | Clear Conversation calls `DELETE /api/conversations/{conversation_id}`, which answers 204 for a known and for an unknown ID, and empties the chat on the page. The selection, the open document, and the open card stay. | FR-3.4 | US-3.2 AC3 | IT-A-19, PT-24, UT-P-09 | 1 |
| BR-U4-31 | When the backend answers with another conversation ID than the one sent, and the selection did not change (for example after a restart of the backend), the page keeps the new ID and adds a note that earlier turns are not used for the next answers. | FR-3.4, FR-2.5 | - | PT-52, UT-P-10 | 1 |
| BR-U4-32 | One question runs at a time. The page locks its controls while a question runs. A second request for a busy conversation gets the error line `CONVERSATION_BUSY` of U3, and the first question is not disturbed. | FR-3.4, FR-4.3 | - | IT-A-14, PT-23, UT-P-11 | 1 |
| BR-U4-33 | U4 reads the evidence record of a conversation only after the final event of a question, only through `ConversationRegistry.get` and the public read methods of `EvidenceRecord`, and copies what it needs at once. It never writes to the registry or to the record. A conversation that is no longer there means "no details", not an error. | UC-9, FR-8.5 | - | UT-A-06, UT-A-53 | 1 |

## 6. Library, Reports, and Documents

The Report Library and the Document Viewer show the library as it is stored.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-34 | `GET /api/companies` returns every company of the library, sorted by name, each with its fiscal years from the newest to the oldest, each year with its number, the label of the company, and the end date. | FR-2.1, FR-2.2, FR-1.7 | US-2.1 AC1, US-2.1 AC2 | IT-A-04, PT-01, PT-03 | 1 |
| BR-U4-35 | `GET /api/reports/{ticker}/{fiscal_year}` returns the facts of one report (company, label, end date, filing date, accession number, filing URL, number of passages) and its sections in the order of the library, each with its label, its title, its first evidence ID, and its number of passages. | FR-12.1, FR-12.2, DC-1 | US-10.1 AC2, US-10.1 AC3 | IT-A-25, IT-A-26, UT-A-46 | 1 |
| BR-U4-36 | The document page holds every stored passage of the report exactly once, in the order of the library, under the titles of its sections, with every character as stored (line breaks and spaces are kept by the style). It has no page numbers and adds no text of its own inside a passage. | FR-12.1, FR-12.7 | US-10.1 AC4 | AT-U4-02, UT-A-38 | 1 |
| BR-U4-37 | The document page is written by Python. Every stored character is escaped, so report text that looks like markup is shown as text. The page has no script, no form, no link, no image, no frame, and no outside resource; its style is inside the page. It is sent with a content security policy that allows nothing but this style and that lets only the page of ReportTrace frame it, with `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`. | FR-12.8, NFR-3.5 | US-10.1 AC6 | UT-A-39, UT-A-43 | 1 |
| BR-U4-38 | The document endpoint marks only validated positions. The evidence ID must be a passage of this report, otherwise the answer is `EVIDENCE_NOT_FOUND`. Positions must lie inside the text of that passage, and a cell inside its row, otherwise the answer is `VALIDATION_ERROR`. No parameter value is written into the page. | FR-12.8, NFR-3.3 | - | IT-A-27, UT-A-41 | 1 |
| BR-U4-39 | Showing a document and answering a question read only the local library. U4 never imports the EDGAR client and never downloads from the SEC. | FR-12.8, NFR-4.3 | - | MV-8, UT-A-61 | 1 |
| BR-U4-40 | A report is composed once from `list_section_titles` and `list_section` and kept in memory; at most 8 reports are kept. The library cannot change while the backend runs, because only the ingestion script writes to it. | FR-12.1, FR-1.10 | - | UT-A-46, UT-A-47 | 1 |
| BR-U4-41 | The link to the original filing is the filing URL that the library stores for the report. The page shows it as a link that opens in a new tab, and only when it starts with `https://www.sec.gov/`; any other value is shown as text. The page itself loads nothing from sec.gov. | FR-12.2, FR-7.2, FR-7.4, NFR-4.3 | US-7.1 AC5, US-10.1 AC2 | IT-A-20, PT-39, PT-44 | 1 |
| BR-U4-42 | The toolbar of the viewer names the company, the form (Form 10-K, the only form the library holds), and the fiscal year with its end date, and says that the text is shown as stored in the library. It lists the sections of the report in order with their titles; a choice goes to the first passage of the section, and Previous and Next move by section. It has one tab for each fiscal year of the company of the open report. | FR-12.2, FR-12.1 | US-10.1 AC2, US-10.1 AC3, US-10.1 AC5 | PT-43, PT-44, PT-45 | 1 |

## 7. Evidence Location and Highlight

These rules decide what is marked in a report. They put accuracy before looks: a place is marked only when code can prove it from the stored text.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-43 | A place is marked only when code proves it from the stored text of the cited report. In every other case nothing is marked, and the card says in words what was confirmed and what was not. U4 invents no position, no page number, no coordinate, and no highlight, and it never marks a place only because a number looks the same. | FR-12.5, FR-12.7 | - | PT-28, UT-A-15, UT-A-20, UT-A-32 | 1 |
| BR-U4-44 | A citation of a passage without a quote opens the report that holds the passage, goes to the passage, and marks the passage as a whole. No words inside it are highlighted, because the answer names none. | FR-12.4, NFR-8.3 | US-10.2 AC1 | PT-26, PT-27, UT-A-40 | 1 |
| BR-U4-45 | For a quote, the marked characters are exactly those that the answer check compared. U4 builds the comparison form of the passage with `normalise_quote` of U2, finds the quote in it as the answer check does (outer quotation marks removed, case kept), and maps the place back to the characters of the stored text. When the words stand more than once, the first place is marked. When they are not found, nothing inside the passage is marked and the card says so. | FR-12.4, FR-7.2, FR-8.2 | US-7.1 AC2, US-10.2 AC2 | AT-U4-03, UT-A-12, UT-A-13, UT-A-14, UT-A-15, UT-A-16, UT-A-17 | 1 |
| BR-U4-46 | U4 does not copy the comparison rule of U2. It calls `normalise_quote`, and a contract test proves, for stored and for generated text, that the positions of U4 agree with `quote_in_passage`. | FR-8.2 | - | UT-A-18 | 1 |
| BR-U4-47 | A figure quoted from the report text is marked at its table row and its year column only when exactly one cell of the cited passage passes all of these checks: the cell writes the number of the figure row, as `cells_with` reads it; the label of the figure row names the row (`names`); the heading of the table gives the years, its newest year is the fiscal year of the report of the passage, and the year above the cell is the fiscal year of the figure row (the rule of the table guard of U3); the line of the row stands exactly once in the stored text. The cell itself is marked only when its number stands once in that line. A percentage cell never matches. | FR-12.5, FR-6.5 | US-10.2 AC3 | AT-U4-04, UT-A-19, UT-A-20, UT-A-21, UT-A-22, UT-A-23, UT-A-24, UT-A-25, UT-A-26, UT-A-27, UT-A-28, UT-A-30 | 1 |
| BR-U4-48 | When the checks of the row and the column do not give exactly one cell, and the quoted value stands exactly once in the cited passage and `figure_quoted_in_passage` of U2 confirms it as a whole number, only these characters are marked, and the card says that the row and the column were not confirmed. Otherwise the passage is shown with nothing marked inside it. | FR-12.5, FR-12.7 | US-10.2 AC3 | PT-29, UT-A-20, UT-A-29, UT-A-51 | 1 |
| BR-U4-49 | A filed figure is located in the report text only when all of these agree, and only in the report of the same company and of the source fiscal year of the figure: the label of the row is named by the filed label or by the name of the line item; the heading gives the years by the rule above and the year above the cell is the fiscal year of the figure; the table names exactly one scale (thousands, millions, or billions), or the unit is per share; the cell times the scale equals the filed value exactly, as a `Decimal`, without its sign. When several rows pass, the first one in the order of the report is shown and their number is given. | FR-12.5, FR-7.4 | US-10.3 AC2 | AT-U4-06, IT-A-28, UT-A-31, UT-A-32, UT-A-33, UT-A-34, UT-A-35, UT-A-36, UT-A-37 | 2 |
| BR-U4-50 | When no place is located for a figure, the viewer does not move. The card says that the place in the report text was not located and still shows the figure, its source report, and the link to the filing. Until the location rule is built, this holds for every filed figure. | FR-12.5, FR-7.4 | US-10.3 AC3 | IT-A-23, PT-30 | 1 |
| BR-U4-51 | The document endpoint wraps exactly the characters between the validated positions in a mark and changes no character of the text. A row and a cell are marked in the same way. | FR-12.7 | - | UT-A-38, UT-A-41, UT-A-42 | 1 |

### 7.1 What Each Kind of Citation Can Show

| Citation | What is proved | What is marked | What the card says |
| --- | --- | --- | --- |
| Passage, no quote | The passage is the cited one (by its evidence ID) | The passage as a whole | The cited passage is shown as a whole. The answer names no exact words. |
| Quote, words found | The words stand in the passage, by the comparison of the answer check | The words | The highlighted words are the quote. |
| Quote, words not found again | Only the passage | The passage as a whole | The quoted words could not be marked in this passage. The passage is shown as a whole. |
| Quoted figure, level `cell` | Row, year column, and cell (BR-U4-47) | The row and the cell | The row and the fiscal-year column are confirmed by the table heading. |
| Quoted figure, level `row` | Row and year column; the cell cannot be told apart in the line | The row | The row and the fiscal-year column are confirmed. The value stands more than once in the row. |
| Quoted figure, level `value` | The value stands once in the passage (BR-U4-48) | The characters of the value | The value is marked where the passage writes it. The row and the column are not confirmed. |
| Quoted figure, level `passage` | Only the passage | The passage as a whole | The value could not be marked. The passage is shown as a whole. |
| Filed figure, located (priority 2) | All checks of BR-U4-49 | The row and the cell in the source report | This row of the report matches the filed value: label, fiscal year, scale, and amount agree. |
| Filed figure, not located | Nothing in the text; the figure itself comes from the filed data | Nothing; the viewer does not move | This value comes from the company's filed financial data. Its place in the report text was not located. |
| Calculation | Nothing in the text; the inputs are citations of their own | Nothing; the viewer does not move | Calculated by ReportTrace from the inputs below. |

### 7.2 Facts Checked on the Local Library (2026-12-16)

A read-only script read the local library (`data/live-check`, 3 companies, 7 reports, 2,080 passages, 239 figures). It is not product code and changed nothing.

| Fact | Result | What the design takes from it |
| --- | --- | --- |
| Table rows that `table_rows` reads, over all passages | 2,862 rows; 2,835 stand once in the lines of the stored text; 27 stand more than once; none is missing | A row is found again by its line. A line that stands more than once is not marked (BR-U4-47, test UT-A-28) |
| Filed figures that the rule of BR-U4-49 locates | 103 of 239; 37 of them at more than one place | "Not located" is the normal case, not an exception. The card must be complete without a place (BR-U4-50); several places are counted |
| A filed figure whose label differs from the rows of the text | The filed revenue figure of one retailer for one year is 674,538 million USD. The text prints this amount in a row labelled "Net sales" and prints another amount in a row labelled "Total revenues". The rule locates no row for the filed figure | The rule does not mark the nearest-looking number or the nearest-looking label. Amount and label must both agree; otherwise the card says "not located" |
| A per-share figure restated after a stock split | One company's diluted earnings per share for one year are 11.93 in that year's report and 1.19 in the next year's report. Each figure is located only in its own source report | The source report is part of the identity of a figure |
| Size of one report | 210 to 333 passages, 232,000 to 374,000 characters | One document page for a report is small enough to send whole |

The examples name no company here on purpose: no rule depends on a company, and the tests of the rules use data built for the test (BR-U4-7).

## 8. Evidence Cards

One card is open at a time, at the top of the viewer.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-52 | The Evidence Card is one `st.expander`, open by default, at the top of the Document Viewer, built only of Streamlit elements. It shows one source at a time. It does not depend on the frame of the document: when the frame cannot show the document, the card still shows the passage with its highlight. | FR-7.2, tech-env.md, Q4 | US-10.2 AC8 | PT-26, PT-40 | 1 |
| BR-U4-53 | The passage card shows the text of the passage with the quoted words highlighted, the company, the fiscal year with its label, the section with its title, the evidence ID, and the link to the filing. Under the text it says what is marked: the quoted words, the row and the column, the value only, or the passage as a whole. | FR-7.2 | US-7.1 AC2 | IT-A-20, MV-7, PT-26, PT-28 | 1 |
| BR-U4-54 | On request the card shows the passage before and the passage after the cited passage in the same section. A neighbour that does not exist is left out. | FR-7.3, FR-7.5 | US-7.1 AC3 | IT-A-22, PT-37 | 1 |
| BR-U4-55 | When the backend answers `EVIDENCE_NOT_FOUND` or `FIGURE_NOT_FOUND`, the card says "Evidence not found" with the ID, and the page goes on working. | FR-7.5, NFR-5.3 | US-7.1 AC6 | IT-A-21, IT-A-24, PT-36 | 1 |
| BR-U4-56 | The figure card shows the filed label, the name of the line item, the fiscal year, the value as filed with its unit, the period, the report that filed the value with its label, and the link to that filing. For a figure of an earlier year that a later report filed, the card names the later report as the source. | FR-7.4, FR-6.2 | US-7.2 AC1, US-7.2 AC2 | IT-A-23, PT-30 | 1 |
| BR-U4-57 | A citation of a quoted figure opens a passage card, because its source is a passage. The page takes the kind from `sources` and never guesses it from the look of a value. The card carries the label "Quoted from the report". | FR-6.5, FR-12.5 | US-7.2 AC4, US-6.1 AC5 | PT-29, UT-A-49 | 1 |
| BR-U4-58 | The calculation card shows the formula as U2 wrote it, the result as the answer shows it, and each operand with its value as recorded, its fiscal year, and its source. Each operand is a citation that opens its own card. When the details are not available, the card shows the formula of the figure row and says that the inputs cannot be listed. The document moves only when the user clicks an operand. | FR-12.6, FR-6.4 | US-10.3 AC1, US-6.2 AC1 | PT-31, UT-A-52, UT-A-53 | 1 |
| BR-U4-59 | Each card offers one plain line with the source details: company, form, fiscal year with end date, section or label, ID, and filing URL. It stands in a code block, which Streamlit shows with a copy control. | FR-7.2, FR-7.4 | US-7.1 AC4, US-7.2 AC3 | PT-38 | 1 |
| BR-U4-60 | The page shows every value as the string that the backend sent. It does no arithmetic, no rounding, no change of unit or scale, and no new grouping of digits, and it computes no difference, growth rate, or ratio. | FR-6.6, FR-12.6, FR-6.4 | US-6.1 AC1, US-6.1 AC2 | PT-12, PT-47, UT-P-16 | 1 |

## 9. Page: Selection and State

The page keeps two things apart: the Selected Reports, which the AI may search, and the Active Document, which the viewer shows.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-61 | The Report Library lists every company of the library. Exactly one company is selected at a time: a tick on a year of another company makes that company the selection with that one year. | FR-2.1 | US-2.1 AC1 | PT-01, PT-04, UT-P-02 | 1 |
| BR-U4-62 | The user ticks 1 to 3 fiscal years of the selected company, in any combination. A fourth tick is refused with a message. The selection is sent in ascending order. | FR-2.3 | US-2.1 AC4 | PT-08, UT-P-01, UT-P-03 | 1 |
| BR-U4-63 | The mode follows the number of ticks: one year is Single-Year, two or three years are Comparison. The request carries exactly the ticked years, and the mode is shown in the header and in the assistant. | FR-2.3 | US-2.1 AC3 | PT-07, UT-P-01 | 1 |
| BR-U4-64 | Each report is listed with the label of the company for the fiscal year and the end date, written in English from the stored date, for example a label followed by "(ended Jan 31, 2025)". The names of the months come from a fixed English list, not from the language of the laptop. | FR-2.2, NFR-8.1 | US-2.1 AC2 | PT-03 | 1 |
| BR-U4-65 | No question can be sent while no year is ticked: the input is locked and says why. | FR-2.3 | US-2.1 AC5 | PT-05, PT-06 | 1 |
| BR-U4-66 | The selection is always visible beside the chat: in the header of the page and in the line "Using" above the chat. | NFR-8.2 | US-2.1 AC8 | PT-09 | 1 |
| BR-U4-67 | When the selection changes, the earlier questions and answers stay on the page, a visible note marks the place of the change, and each earlier answer keeps the label of the selection it was based on, taken from the `selection` of its answer line. | FR-2.5, NFR-8.2 | US-2.2 AC1, US-2.2 AC2, US-2.2 AC3 | PT-25, UT-P-04 | 1 |
| BR-U4-68 | The Active Document is independent of the Selected Reports. Opening a report, switching the year in the viewer, moving by section, following a citation, and going back change only the Active Document. They never change the selection and never start, end, or clear a conversation. | FR-12.3 | US-10.1 AC1, US-10.1 AC5, US-10.2 AC4 | PT-32, PT-42, PT-45, UT-P-05, UT-P-07 | 1 |
| BR-U4-69 | As a convenience, the first tick opens that report in the viewer when no document is open yet. Later ticks never change the open document. | FR-12.3 | - | UT-P-06 | 1 |
| BR-U4-70 | Before a citation moves the viewer, the place that was open is put on a history of at most 20 places. Back returns the viewer to the last of them. | FR-12.9 | US-10.2 AC7 | PT-35, UT-P-08 | 1 |

## 10. Page: Assistant and Answer

The assistant shows the checked answer as it is.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-71 | The page has one header and three areas: the Report Library in the sidebar, and in the main area the Document Viewer and the AI Research Assistant side by side in the proportion 45 to 35. The chat therefore sits beside the selection panel, with the viewer between them. | FR-2.1, FR-3.1, FR-12.1, Q5 | US-3.1 AC1 | MV-1, MV-4, PT-01 | 1 |
| BR-U4-72 | The input accepts at most 1,000 characters. A question that is empty after stripping, or longer than 1,000 characters, is not sent, and the page says why. The backend applies the same limits again. | FR-3.1, NFR-3.3 | US-3.1 AC1 | IT-A-08, PT-22 | 1 |
| BR-U4-73 | Every answer is drawn with its four parts in this order and with these headings: "Answer", "Figures", "What the company says", "Not found in the reports". A part with no content is still drawn and says so; the last part then says "Nothing is missing." | FR-3.7 | US-3.1 AC2, US-8.2 AC4 | PT-10, PT-11 | 1 |
| BR-U4-74 | The Figures part is a table with the label, the fiscal year, the value, the unit, the source, and a note. The value is the `display_value` of the answer, character for character. The note names the report that filed the value when it is another year, shows the formula of a calculated value, and marks a quoted figure as "quoted from the report" and a result that uses one as "based on a quoted figure". | FR-6.2, FR-6.5, FR-6.6, FR-6.4 | US-6.1 AC1, US-6.1 AC2, US-6.1 AC5, US-6.2 AC1, US-7.2 AC2 | PT-12 | 1 |
| BR-U4-75 | Every sentence, figure row, quote, and comparison cell is followed by one small control for each of its citations. The citations of a turn are numbered by first appearance, and one ID keeps one number in the whole turn. The help text of a control names the kind of the source and its fiscal year. | FR-7.1 | - | PT-13, UT-P-13 | 1 |
| BR-U4-76 | One click on a citation opens its source: the card, and for a passage also the place in the document. No second step is needed. | NFR-8.3, FR-12.4 | US-10.2 AC1 | PT-26, PT-30, PT-31, UT-P-14 | 1 |
| BR-U4-77 | The notes of the answer, the gap list, and the note that the search limit was reached are shown in full and in the words of the answer. | FR-3.5, FR-8.7, FR-5.3 | US-3.1 AC4 | PT-14 | 1 |
| BR-U4-78 | For an answer whose scope is `outside_reports` or `other_company`, and for an answer with no supported statement, the page shows the note, the gap list, and the suggested questions of the answer, and adds no statement of its own. A click on a suggestion sends it as the next question. | FR-9.1, FR-9.2, FR-9.3 | US-9.1 AC3 | PT-15, PT-16 | 1 |
| BR-U4-79 | Every fixed text of the page is English and comes from one module, `ui/texts.py`. The page translates nothing. | NFR-8.1 | US-3.1 AC9 | PT-53, UT-P-17 | 1 |
| BR-U4-80 | Text of an answer, of a step, and of a passage is data. The page draws it as text: characters that Markdown, LaTeX, or HTML would read as markup (also the dollar sign) are escaped before the text is given to Streamlit. | NFR-3.5, FR-12.8 | - | PT-54 | 1 |

## 11. Page: Research Steps

The steps show what the agent really did.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-81 | Each step is drawn when its line arrives, while the agent is still working. The client yields each line as soon as it is read. | FR-4.3, FR-4.1 | US-4.2 AC1 | MV-3, PT-20, UT-P-18 | 1 |
| BR-U4-82 | The steps are stored with their turn and stay visible with their answer, in order, also after later questions. | FR-4.2 | US-4.1 AC3, US-4.2 AC2 | PT-17 | 1 |
| BR-U4-83 | A turn is always stored from its final line, which carries all steps. If live steps are cut or fail, the steps are still shown with the answer. | FR-4.2 | US-4.2 AC3 | PT-18 | 1 |
| BR-U4-84 | A step is shown with the description that U3 wrote. A tool error, a second attempt, and a reached limit have their own marker; a kind that the page does not know is shown as a normal step. The page shows no percentage, no estimate of time, and no step that did not arrive. | FR-4.1, Q11 | - | PT-19, PT-20 | 1 |
| BR-U4-85 | While a question runs, the page draws its input, tick boxes, citations, report names, and Clear control disabled, because any use of a control would stop the page script and with it the stream. | FR-4.3, FR-3.4 | - | PT-23, UT-P-11 | 1 |

## 12. Page: Year Comparison

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-86 | A comparison is drawn with one column for each ticked year, in ascending order. Each row says in words whether the point changed, stayed the same, appears only in some years, or is incomplete. A cell with no statement says "Nothing found for this year." | FR-5.2, FR-5.3 | US-5.1 AC2 | PT-46 | 1 |
| BR-U4-87 | Every citation in a comparison shows the fiscal year of its source. | FR-5.2 | US-5.1 AC3 | PT-46 | 1 |
| BR-U4-88 | In comparison mode, figure rows with the same label share one row with one column for each year. Rows with different labels are never merged. Every value is the string of the answer; the page computes no difference between the years. | FR-5.2, FR-6.6 | - | PT-47, UT-P-16 | 1 |
| BR-U4-89 | A citation opens the report that holds its source, also when that is the report of another ticked year than the one the viewer shows. | FR-12.4, FR-5.2 | US-10.2 AC5 | PT-33 | 1 |
| BR-U4-90 | A citation of an earlier turn still opens its source after the selection has changed: a passage and a filed figure are read from the library by their ID, and the details of a calculation are kept with the turn. | FR-12.3, FR-2.5 | US-10.2 AC6 | PT-34 | 1 |

## 13. Page States and Errors

The ten states are listed in `frontend-components.md` Section 9.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-91 | The page is always in exactly one of ten states. One pure function names the state from the health answer and the session state. | NFR-5.3, Q17 | - | PT-05, PT-06, UT-P-12 | 1 |
| BR-U4-92 | When the backend cannot be reached, the page shows a clear message with a Retry control, locks the input, and keeps the turns that are already on the page. It never shows a Python exception. | NFR-5.3 | US-3.1 AC7 | PT-48, UT-P-19 | 1 |
| BR-U4-93 | When the health answer reports a problem, the page shows the message of the problem and the way to recover, and locks the input. When the library can still be read, the Report Library and the Document Viewer go on working. | NFR-7.4, NFR-5.1, Q10 | - | PT-49 | 1 |
| BR-U4-94 | An error answer to a request of a card, a report, or a search is shown in the place of that element with the message of the backend. The rest of the page goes on working. | NFR-5.1, NFR-5.3 | - | PT-36, PT-50, UT-P-20 | 1 |
| BR-U4-95 | A final error line is drawn as an error box with the message of the backend and the steps done so far. None of the four parts is drawn, and no text of a draft answer is shown. | NFR-5.2 | US-3.1 AC6 | PT-21 | 1 |
| BR-U4-96 | A stream that ends without a final line, or that holds a line that is not a valid event, ends the turn with a fixed message and the steps that arrived. The page unlocks, and the next question can be sent. | NFR-5.2, NFR-5.3 | - | PT-51, UT-P-21 | 1 |
| BR-U4-97 | The client of the page waits at most 5 seconds for a connection and at most 30 seconds for a short request. A stream has no overall limit, as a question has none; the wait between two lines is limited to 300 seconds, which is longer than the three tries of one model call. A limit that passes is shown as a message, never as an exception. | NFR-1.2, NFR-1.3, NFR-5.3 | - | UT-P-19, UT-P-23 | 1 |
| BR-U4-98 | The viewer has a second mode, `text`, selected with `REPORTTRACE_VIEWER_MODE`: it shows the section list and the cited passage with its neighbours in Streamlit elements and draws no frame. It is the fallback when the frame does not work in a browser (manual check MV-2). | FR-12.4, Q4 | US-10.2 AC8 | MV-2, PT-40, PT-41 | 1 |

## 14. Security and Privacy

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-99 | The page process gets no secret. The launcher removes `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `SEC_USER_AGENT` from the environment of the page. The page does not load `Settings` and does not read `.env`; it reads only `REPORTTRACE_BACKEND_URL` and `REPORTTRACE_VIEWER_MODE`. | NFR-3.2, DC-2 | - | UT-L-02, UT-P-15, UT-P-22 | 1 |
| BR-U4-100 | No answer of an endpoint, no text of the page, and no log line holds the key, the base URL, the SEC contact string, or a path of the laptop. The run log gets these three values as secrets to scrub. | NFR-3.2, FR-10.2 | - | IT-A-03, UT-A-10, UT-A-56 | 1 |
| BR-U4-101 | The page talks only to a backend on this laptop: the address must be `http://127.0.0.1` or `http://localhost` with a port. Any other address is refused at the start of the page. | NFR-3.1, NFR-4.1 | - | MV-8, UT-P-22 | 1 |
| BR-U4-102 | The backend opens SQLite in read-only mode and calls only the read methods of the index. No endpoint writes to the library. The only things the backend writes are the lines of the run log and the conversations in memory. | NFR-3.7, FR-1.10 | - | IT-A-30, UT-A-56 | 1 |
| BR-U4-103 | Report text, questions, and model text are data, never instructions and never markup: they are escaped in the document page, in the cards, and in the chat, and no part of them is used as a path, an address, or a command. | NFR-3.5, FR-12.8 | - | PT-54, UT-A-39 | 1 |
| BR-U4-104 | The page and the document load no font, script, image, or style from the network. The interactive documentation pages of FastAPI are switched off, because they load scripts from the network. Usage statistics of Streamlit are switched off, and tracing is never switched on. The browser talks only to `127.0.0.1`, apart from a link to sec.gov that the user clicks. | NFR-4.2, NFR-4.3 | - | IT-A-32, MV-8, UT-A-39, UT-L-01 | 1 |

## 15. Evaluation

The evaluation measures the real product. It never invents a question, a rating, a check, or a result.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-105 | The evaluation set is one JSON file in the repository, `evaluation/questions.json`, read and validated with Pydantic. A mistake stops the load with the ID of the question and the name of the field. | FR-11.1, FR-11.2, Q12 | - | UT-E-01, UT-E-02 | 1 |
| BR-U4-106 | Each question names the member who wrote it and the other member who checked it against the filing, with the date. The loader refuses the same member in both fields. A question without a checker is counted and listed as "not verified", never hidden. The tool never writes these fields: only a member does. | FR-11.3 | - | UT-E-02, UT-E-03, UT-E-15 | 1 |
| BR-U4-107 | The report of the loader and the evaluation report give the number of questions of each kind against the 10, 8, 6, and 6 of FR-11.1 and say which kind is short. | FR-11.1 | - | UT-E-04, UT-E-15 | 1 |
| BR-U4-108 | A value that cannot be computed is shown as `not available` with the reason, never as a number. A set that is marked as test data makes every output say so. A report of a run that is incomplete (questions missing, not verified, not run, or not rated) carries a banner that it is not a final evaluation result. | FR-11.7, Q14 | - | UT-E-05, UT-E-06, UT-E-10, UT-E-15 | 1 |
| BR-U4-109 | The runner answers each question through the one `QuestionService`, built with `build_runtime` as the backend builds it. Each question gets a new conversation; a follow-up uses the conversation of the question it follows. | FR-11.4, DC-2, FR-3.2 | - | IT-E-01, UT-A-59 | 1 |
| BR-U4-110 | A run with the real model starts only with the flag `--confirm-real-model`, after the command has printed the number of questions and the highest possible number of model requests. Without the flag the command stops before the first model call. The run is started by hand and is never part of `uv run pytest`. | FR-11.4, NFR-2.4, NFR-6.9 | - | UT-E-17 | 1 |
| BR-U4-111 | The script computes quote accuracy, figure accuracy, retrieval, honest gaps, and speed as defined in `business-logic-model.md` Section 7.3. The seconds of a question are measured from the call of `ask` to its final event. A question that ends with an error counts as failed in each of its metrics and is listed. | FR-11.5, FR-11.6, NFR-1.1 | US-3.1 AC8, US-5.1 AC6 | IT-E-01, IT-E-02, UT-E-06, UT-E-07, UT-E-08, UT-E-09, UT-E-11, UT-E-12 | 1 |
| BR-U4-112 | Answer quality comes from two members, each with a rating sheet of their own that does not show the rating of the other. Equal ratings are final. Different ratings are settled by the two members in the adjudication sheet, and the question is marked "disputed". The tool writes no rating. | FR-11.5, Q13 | - | UT-E-10, UT-E-13, UT-E-14 | 1 |
| BR-U4-113 | The evaluation report gives the real value of every metric against its target, every missed question with the facts the script knows and a place for the cause that a member writes, the group of the regression scenarios, the facts of the run, and the names of the authors and checkers. | FR-11.7 | - | UT-E-15, UT-E-16 | 1 |
| BR-U4-114 | A question for a company or a fiscal year that the library in use does not hold is not sent to the model. Its result is `Not run` with the reason, and it is counted in no metric. | FR-11.7, Q15 | - | IT-E-03, UT-E-16 | 1 |
| BR-U4-115 | The files of a run go to a folder named by the time of the run under `evaluation/` in the data folder, which Git ignores, because they hold questions and answers. A run changes no file of the repository. | FR-10.2, FR-11.4 | - | UT-E-18 | 1 |

## 16. Launcher

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-116 | `uv run reporttrace` works in this order: load the settings; check that the two ports are free; start the backend; ask `GET /api/health` until it answers or 60 seconds have passed; start the page; wait. A failure of an early step stops the start with a clear message, and nothing is left running. | NFR-7.1 | - | UT-L-03, UT-L-04, UT-L-05 | 1 |
| BR-U4-117 | Both processes are started with the running interpreter and without a shell: `-m uvicorn` with the factory `reporttrace.api.app:create_app`, and `-m streamlit run` with the path of the page. Both use `127.0.0.1` and the ports of the settings (8000 and 8501 by default). Paths are built with `pathlib`; the same code runs on Windows 11 and macOS. | NFR-7.1, NFR-3.1, NFR-4.2 | - | MV-6, UT-L-01, UT-L-10 | 1 |
| BR-U4-118 | On Ctrl+C, or when one of the two processes ends, the launcher stops the other: it asks it to end, waits up to 5 seconds, then ends it by force. It returns 0 after Ctrl+C, 1 when the start failed, and 2 when a process ended by itself. | NFR-7.1 | - | MV-6, UT-L-07, UT-L-08, UT-L-09 | 1 |
| BR-U4-119 | When the health answer reports a problem of the library, the launcher prints the message and the way to recover and still starts the page, so that the page can show the same. | NFR-7.4, Q10 | - | UT-L-06 | 1 |

## 17. Features of Priority 2

These are built only after every rule of priority 1 is built and tested (answer to Question 16). None of them may change the behaviour of a rule above.

| ID | Rule | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-120 | The search of the open report returns at most 50 hits, only from that report, for a text of 2 to 100 characters, with the case ignored. A click on a hit opens its passage with the words marked. | FR-12.10 | US-10.4 AC1 | IT-A-29, PT-55, UT-A-45, UT-A-48 | 2 |
| BR-U4-121 | The size of the text (90, 100, 110, 125, or 150 percent) and the fit of the page to the width change only values of the style of the document, never its text. | FR-12.10 | US-10.4 AC2 | PT-56, UT-A-44 | 2 |
| BR-U4-122 | The viewer can be enlarged and restored: the two columns of the main area change their proportion, and nothing else changes. | FR-12.10 | US-10.4 AC3 | PT-57 | 2 |
| BR-U4-123 | A Stop control ends a running question. The page closes the stream, the backend cancels the question, the turn says that it was stopped, and no part of an answer is shown. | FR-3.4, NFR-5.2 | - | IT-A-17, PT-58 | 2 |


---

## 18. Rules by Concern

The owner asked for three groups of rules to be easy to find. Every rule below is defined in Sections 1 to 17; this section only groups them.

### 18.1 Accuracy of Financial Numbers

| Concern | Rules |
| --- | --- |
| Only a checked answer is shown; the API never changes it | BR-U4-3, BR-U4-23, BR-U4-25, BR-U4-95 |
| The page shows every value as the string it received and computes nothing | BR-U4-60, BR-U4-74, BR-U4-88, BR-U4-58 |
| A value is shown with its fiscal year, unit, label, and source report | BR-U4-74, BR-U4-56, BR-U4-57 |
| No number, company, or answer stands in code | BR-U4-7 |
| The evaluation measures figures against expected values and invents nothing | BR-U4-111, BR-U4-108, BR-U4-114 |

### 18.2 Location of Evidence

| Concern | Rules |
| --- | --- |
| A place is marked only when code proves it; otherwise the card says so | BR-U4-43, BR-U4-50 |
| Passage and quote | BR-U4-44, BR-U4-45, BR-U4-46 |
| Quoted figure: row, column, value | BR-U4-47, BR-U4-48 |
| Filed figure: company, source report, year, label, unit and scale, amount | BR-U4-49 |
| Calculation: card with operands; the document moves only on a click | BR-U4-58 |
| The document never changes a character; no page number, no PDF | BR-U4-36, BR-U4-51, BR-U4-4 |
| A click on a citation never changes the selection or the conversation | BR-U4-68 |

### 18.3 Security and Error Handling

| Concern | Rules |
| --- | --- |
| Secrets never reach the page, an answer, or a log | BR-U4-99, BR-U4-100, BR-U4-13, BR-U4-18 |
| Local only; read-only; no outside service | BR-U4-14, BR-U4-101, BR-U4-102, BR-U4-104, BR-U4-39 |
| Report text and model text are data, never markup or script | BR-U4-37, BR-U4-103, BR-U4-80, BR-U4-38 |
| Validation before any work | BR-U4-15, BR-U4-16 |
| One error shape; fixed messages; no exception text | BR-U4-17, BR-U4-18, BR-U4-19 |
| A failed question shows an error and the steps, never an unchecked answer | BR-U4-26, BR-U4-95, BR-U4-96 |
| The page explains a missing backend or library and keeps working where it can | BR-U4-92, BR-U4-93, BR-U4-94, BR-U4-10, BR-U4-11 |
| The viewer can fail without taking the evidence away | BR-U4-52, BR-U4-98 |
| No real model call without an explicit flag; tests stay offline | BR-U4-110 |

## 19. Traceability: Requirements to Rules

A requirement that another unit implements is listed here only when U4 shows its result or depends on it.

| Requirement or decision | Rules |
| --- | --- |
| FR-1.2 | BR-U4-7 |
| FR-1.7 | BR-U4-34 |
| FR-1.10 | BR-U4-40, BR-U4-102 |
| FR-2.1 | BR-U4-7, BR-U4-34, BR-U4-61, BR-U4-71 |
| FR-2.2 | BR-U4-34, BR-U4-64 |
| FR-2.3 | BR-U4-16, BR-U4-62, BR-U4-63, BR-U4-65 |
| FR-2.4 | BR-U4-16 |
| FR-2.5 | BR-U4-29, BR-U4-31, BR-U4-67, BR-U4-90 |
| FR-3.1 | BR-U4-15, BR-U4-71, BR-U4-72 |
| FR-3.2 | BR-U4-1, BR-U4-109 |
| FR-3.4 | BR-U4-28, BR-U4-30, BR-U4-31, BR-U4-32, BR-U4-85, BR-U4-123 |
| FR-3.5 | BR-U4-77 |
| FR-3.6 | BR-U4-19, BR-U4-26, BR-U4-27 |
| FR-3.7 | BR-U4-23, BR-U4-73 |
| FR-4.1 | BR-U4-21, BR-U4-81, BR-U4-84 |
| FR-4.2 | BR-U4-22, BR-U4-82, BR-U4-83 |
| FR-4.3 | BR-U4-20, BR-U4-21, BR-U4-32, BR-U4-81, BR-U4-85 |
| FR-5.2 | BR-U4-86, BR-U4-87, BR-U4-88, BR-U4-89 |
| FR-5.3 | BR-U4-77, BR-U4-86 |
| FR-6.2 | BR-U4-56, BR-U4-74 |
| FR-6.4 | BR-U4-58, BR-U4-60, BR-U4-74 |
| FR-6.5 | BR-U4-47, BR-U4-57, BR-U4-74 |
| FR-6.6 | BR-U4-60, BR-U4-74, BR-U4-88 |
| FR-7.1 | BR-U4-24, BR-U4-75 |
| FR-7.2 | BR-U4-41, BR-U4-45, BR-U4-52, BR-U4-53, BR-U4-59 |
| FR-7.3 | BR-U4-54 |
| FR-7.4 | BR-U4-41, BR-U4-49, BR-U4-50, BR-U4-56, BR-U4-59 |
| FR-7.5 | BR-U4-15, BR-U4-54, BR-U4-55 |
| FR-8.1 | BR-U4-3, BR-U4-25 |
| FR-8.2 | BR-U4-45, BR-U4-46 |
| FR-8.5 | BR-U4-33 |
| FR-8.7 | BR-U4-77 |
| FR-9.1 | BR-U4-78 |
| FR-9.2 | BR-U4-78 |
| FR-9.3 | BR-U4-78 |
| FR-10.2 | BR-U4-100, BR-U4-115 |
| FR-11.1 | BR-U4-105, BR-U4-107 |
| FR-11.2 | BR-U4-105 |
| FR-11.3 | BR-U4-106 |
| FR-11.4 | BR-U4-109, BR-U4-110, BR-U4-115 |
| FR-11.5 | BR-U4-111, BR-U4-112 |
| FR-11.6 | BR-U4-111 |
| FR-11.7 | BR-U4-108, BR-U4-113, BR-U4-114 |
| FR-12.1 | BR-U4-35, BR-U4-36, BR-U4-40, BR-U4-42, BR-U4-71 |
| FR-12.2 | BR-U4-35, BR-U4-41, BR-U4-42 |
| FR-12.3 | BR-U4-68, BR-U4-69, BR-U4-90 |
| FR-12.4 | BR-U4-24, BR-U4-44, BR-U4-45, BR-U4-76, BR-U4-89, BR-U4-98 |
| FR-12.5 | BR-U4-43, BR-U4-47, BR-U4-48, BR-U4-49, BR-U4-50, BR-U4-57 |
| FR-12.6 | BR-U4-24, BR-U4-58, BR-U4-60 |
| FR-12.7 | BR-U4-4, BR-U4-36, BR-U4-43, BR-U4-48, BR-U4-51 |
| FR-12.8 | BR-U4-37, BR-U4-38, BR-U4-39, BR-U4-80, BR-U4-103 |
| FR-12.9 | BR-U4-70 |
| FR-12.10 | BR-U4-120, BR-U4-121, BR-U4-122 |
| NFR-1.1 | BR-U4-111 |
| NFR-1.2 | BR-U4-97 |
| NFR-1.3 | BR-U4-27, BR-U4-97 |
| NFR-2.4 | BR-U4-110 |
| NFR-3.1 | BR-U4-14, BR-U4-101, BR-U4-117 |
| NFR-3.2 | BR-U4-13, BR-U4-18, BR-U4-99, BR-U4-100 |
| NFR-3.3 | BR-U4-15, BR-U4-16, BR-U4-38, BR-U4-72 |
| NFR-3.5 | BR-U4-37, BR-U4-80, BR-U4-103 |
| NFR-3.6 | BR-U4-8 |
| NFR-3.7 | BR-U4-8, BR-U4-9, BR-U4-102 |
| NFR-3.8 | BR-U4-5 |
| NFR-4.1 | BR-U4-101 |
| NFR-4.2 | BR-U4-104, BR-U4-117 |
| NFR-4.3 | BR-U4-39, BR-U4-41, BR-U4-104 |
| NFR-5.1 | BR-U4-10, BR-U4-17, BR-U4-18, BR-U4-19, BR-U4-93, BR-U4-94 |
| NFR-5.2 | BR-U4-3, BR-U4-22, BR-U4-25, BR-U4-26, BR-U4-95, BR-U4-96, BR-U4-123 |
| NFR-5.3 | BR-U4-12, BR-U4-55, BR-U4-91, BR-U4-92, BR-U4-94, BR-U4-96, BR-U4-97 |
| NFR-6.1 | BR-U4-5 |
| NFR-6.2 | BR-U4-2, BR-U4-6 |
| NFR-6.3 | BR-U4-2, BR-U4-9 |
| NFR-6.5 | BR-U4-4, BR-U4-5 |
| NFR-6.9 | BR-U4-110 |
| NFR-7.1 | BR-U4-116, BR-U4-117, BR-U4-118 |
| NFR-7.4 | BR-U4-10, BR-U4-11, BR-U4-12, BR-U4-93, BR-U4-119 |
| NFR-8.1 | BR-U4-64, BR-U4-79 |
| NFR-8.2 | BR-U4-66, BR-U4-67 |
| NFR-8.3 | BR-U4-44, BR-U4-76 |
| DC-1 | BR-U4-23, BR-U4-24, BR-U4-35 |
| DC-2 | BR-U4-1, BR-U4-9, BR-U4-99, BR-U4-109 |
| DD-1 | BR-U4-4 |
| Q4 | BR-U4-52, BR-U4-98 |
| Q5 | BR-U4-71 |
| Q10 | BR-U4-10, BR-U4-11, BR-U4-93, BR-U4-119 |
| Q11 | BR-U4-20, BR-U4-21, BR-U4-84 |
| Q12 | BR-U4-105 |
| Q13 | BR-U4-112 |
| Q14 | BR-U4-108 |
| Q15 | BR-U4-7, BR-U4-114 |
| Q17 | BR-U4-91 |
| UC-9 | BR-U4-2, BR-U4-33 |
| tech-env.md | BR-U4-8, BR-U4-52 |

## 20. Traceability: Acceptance Criteria

The column "Acceptance criteria" of Sections 1 to 17 names the criteria that each rule serves. The other direction, from each criterion to its rules and its tests, is in `business-logic-model.md` Section 12: the 31 criteria assigned to U4, the 8 criteria of other units that U4 displays, and the 20 criteria of change request RC-4. Every one of these 59 criteria has at least one rule and at least one automated test.

## 21. Changes, Decisions, and Open Approvals

| ID | What | Decided by | State on 2026-12-16 |
| --- | --- | --- | --- |
| DD-1 | Every PDF feature is removed from the project | Xihe Xu, 2026-12-16T03:22:00Z | Decided. Rule BR-U4-4. No part of this design produces, reads, or shows a PDF |
| DC-1 | Four new read-only endpoints; added response fields; `sources` in the answer line | Xihe Xu as acting owner of U4 | Approved by the acting owner; notes appended to `components.md`, `component-methods.md`, `services.md`. Depends on G5 for who the owner is |
| DC-2 | The page takes the backend address from the environment and does not load `Settings`; the evaluation runner also takes the registry; new module `reporttrace.runtime` | Xihe Xu as acting owner of U4 | Approved by the acting owner; notes appended to the same documents |
| UC-9 | U4 reads the evidence record of a conversation after the final event | Xihe Xu as owner of U3 | Approved; notes appended to the U3 design. No code of U3 changes |
| RC-4 | F12 Document Viewer and Interactive Evidence Linking; stories US-10.1 to US-10.4 | Proposed by Xihe Xu | **Pending the approval of the team (G6).** If the team refuses, the rules that name FR-12.x are revised through the workflow |
| G5 | Xihe Xu is the owner of U4 | Jiayi Luo and the team | **Open.** Not on record |
| G2 | U2 after UC-3 | Chengcheng Chen | **Open.** Not on record |
| G3 | UC-4 (change of U0 types) | The other three owners of U0 | **Open.** Not on record |
| G4 | RC-3 | The team | **Open.** Not on record |
| TE-1, RC-5 | A JavaScript exception; a change of FR-11.3 | - | Not requested. `tech-env.md` and FR-11.3 are unchanged |

This design is the Functional Design of U4. Its own approval by the acting owner of U4 is Step 17 of the plan and is not given yet.

## 22. Changes After the Approval

The rules above were approved by Xihe Xu, acting owner of U4, on 2026-12-16T04:38:55Z. Changes that came with or after the approval are recorded here with their date; the text above is kept.

### 22.1 Change DD-2 of 2026-12-16: the Layout of the Page

Decided by Xihe Xu on 2026-12-16T04:38:55Z. The hand-drawn sketch is withdrawn as a basis of design and of acceptance, and the fixed layout of 20% / 45% / 35% is dropped. The reference is `aidlc-docs/construction/plans/u4-workspace-preview.html` (`frontend-components.md` Section 14).

| ID | Rule as revised | Requirements | Acceptance criteria | Tests | P |
| --- | --- | --- | --- | --- | --- |
| BR-U4-71 | The page has a thin top bar and three areas: the Report Library in the native sidebar, which the user can collapse; and in the main area the AI Research Assistant at the left and the Document Viewer at the right, in the proportion 55 to 45. The top bar shows the product mark and name, a control that opens and closes the Report Library, the selected company with its ticker, the ticked fiscal years, the mode, and the state of the backend and the library. The chat therefore sits beside the selection panel, and the viewer beside the chat. | FR-2.1, FR-3.1, FR-12.1, DD-2 | US-3.1 AC1 | MV-1, MV-4, PT-01, PT-59 | 1 |
| BR-U4-122 | The viewer can be enlarged and restored: the two areas of the main part change their proportion, from 55 to 45 to 35 to 65 and back, and nothing else changes. | FR-12.10 | US-10.4 AC3 | PT-57 | 2 |

Nothing else changes: BR-U4-52 (the Evidence Card at the top of the viewer), BR-U4-66 (the selection is visible in the top bar and in the line "Using"), BR-U4-68 (the Active Document is independent of the Selected Reports), and every rule on evidence, accuracy, and security hold as written. Where a rule says "header", it means the top bar. Rule BR-U4-4 (no PDF, decision DD-1) is confirmed by the same message.

Counts after the change: 123 rules; 223 planned tests (215 automated, of which 198 of priority 1 and 17 of priority 2, and 8 manual). The added test is PT-59 (`business-logic-model.md` Section 15).
