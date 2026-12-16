# U4 Functional Design Plan: API, Web Page, Launcher, and Evaluation

**Unit:** U4 (C11 API, C12 web page, C13 evaluation, C14 launcher).
**Stage:** CONSTRUCTION, Functional Design, Part 1 (Planning).
**Prepared:** 2026-12-16, at the request of Xihe Xu of 2026-12-16T02:05:05Z ("Approve U3 and Begin U4"; the complete text is in `aidlc-docs/audit.md`).
**State:** the 17 questions were answered by Xihe Xu, acting owner of U4, on 2026-12-16T03:22:00Z (Section 14). Steps 9 to 16 are done: the four design artifacts exist in `aidlc-docs/construction/u4-api-web-launcher-evaluation/functional-design/` and passed the validation of Step 15 (Section 14.7). The hand-drawn sketch arrived on 2026-12-16T03:51:38Z and is compared with the design in Section 14.6. Step 17 is done: Xihe Xu approved the Functional Design on 2026-12-16T04:38:55Z and, in the same message, changed the layout of the page (decision DD-2, Section 14.8). Every step of this plan is done. The work goes on in `u4-api-web-launcher-evaluation-code-generation-plan.md`.

How to use this plan: read Sections 2 to 9, then write one letter after each `[Answer]:` tag in Section 10. An answer may add a comment after the letter. The four design artifacts (Section 12, Part 2) are written only after the answers are complete and free of contradictions.

---

## 0. Status and Preconditions

### 0.1 Owner of U4

`unit-of-work.md` Section 2 names Jiayi Luo as the owner of U4. On 2026-12-16T02:05:05Z Xihe Xu stated that Xihe Xu takes over all of U4. This is recorded as the statement of one member: a dated note is appended to `unit-of-work.md` and to `unit-of-work-story-map.md`, and the approved text is unchanged. The confirmation of Jiayi Luo and the agreement of the team are **not on record**. This is open item **G5** (Question 1).

### 0.2 Approvals That Are Open

| Item | What is open | Who decides | Effect on U4 |
| --- | --- | --- | --- |
| G2 | U2 after change request UC-3 | Chengcheng Chen | U4 imports nothing of U2 directly, but every answer it shows comes from the changed check. A refusal can change what an answer holds |
| G3 | UC-4 in `domain.py` (fields of `RunRecord`, `FigureRow.source_report`, `StepKind.ANSWER_CHECK`) | Zheng Kang, Chengcheng Chen, Jiayi Luo | The schemas of U4 mirror these types. A refusal changes the schemas |
| G4 | RC-3 (wording of FR-3.6 and US-3.1 AC5 for faults of the system) | the team | The page shows the error `TOOL_FAILURE`. A refusal changes one error branch |
| G5 | The change of the owner of U4 | Jiayi Luo and the team | Who approves the design and the code of U4 |
| UC-8 | `calculate` with table numbers; row, column, and scale in the answer check | Chengcheng Chen | Proposed, not applied. No effect on the interfaces of U4 |
| RC-1, UC-2, RC-2 | Earlier proposals | the team | Proposed, not applied. U4 is designed for the approved rules (`USE_MOST_RECENT_REPORT` is `False`) |

No approval of another member is recorded or assumed by this plan.

### 0.3 The Construction Order

`unit-of-work.md` Section 4 says that each unit's design and code are completed and approved before the next unit starts. U3 is approved by its owner (2026-12-16T02:05:05Z). U2 after UC-3 is not approved by its owner (G2). U4 therefore starts on a base that is not fully approved, as U3 did (U3 plan, Question 1 C). Xihe Xu instructed that the open items must not stop the design work that can go on independently. Question 1 records how far this goes.

### 0.4 What Was Not Received and What Is Not on This Laptop

- **The hand-drawn sketch.** The request refers to an uploaded sketch. No image reached this session. The layout of Section 5 is built from the written description (20% / 45% / 35%, with the header). Question 17 asks for the sketch or for a confirmation of the wireframe.
  *Note of 2026-12-16:* the answer to Question 17 (03:22:00Z) accepted the wireframe and the HTML prototype as the baseline without the sketch. A photo of the sketch then arrived on 2026-12-16T03:51:38Z. It is compared with the design in Section 14.6 and in `frontend-components.md` Section 12. The text above is kept as the record of what was true when this plan was written.
- **The demo library.** `aidlc-state.md` records a demo library with 10 companies and 30 reports. It is not on this laptop: there is no `data/reporttrace.db`. The only library here is `data/live-check/` with 3 companies and 7 reports (NVDA FY2024 to FY2026, WMT FY2024 to FY2026, AAPL FY2026), built on 2026-12-15 with the local embedding model. Pfizer is not in it. Question 15.
- **The deadline.** `requirements.md` Section 10: the product must be finished by December 16, 2026. This plan was written on that date (UTC). Question 16 sets the order of the work.

### 0.5 Rules of This Stage

- No code of U4 is written before the Functional Design and then the Code Generation plan are approved.
- No paid model call. All 30 authorized calls are used. A run of the evaluation with the real model needs a new authorization of Xihe Xu.
- No approved interface or rule of U0 to U3 is changed by this plan. Every change that is needed is listed in Section 9 as a proposal.
- Nothing is committed or pushed.
- Formal documents are in English.

---

## 1. Design Requirements Already Decided by the Owner

These come from the request of 2026-12-16T02:05:05Z. They are recorded as requirements of the design and are not asked again. "Section" is the section of the request.

| ID | Requirement | Section |
| --- | --- | --- |
| DR-1 | U4 reuses U1, U2, and U3. It implements none of their logic again, builds no second agent, and never goes around the answer check | 3 |
| DR-2 | The core stack stays: Python 3.12, uv, FastAPI, Streamlit, LangChain `create_agent`, GPT-4o through the Cornell API, SQLite, Chroma, Pydantic, the four tools, `AnswerChecker`, `QuestionService`. The front-end framework is not replaced without approval | 3, 12 |
| DR-3 | The product is an "AI-Powered Financial Research Workspace". Its values are answer traceability, financial accuracy, and explainability. Interactive Evidence Linking is the main new feature of U4 | 4, 8 |
| DR-4 | Three areas under one header: Report Library (left, about 20%), Document Viewer (middle, about 45%), AI Research Assistant (right, about 35%). Each area scrolls by itself. The library can be collapsed; the viewer and the chat can be enlarged | 5 |
| DR-5 | The header shows the product name, the company and ticker, the selected fiscal years, the mode (Single-Year or Comparison), and the system status | 5 |
| DR-6 | Report Library: real companies from the backend; search by name and ticker; a company opens to its reports; each year with its real end date; newest first; 1 to 3 years of one company, also years not next to each other; tick boxes show what the AI may search; the report being read is marked; no question without a ticked year | 6 |
| DR-7 | Two separate states: **Selected Reports** (what the AI may search) and **Active Document** (what the viewer shows). A change of the Active Document changes neither the selection nor the conversation. Only a change of the company or of the ticked years starts a new conversation (FR-2.5). The chat history stays, and each earlier answer shows its company and years | 6 |
| DR-8 | No company, year, or report is hard-coded. Everything comes from the backend | 6 |
| DR-9 | Document Viewer: the whole report, section navigation, tabs for the fiscal years, the name and year of the document, a link to the original SEC filing, search in the document, zoom, fit to width, maximise, evidence highlighting, and a way back to the place read before. Page numbers only for a file with real pages | 7 |
| DR-10 | The viewer keeps the HTML, SQLite, Chroma, and RAG flow. It changes no financial data. No upload of a PDF, no online document service, no download from the SEC while a question is answered, no library that `tech-env.md` prohibits. HTML is made safe and no script of a report runs. Every document comes through a validated FastAPI endpoint | 7 |
| DR-11 | One click on a citation: find the company, year, and source report; open that report in the viewer; go to the section, passage, or table; highlight the cited text or number; show the Evidence Card (company, year, section, source, SEC link), with context and copy; offer the way back | 8 |
| DR-12 | A click on a citation changes only what the viewer shows. It never changes the selection or the conversation ID | 8 |
| DR-13 | Three kinds of citation: A passage (by evidence ID), B financial figure (filed label, year, value, unit, period, source report; row and column only where they can be matched reliably), C calculation (formula, operands with years, result, sources traced to the original figures) | 8 |
| DR-14 | A number is never located by its digits alone. Company, source report, fiscal year, metric, unit, and scale are all checked. No page number, coordinate, position, or highlight is invented. Where the place cannot be found reliably, the page shows the exact card, the section, and the link | 8 |
| DR-15 | Chat: AI on the left and user on the right with different styles; input fixed at the bottom; own scrolling; several turns; Clear Conversation; the company and years in use; suggested questions that can be clicked; copy of the answer; no double submit and no second request at the same time; 1 to 1,000 characters; English | 9 |
| DR-16 | The four parts of FR-3.7 in order. Figures as a table with metric, value, unit, fiscal year, source report, and formula. Every quote can be clicked. Notes, gaps, suggestions, scope, `limit_reached`, and the real error messages of U3 are kept. A part with no content is still shown | 9 |
| DR-17 | Research steps: a list that can be opened, built only from the real `StepEvent`, `AnswerEvent`, and `ErrorEvent` of the NDJSON stream; kept after the answer; normal step, tool error, second attempt, and limit reached look different; no inner reasoning, no unchecked draft, no invented step or progress; the page hard-codes no workflow | 10 |
| DR-18 | Comparison mode starts by itself with 2 or 3 years: quick switch between the reports, figures side by side, changed / same / only in some years, a citation for each year, citations open the right report. Notes on splits, restatements, bases, and "not comparable" are kept. The page never computes a growth rate, changes a value, converts a basis, or rounds a formatted number again | 11 |
| DR-19 | Visual direction: white and light grey, navy as the brand colour, teal for citations and evidence, right-aligned numbers, thin borders, a white "paper" for the document, few decorations, not the default Streamlit look. Targets 1440x900 and 1920x1080 and ordinary laptops. Ten page states (Section 5.5) | 12 |
| DR-20 | API: the seven approved endpoints; `QuestionService.ask()`; Pydantic validation; NDJSON stream; conversation ID; disconnect and cancel; one error shape; the company and years are checked; read-only database; health of the database and of the index. No key, no SEC contact string, and no inner exception text reaches the page. The page calls FastAPI over HTTP only. A new endpoint is first proposed as a design change | 13 |
| DR-21 | Evaluation: an own command on the existing `QuestionService` and the real tools; at least 30 questions (10 / 8 / 6 / 6); the six metrics with their targets; the set, the expected figures and sections, the runner, the automatic metrics, the rating sheet, two independent raters, disputed questions, the report, and the failure analysis. Questions and reference answers are written and cross-checked by real members. No rating and no result is invented. The eight regression scenarios of Section 14 of the request. A run with the real model needs its own authorization | 14 |
| DR-22 | `uv run reporttrace` starts FastAPI on 127.0.0.1:8000 and Streamlit on 127.0.0.1:8501, with a health check at the start, a check of the configuration, a clean stop, and clear start errors, on Windows and macOS. `reporttrace-ingest` and `reporttrace-eval` stay | 15 |
| DR-23 | Tests: `TestClient`, `AppTest`, validation, streaming, conversations, viewer, evidence linking, accuracy of the highlight, figure card, calculation tracing, comparison, empty and error states, evaluation runner, launcher, and U1 to U4 integration. All 31 acceptance criteria of U4 with tracing from requirement to test. Offline with the fake model. No check is weakened, no failing test removed, no reference answer hard-coded, no data invented | 16 |
| DR-24 | The five demo scenarios are acceptance scenarios only. No company, question, number, evidence ID, or answer of them is written into code, prompts, or logic | 17 |

---

## 2. Current Architecture and Compatibility Review

Read for this review: `CLAUDE.md`, `vision.md`, `tech-env.md`, `aidlc-state.md`, `audit.md`, `requirements.md`, `stories.md`, `execution-plan.md`, the five application design documents, `unit-of-work.md`, `unit-of-work-story-map.md`, the design documents and code summaries of U0 to U3 (with Section 11.8 of the U3 code summary), and the code and tests in the working tree. The interfaces below were read from the code, not from the documents.

### 2.1 What U4 Reuses

| Need of U4 | Existing piece | Where |
| --- | --- | --- |
| Settings, addresses, folders | `load_settings`, `Settings.library_path`, `chroma_dir`, `logs_dir`, `backend_host`, `backend_port`, `page_port` | `settings.py` (U0) |
| Read-only library | `open_library(path, read_only=True)`; it raises `LibraryNotFoundError` when the file is missing; the connection may be used from several threads | `storage/database.py` (U1) |
| Companies, years, filings | `CompanyStore.list_companies`, `get_company`, `list_fiscal_years`, `get_filing`, `get_filing_by_accession` | `storage/companies.py` (U1) |
| Passages, neighbours, sections | `PassageStore.get`, `neighbours`, `list_sections`, `list_section_titles`, `list_section` | `storage/passages.py` (U1) |
| Figures | `FigureStore.get`, `find`, `list_line_items`, `line_item_labels` | `storage/figures.py` (U1) |
| Index and its model | `PassageIndex(chroma_dir, embeddings)`, `count()`; `LibraryInfoStore.matches_embedding_model`; `embedding_model_name(settings)` | `storage/vectors.py`, `storage/library_info.py`, `agent/models.py` |
| Models | `build_chat_model`, `build_embeddings` | `agent/models.py` (U0) |
| The one agent and the answer check | `QuestionService.ask` and `clear`; `ConversationRegistry`; `new_checkpointer`; `RunLogWriter(logs_dir, secrets=...)` | `agent/` (U3) |
| Types of the events and of the answer | `QuestionRequest`, `Selection`, `StepEvent`, `AnswerEvent`, `ErrorEvent`, `CheckedAnswer`, `FigureRow`, `QuoteItem`, `ComparisonRow`, the three ID patterns | `domain.py` (U0) |
| Table rows of a passage | `table_rows`, `TableRow`, `content_words`, `names`, `cells_with` | `agent/tables.py` (U3) |
| Quote comparison | `normalise_quote`, `quote_in_passage` | `agent/checking.py` (U2) |
| Offline tests | `make_service` and `ServiceKit`; `build_sample_library`; the scripted model | `tests/fakes/` |

`pyproject.toml` already declares `fastapi`, `uvicorn`, `streamlit`, and `httpx`, and the three commands. The locked versions are FastAPI 0.168.1, Starlette 1.10.0, uvicorn 0.57.0, Streamlit 1.68.0, and httpx 0.29.0. **No new dependency is needed for the recommended design.** There is no code of U4 yet: no `api/`, `ui/`, `evaluation/`, or `launcher.py`.

### 2.2 Where the Design Documents and the Code Differ

These differences exist today. U4 is designed for the code. None of them needs a change of U0 to U3.

| # | Document | Code | What U4 does |
| --- | --- | --- | --- |
| D-1 | `component-methods.md`: `open_library` is in `reporttrace.storage` | It is in `reporttrace.storage.database`; the package exports nothing | Imports from the modules |
| D-2 | `component-methods.md`: defaults `"gpt-4o"` and `"text-embedding-3-small"` | `"openai.gpt-4o"` and `"openai.text-embedding-3-large"` (the U0 design matches the code) | Reads the settings; names no model |
| D-3 | `QuestionService(..., checker)`, a plain `InMemorySaver` | `QuestionService(model, index, passages, figures, companies, registry, run_log, checkpointer, *, model_name, tool_call_limit)`; `new_checkpointer()` | Builds the service as Section 2 of the U3 code summary shows. Already noted by UC-5 |
| D-4 | `RunLogWriter(log_dir)` | `RunLogWriter(log_dir, secrets=())` | Passes the key, the base URL, and the SEC contact string as secrets |
| D-5 | The health check compares "the embedding model" | The library stores `embedding_model_name(settings)`, for example `chroma-default:all-MiniLM-L6-v2` | Compares through `LibraryInfoStore.matches_embedding_model(embedding_model_name(settings))` |
| D-6 | `QuestionEvent` is a union | It is a `type` alias and cannot be used with `isinstance` | Matches on the three event classes |
| D-7 | `Selection.fiscal_years` is a list; `ComparisonRow.cells` by text key | A tuple; a `dict[int, ...]`; `status` may also be `incomplete` | The schemas of U4 follow the code |
| D-8 | U1 design: `get_filing_by_accession` serves the figure card | `Figure` has no accession number; it has `filing_url` and `source_fiscal_year` | The card uses `filing_url` and `get_filing(ticker, source_fiscal_year)` |
| D-9 | `Figure.concept` | Never filled; always `None` (UC-2 is not applied) | Does not show it |
| D-10 | C12: the page "requires C2 for the backend address" | `Settings` cannot be loaded without the key and the SEC contact string | Question 9 |
| D-11 | `EvaluationRunner(service, passages)` collects "the sections of the retrieved passages" | No event carries the IDs of retrieved passages | Question 8 |
| D-12 | `tech-env.md` example: `EvidenceResponse(evidence_id, ticker, fiscal_year, section, text, filing_url)` | FR-7.2 also needs the company name and the title of the section | The response adds `company_name`, `section_title`, and the label of the year |

### 2.3 What the Approved Interfaces Do Not Give

| # | Gap | Why it matters | Smallest way to close it |
| --- | --- | --- | --- |
| GAP-1 | A calculation (`CALC-nnn`) lives only in the memory of its conversation. No endpoint and no store returns it. A `FigureRow` of a calculation carries `display_value`, `formula`, and `based_on_quoted` only | Card C needs the operands, their years, and their sources | The API reads the calculation from the evidence record of the conversation when the answer is ready and sends it with the answer. No code of U3 changes (Question 8) |
| GAP-2 | No event names the passages that were retrieved | The retrieval metric (FR-11.6) | The same read as GAP-1, done by the evaluation runner (Question 8) |
| GAP-3 | No method returns a whole report | The Document Viewer | Composed in U4 from `list_section_titles` and `list_section`, cached in memory, because the library is read-only. No change of U1 |
| GAP-4 | No text search in a report | Search in the viewer | Done in U4 over the cached passages. No change of U1 |
| GAP-5 | A passage stores no position in the original HTML, and no page. The parser drops tags, links, and page breaks | The original page cannot be found from a passage | The viewer shows the stored passages. A passage is its own anchor (Section 4.1) |
| GAP-6 | The page may import only `reporttrace.api.schemas`, so it cannot use `normalise_quote` | The highlight must use the same comparison as the answer check | The API computes every highlight; the page only shows it |
| GAP-7 | `QuestionService` does not check that the company and the years are in the library | NFR-3.3 | The API checks them before `ask` (`TICKER_NOT_FOUND`, `YEAR_NOT_AVAILABLE`), as C11 says |
| GAP-8 | The filed revenue of a company can be another line than the one a user asks for. In the local library the revenue of Walmart for FY2025 is the filed concept "Revenue from Contract with Customer, Excluding Assessed Tax" (674,538 million, the row "Net sales"); "Total revenues" (680,985 million) stands only in the report text | The location of a figure must not join the two | The strict rule of Section 4.3. This is also regression scenario 1 of the evaluation |

### 2.4 Where the Request Goes Beyond the Approved Documents

| # | Request | Approved text | Result |
| --- | --- | --- | --- |
| X-1 | A Document Viewer with the whole report, and Interactive Evidence Linking | `requirements.md` has no viewer. FR-7.2 to FR-7.4 give cards only. Section 14 puts charts and uploaded PDFs out of scope (the request asks for neither) | A change of the requirements: **RC-4** (Question 2) |
| X-2 | Three areas; the chat on the right | FR-2.1 "The sidebar lists the companies"; FR-3.1 "The chat sits beside the selection panel"; `tech-env.md`: "Selection in the sidebar, chat in the main area with `st.chat_message`, evidence cards in `st.expander`" | Compatible when the Report Library is the sidebar and the viewer and the chat share the main area (Question 5). The cards stay in `st.expander` |
| X-3 | A real PDF reader | `tech-env.md` prohibits PyPDF2, pypdf, pdfplumber, PyMuPDF, and PDF loaders: "The MVP has no PDF input; reports come from EDGAR as web pages". Selenium and Playwright are prohibited, so no browser can print a PDF in the build | Options A and B are not recommended (Section 4.1, Question 3) |
| X-4 | Smooth scrolling to a highlight, clickable inline citations | `tech-env.md`: "No other programming language; there is no JavaScript front end" | The recommended design uses no JavaScript (Section 4.2, Question 4) |
| X-5 | New endpoints: report metadata, the whole document, section navigation, evidence location, calculation sources | `components.md` and `component-methods.md` list seven endpoints | A change of the application design: **DC-1** (Question 7) |
| X-6 | The API reads the evidence of a conversation | U3 `business-logic-model.md`: "U4 calls `QuestionService.ask` and `clear` and nothing else" | A note for U3: **UC-9** (Question 8) |
| X-7 | The owner of U4 | `unit-of-work.md`: Jiayi Luo | **G5** (Question 1) |
| X-8 | Tests of the viewer, of the linking, and of the launcher | `unit-of-work.md` lists `TestClient` tests, one `AppTest` smoke test, and the evaluation tests | More tests than approved; no conflict |
| X-9 | Evaluation questions by the deadline | FR-11.3: all four members write a share and another member checks each one | Question 14 |

---

## 3. Feature Classification

Classes: **E** an existing approved requirement; **D** a design choice of U4 inside the approved requirements; **C** needs a formal change (Section 9) before it is built; **O** optional. Priority: **Must** is built first; **If time** is built after every Must item works and is tested. Question 16 confirms this line.

| # | Feature | Class | Priority | Basis |
| --- | --- | --- | --- | --- |
| F-01 | Companies from the backend; exactly one is selected | E | Must | FR-2.1, US-2.1 AC1 |
| F-02 | Fiscal years with label and end date, newest first | E | Must | FR-2.2, US-2.1 AC2 |
| F-03 | 1 to 3 years, also not next to each other; mode by the number of years | E | Must | FR-2.3, US-2.1 AC3, AC4 |
| F-04 | No question while no year is ticked | E | Must | US-2.1 AC5 |
| F-05 | The selection is always visible; each answer shows its selection; a note marks a change | E | Must | FR-2.5, NFR-8.2, US-2.2 AC1 to AC3 |
| F-06 | Search of the library by name and ticker; a company opens to its reports | D | Must | DR-6 |
| F-07 | The library can be collapsed | D | Must | DR-4 (the sidebar does this itself) |
| F-08 | Header with product, company, years, mode, and status | D | Must | DR-5, D10 |
| F-09 | A click on a report opens it in the viewer; the report being read is marked | C (RC-4) | Must | DR-6, DR-7 |
| F-10 | Document Viewer: the whole report as stored, with section navigation, year tabs, the document name, and the link to the SEC filing | C (RC-4, DC-1) | Must | DR-9, DR-10 |
| F-11 | The viewer goes to a cited passage and highlights it; way back to the place before | C (RC-4, DC-1) | Must | DR-11, DR-14 |
| F-12 | Search inside the document | C (DC-1) | If time | DR-9 |
| F-13 | Zoom and fit to width | C (DC-1) | If time | DR-9 |
| F-14 | Maximise the viewer or the chat | D | If time | DR-4, DR-9 |
| F-15 | A second tab with the original layout of the filing (made safe) | C (DC-1) | O | Option C2, Section 4.1 |
| F-16 | Page numbers | not built | - | The stored reports have no real pages (DR-9, DR-14) |
| F-17 | Evidence Card A: passage with the quoted words highlighted, company, year, section, SEC link, context, copy | E | Must | FR-7.2, FR-7.3, US-7.1 AC2 to AC4, AC6 |
| F-18 | Figure Card B: filed label, year, value, unit, period, filing link, and the report the value came from | E | Must | FR-7.4, US-7.2 AC1 to AC3 |
| F-19 | A quoted figure opens a passage card, and its row and year column are marked in the cited passage | E for the card; C (DC-1) for the row | Must | US-7.2 AC4, DR-13 |
| F-20 | A filed figure is located in the text of its source report by the strict rule | C (DC-1) | If time | DR-13, DR-14 |
| F-21 | Calculation Card C: formula, operands with years, result; each operand opens its own card | C (UC-9) | Must | US-6.2 AC1 (display), DR-13 |
| F-22 | Chat: question of 1 to 1,000 characters, several turns, Clear Conversation, English | E | Must | FR-3.1, US-3.1 AC1, AC9, US-3.2 AC3 |
| F-23 | The four parts in order; an empty part is still shown | E | Must | FR-3.7, US-3.1 AC2, US-8.2 AC4 |
| F-24 | Figures table with metric, value, unit, year, source report, formula | E | Must | FR-3.7, DR-16 |
| F-25 | Notes, gaps, scope, `limit_reached`, and suggestions of U3 are shown as they come | E | Must | US-3.1 AC4, US-9.1 AC3 (display) |
| F-26 | No double submit; the input is locked while a question runs | D | Must | DR-15 |
| F-27 | Copy of the answer | D | Must | DR-15 |
| F-28 | A Stop control for a running question | O | If time | DR-20 (the backend part, cancel on disconnect, is Must) |
| F-29 | Starter questions before the first answer (neutral wording, no company named) | O | If time | DR-15, DR-24 |
| F-30 | Research steps, kept with the answer | E | Must | FR-4.1, FR-4.2, US-4.1 AC3, US-4.2 AC2 |
| F-31 | The steps appear while the agent works | E (Should) | Must | FR-4.3, US-4.2 AC1. It costs nothing more once the stream exists |
| F-32 | Comparison: rows with changed / same / only in some years, one column for each year, the year on every citation | E | Must | FR-5.2, US-5.1 AC2, AC3 |
| F-33 | Figures of several years side by side (a layout of the returned rows; no value is computed) | D | Must | DR-18 |
| F-34 | The seven approved endpoints, validation, one error shape, the stream, cancel on disconnect, health | E | Must | C11, NFR-3.1, NFR-3.3, NFR-5.1, D10 |
| F-35 | New endpoints for the viewer and the location of evidence | C (DC-1) | Must for F-10 and F-11 | DR-20 |
| F-36 | Message when the backend cannot be reached; message for an error of the library | E | Must | NFR-5.3, US-3.1 AC7 |
| F-37 | Evaluation command, runner, six metrics, rating sheet, report with failure analysis | E | Must | FR-11.4 to FR-11.7, D8, D9 |
| F-38 | Regression tags for the eight scenarios of the request | D | Must | DR-21 |
| F-39 | Launcher with a check of the configuration, a health check at the start, and a clean stop | E, D | Must | NFR-7.1, DR-22 |
| F-40 | Theme and style (navy, teal, paper) | D | Must for the theme; polish if time | DR-19 |
| F-41 | The ten page states | D | Must | DR-19 |

---

## 4. Technical Feasibility Analysis

What this section rests on: the installed packages were read (signatures and documentation of Streamlit 1.68.0, FastAPI 0.168.1, Starlette 1.10.0), and the local library was queried read-only. **Nothing was run in a browser.** `tech-env.md` prohibits Selenium and Playwright, so the look of the page can only be checked by a person (Section 4.7).

### 4.1 The Document Viewer: Options A, B, and C

Facts that decide this. A 10-K is filed on EDGAR as a web page, not as a PDF. The library keeps each report as 210 to 333 passages of plain text in 35 to 41 sections with titles; a passage has an evidence ID, a section, and a position. It keeps no page, no coordinate, and no place in the original HTML. The raw HTML file (1.6 to 2.1 MB) stays under `data/raw/` on the machine that built the library.

| | A: official PDF | B: PDF generated at build time | C1: reader view of the stored report | C2: original HTML, made safe |
| --- | --- | --- | --- | --- |
| What it shows | A PDF of the company | A PDF printed from the HTML, labelled "Generated PDF" | The passages of the library in order, on a white page, with the section titles | The page as the SEC serves it, with its tables |
| Development cost | High. EDGAR has no official PDF of the filing. A PDF from an investor site is another document with other pages, a new download source, and a new check | High. It needs a renderer. A browser is not allowed (Playwright, Selenium). Other renderers are new dependencies with system libraries that are hard to install on Windows | Low. The data, the sections, and the IDs exist | Medium to high. A safe copy must be made of every file, and each passage must be found again in the HTML |
| `tech-env.md` | Conflict: every library that reads the text of a PDF is prohibited | Conflict: the same, and the renderer | No conflict; no new dependency | No conflict (`beautifulsoup4` and `lxml` are already used by U1) |
| Accuracy of the evidence location | Cannot be reliable: a passage would have to be found in the PDF text, which may not be read | The same. The pages are made by the generator; a page number would look official and is not | **Exact.** The anchor is the evidence ID. The text is the text the agent read and the answer check compared | Partly. No position is stored, so a passage is matched by its text; where the match is not exact there is no anchor |
| Highlight | Needs coordinates in the PDF | The same, or a PDF reader in JavaScript | A `mark` around the checked characters, placed by the server | A `mark` only where the text was found again |
| Windows and macOS | The PDF readers of the browsers differ | The same | Plain HTML and CSS | Plain HTML and CSS; the inline styles of each filer differ |
| Tests | The highlight cannot be tested offline | The same | The page is a text that `TestClient` returns: anchor, mark, escaping, and "no script" are plain assertions | Testable, with many special cases across filers |
| Other limits | The request allows no upload and no download while a question is answered | The raw file is needed at build time | A table is shown as its text lines, one line for each row. The original fonts and column lines are not shown | The raw files are needed at run time; they exist only where the library was built |

**Recommendation: C1 as the viewer (Must), C2 as an optional second tab only if time is left, A and B not built.** The request sets this order itself: where a PDF lowers the accuracy of the location or breaks a technical rule, reliable reading and location come first. C1 still gives the reader of a PDF tool what matters: a paper-like page, an outline of the sections, the place in the document ("passage 142 of 318"), search, zoom, fit to width, tabs for the years, and the link to the original filing.

Limits of C1 that the page states openly:
- It shows the report **as the library stores it**. The header of the viewer says "Text of the filing as stored in the library" and links to the original on sec.gov.
- There are no pages, so there are no page numbers. Previous and Next move by section.
- A table row is one line of text. The characters of a line are never changed, reordered, or reformatted (`$`, brackets for negative numbers, `%`, and footnote marks stay). A first version shows the line as stored and marks the row and the cell that were located. Aligning the cells in columns is polish for later and must pass a test that proves no character is lost.

### 4.2 How the Viewer Is Shown in Streamlit

| | V1: a document page from FastAPI in a frame | V2: Streamlit elements only | V3: a JavaScript component |
| --- | --- | --- | --- |
| How | The backend builds one HTML page for a report (Python, escaped text, CSS, no script). The page shows it with `st.iframe(url, height=...)`. The URL ends with `#p-<evidence ID>`, so the browser itself scrolls to the passage | A scrolling `st.container` holds a window of passages that starts at the cited passage; "earlier" and "later" buttons load more | A component with `st.components.v2` scrolls smoothly and reports clicks |
| Whole report in one scroll | Yes | No, a window | Yes |
| Jump to the evidence | By the browser, with the fragment of the URL | By rendering the window again | By script |
| `tech-env.md` | No JavaScript, no new language, no new dependency | The same | Conflict: "there is no JavaScript front end". It needs an exception from the team |
| Tests | The document page with `TestClient`; the URL the page builds with `AppTest` | `AppTest` | Not testable without a browser tool |
| Risks | It must be looked at once in a real browser. The page cannot read how far the user scrolled, so "back" returns to the anchor that was open before, not to the exact line | Heavy reruns; the scroll position after a rerun is not under control | Trusted code that the team must maintain |

**Recommendation: V1.** All the logic that must be right (which passage, which characters, which row, what is escaped) is Python in the backend and is tested offline. The page only builds a URL. If a browser refuses the frame, the Evidence Card, which is made of Streamlit elements, still shows the passage with its highlight, so FR-7.2 and FR-7.3 hold without the viewer.

Safety of the document page (DR-10): every character from the library is escaped; the page holds no script, no form, no link, and no outside resource; it is sent with a Content-Security-Policy that allows no script and no network request and names the Streamlit page as the only place that may frame it. The frame comes from another origin (port 8000) than the Streamlit page (port 8501), so it cannot reach the session of the page. CORS stays off: a frame needs none.

### 4.3 Location and Highlight of Evidence

The rule for all three kinds: **a mark is shown only where the checks below pass. Otherwise the card, the section, and the link are shown, and the card says that the place was not marked.** Nothing here goes around the answer check: the location works on an answer that is already checked and adds no claim to it.

**A. Passage.** The evidence ID names the company, the year, the section, and the position, and it is the anchor in the viewer. For a quote, the words are found in the passage with the same comparison as the answer check (quotation marks and dashes unified, white space collapsed, case kept) and exactly these characters are marked. For a sentence that cites a passage without a quote, the passage is framed and no word inside it is marked: the answer does not say which sentence it used, and the page does not guess. The page may not import the check (GAP-6), so the API finds the positions and sends them with the answer. U4 writes a small function that returns positions; a contract test proves on every passage of the test library, and on generated text, that it compares exactly as `normalise_quote` does. U2 is not changed.

**B1. A figure quoted from the text** (`quoted` is true; `source_id` is an evidence ID). The rows of the cited passage are read with `table_rows` of U3. The cell is marked when all of this holds: one cell writes `display_value` and is not a percentage; the heading of the table gives the years of the columns; the year of that column is the calendar year in which the fiscal year of the row ended (from the filing record); and exactly one cell of the passage passes. Otherwise only the passage is shown.

**B2. A filed figure** (`source_id` is a figure ID). A filed figure comes from the financial data that the company filed with its report, not from a passage. The card always shows it from `FigureStore.get`. A row in the text of the **source report** is marked only when all checks pass:

| Check | Rule |
| --- | --- |
| Company and report | Only passages of the same ticker and of `source_fiscal_year` are read |
| Metric | Every content word of the row label is a word of the filed label or of the label of the line item (`names` and `content_words` of U3) |
| Fiscal year | The heading gives the years, and the year of the column is the calendar year of the end of the period of the figure |
| Unit and scale | For a per-share unit the cell has no scale. Otherwise the heading or the row label names the scale (thousands, millions, billions) |
| Amount | The cell times the scale equals the filed value exactly, compared as decimals without the sign (a statement may print a payment in brackets) |

When several rows pass, each one is a true place of the same number (for example in Item 7 and in Item 8); the viewer opens the first one and the card gives the count. When none passes, the card says "Not located in the report text". Checked with a read-only probe on the local library on 2026-12-16: the capital expenditure of Walmart for FY2025 is located in 2 rows and its operating cash flow in 2 rows; the diluted earnings per share of NVIDIA for FY2025 is located in 1 row; the filed revenue of Walmart is located in **no** row, because its row is "Net sales" and its filed label is another wording (GAP-8). That is the intended result of DR-14. The probe is not product code.

**C. Calculation.** The card shows the formula, the result, and each operand with its year and its source, as `calculate` recorded them. Each operand is a filed figure (card B2) or a number quoted from a passage (card A or B1), and a click opens that card. The page computes nothing.

### 4.4 Scrolling, Collapsing, Enlarging

| Need | How | Note |
| --- | --- | --- |
| The library scrolls by itself and can be collapsed | It is the Streamlit sidebar | Built in |
| The viewer scrolls by itself | The frame has its own scroll bar | Built in |
| The chat scrolls by itself, the input stays below it | Messages in `st.container(height=...)`; `st.chat_input` is the last element of the column under it | `st.chat_input` is pinned to the page only in the main body; in a column it stands where it is written |
| The areas fill the window | A style block (CSS only, through `st.html`) sets the heights from the height of the window, addressed by the `key` of each container | If the style is not applied, the fixed heights in pixels remain |
| Enlarge the viewer or the chat | A view mode in the session state changes the widths of the two columns: split, viewer, or assistant | No script |

### 4.5 What Streamlit 1.68.0 Supports

| Interaction | Support | Limit |
| --- | --- | --- |
| Three areas under a header | Yes: sidebar, two columns, a horizontal container for the header | The own toolbar of Streamlit is reduced by a start option of the launcher |
| A citation that can be clicked | Yes, as a small button after its sentence | Not as a link inside the sentence: a link loads the page again and the session is lost |
| The viewer opens the cited report and place | Yes (V1) | Section 4.2 |
| Way back | To the anchor that was open before | Not to the exact line |
| Steps while the agent works | Yes: the page reads the stream and writes each step into a placeholder | |
| No second question while one runs | Yes: `st.chat_input(submit_mode="disable")` and a busy flag; the widgets are drawn disabled during a question | Any click on a widget stops a running script in Streamlit, so the lock is needed for the answer to arrive |
| Stop a question | Possible with `submit_mode="stop"` | It takes effect when the next event arrives |
| Copy | Yes: `st.code` has a copy button | |
| AI left, user right | Yes: `st.chat_message` and CSS | |
| Search in the document | Yes: the backend searches; the hits are a list; a click opens the hit | Not a "find as you type" |
| Zoom, fit to width | Yes: a parameter of the document page sets the size of the text and the width of the page | |
| Tests | `AppTest` for state, widgets, and messages; `TestClient` for the document page | No test of pixels |

### 4.6 The Stream, Cancel, and Double Submit

- `POST /api/questions` is a plain `def` endpoint that returns a `StreamingResponse` with one JSON object for each line. Starlette runs a normal generator in its thread pool, which is what `ask` needs (it is synchronous).
- When the client goes away, the API closes the iterator of `ask`. U3 then rolls the question back, logs it as cancelled, and frees the conversation. How Starlette 1.10.0 reports the disconnect is proved by a test in Code Generation, not assumed here.
- A second request for a conversation that is busy gets `CONVERSATION_BUSY` from U3; the page never sends one because of the lock.

### 4.7 What Cannot Be Verified in This Stage

- The look of the page, the frame, and the jump to the anchor in Chrome, Edge, and Safari. A checklist for a person is part of the run verification.
- What the real model does. No paid call is authorized.

---

## 5. UI/UX Design Proposal

A visual prototype is in `aidlc-docs/construction/plans/u4-ui-prototype.html`. It is one static file (HTML and CSS, no script) that opens in any browser. It shows the layout, the colours, and five of the ten page states. The companies, labels, dates, figures, and passage text in it were copied from the local library on 2026-12-16; the wording of the answers in it is an illustration and was not produced by the model. It is a drawing for this review and not a part of the product.

### 5.1 Layout

Wireframe 1: single-year research, after a click on citation [1] of a quoted figure.

```
+----------------------------------------------------------------------------------------------------------------------+
| ReportTrace  AI-Powered Financial Research Workspace                                                                 |
| Company: Walmart Inc. (WMT) | Years: FY2025 | Mode: Single-Year | Status: Library ready                              |
+----------------------------+------------------------------------------------+----------------------------------------+
| REPORT LIBRARY      [<<]   | DOCUMENT VIEWER                    [Enlarge]   | AI RESEARCH ASSISTANT   [Clear]        |
| [ Search name, ticker  ]   | Walmart Inc. Form 10-K, FY2025                 | Using: WMT | FY2025                    |
|                            | (ended Jan 31, 2025) - text as stored          |                                        |
| v Walmart Inc. (WMT)       | [FY2026] [FY2025*] [FY2024]                    |            What were total revenues    |
|   [ ] FY2026               | Section [Item 8 Financial St.. v] [<] [>]      |                in fiscal 2025? (you)   |
|       ended Jan 31, 2026   | Passage n of N  [Back to where I was]          | (AI) based on WMT FY2025               |
|   [x] FY2025    < reading  | Find [__________] [Go]  Zoom [-] 100% [+]      |  v Research steps (4)                  |
|       ended Jan 31, 2025   | [Open the original filing on sec.gov]          |    1 Searching the FY2025 report ..    |
|   [ ] FY2024               | +- Evidence [1] -------------------------+     |    2 Reading Item 8 ..                 |
|       ended Jan 31, 2024   | | Quoted figure | Walmart Inc. | FY2025  |     |    3 Checking the answer ..            |
| > NVIDIA CORP (NVDA)       | | Item 8 | WMT-FY2025-ITEM8-0009         |     |  ANSWER                                |
| > Apple Inc. (AAPL)        | | Row and year column marked             |     |   Total revenues were ... [1]          |
|                            | | [Before/after] [Copy source] [SEC]     |     |  FIGURES                               |
| -------------------------- | +----------------------------------------+     |   Metric | Value | Unit | FY | Src     |
| AI may search:             |   Consolidated Statements of Income            |   Total revenues | 680,985 | .. [1]    |
| WMT FY2025                 |   (Amounts in millions ...) 2025 2024 2023     |  WHAT THE COMPANY SAYS                 |
| 1 of 3 years ticked        |   Net sales $ 674,538 $ 642,637 $ 605,881      |   "..." [2]                            |
|                            |   Membership and other income 6,447 ...        |  NOT FOUND IN THE REPORTS              |
| [x] = the AI may search    | > Total revenues [680,985] 648,125 611,289     |   Nothing is missing.                  |
| name = open in viewer      |   Cost of sales 511,753 490,142 463,721        |  [Copy answer]  Next: [..] [..]        |
|                            |   ...                                          | -------------------------------------- |
| (scrolls by itself)        | (white page; scrolls by itself)                | [ Ask about the ticked reports  ][>]   |
+----------------------------+------------------------------------------------+----------------------------------------+
```

Text alternative: a header across the page; under it three areas. Left: the Report Library with a search box, the companies, the reports of the open company with tick boxes and end dates, a mark on the report being read, and a summary of what the AI may search. Middle: the Document Viewer with the name of the document, tabs for the fiscal years, section navigation, the place in the document, search, zoom, the link to the original filing, the Evidence Card, and the text of the report with the cited row and cell marked. Right: the AI Research Assistant with the selection in use, the question on the right, the answer on the left with its research steps and its four parts, the copy control, the suggested questions, and the input at the bottom.

Wireframe 2: comparison of two years, after a click on citation [2] of a filed figure.

```
+----------------------------------------------------------------------------------------------------------------------+
| ReportTrace  AI-Powered Financial Research Workspace                                                                 |
| Company: NVIDIA CORP (NVDA) | Years: FY2025, FY2024 | Mode: Comparison | Status: Library ready                       |
+----------------------------+------------------------------------------------+----------------------------------------+
| REPORT LIBRARY      [<<]   | DOCUMENT VIEWER                    [Enlarge]   | AI RESEARCH ASSISTANT   [Clear]        |
| [ Search name, ticker  ]   | NVIDIA CORP Form 10-K, FY2025                  | Using: NVDA | FY2025, FY2024           |
| > Walmart Inc. (WMT)       | [FY2026] [FY2025*] [FY2024]                    |  FIGURES BY YEAR                       |
| v NVIDIA CORP (NVDA)       | +- Evidence [2] -------------------------+     |   Metric      | FY2025  | FY2024       |
|   [ ] FY2026               | | Filed figure | Earnings Per Share,     |     |   Diluted EPS | .. [2]  | .. [3]       |
|   [x] FY2025    < reading  | | Diluted | FY2025 | 2.94 USD/shares     |     |  COMPARISON                            |
|   [x] FY2024               | | Period Jan 29, 2024 to Jan 26, 2025    |     |   Aspect | FY2025     | FY2024         |
| > Apple Inc. (AAPL)        | | Source report: FY2025 | located: 1 row |     |   ..     | text [4]   | text [5]       |
| -------------------------- | +----------------------------------------+     |   status: changed                      |
| AI may search:             |   Net income per share:                        |   ..     | text [6]   | (nothing)      |
| NVDA FY2025, FY2024        |   Basic $ 2.97 $ 1.21 $ 0.18                   |   status: only in some years           |
| 2 of 3 years ticked        | > Diluted $ [2.94] $ 1.19 $ 0.17               |  NOTES (as the answer gives them)      |
+----------------------------+------------------------------------------------+----------------------------------------+
```

Text alternative: the same three areas. The header shows two years and "Comparison". The viewer shows the card of a filed figure with its period, its source report, and the result of the location, and the marked row. The assistant shows the figures by year and the comparison rows with one column for each year and the status of each row.

How the three areas are built (Question 5): the Report Library is the Streamlit sidebar, set to about 20% of the window. The main area has two columns in the ratio 45 to 35. This keeps FR-2.1 ("The sidebar lists the companies"), FR-3.1 ("The chat sits beside the selection panel"), and the web page rule of `tech-env.md` as they are written.

### 5.2 Components

| Component | Content | Data from |
| --- | --- | --- |
| Header | Product name; company and ticker; ticked years; mode; status chip (opens the details of the health check) | Session state; `GET /api/health` |
| Report Library | Search box; one row for each company that opens to its reports; for each report a tick box (the AI may search it), its label with the end date, and a button on the name that opens it in the viewer; a mark on the report being read; the summary "AI may search" | `GET /api/companies` |
| Viewer toolbar | Document name and year; year tabs of the company of the document; section list; previous and next section; place in the document; back; search; zoom; fit; enlarge; link to sec.gov | `GET /api/reports/{ticker}/{fiscal_year}` (new) |
| Evidence Card | One card at a time, in an `st.expander` above the document: kind (passage, quoted figure, filed figure, calculation), company, year, section, IDs, what was marked or why nothing was marked, context, copy, link | The answer event; `GET /api/evidence/...`; `GET /api/figures/...` |
| Document | The frame with the document page | `GET /api/reports/{ticker}/{fiscal_year}/document` (new) |
| Assistant header | "Using: company and years"; Clear Conversation | Session state |
| Turn | The question (right); the answer (left) with the label of its selection, the research steps, the four parts, the notes, the copy control, and the suggested questions | The events of `POST /api/questions` |
| Citation | A small teal button with a number after its sentence, row, or quote; its help text names the kind and the year | The answer event |
| Input | `st.chat_input`, 1 to 1,000 characters, locked while a question runs or while no year is ticked | Session state |

The four parts of an answer are always drawn in the order of FR-3.7: **Answer**, **Figures**, **What the company says**, **Not found in the reports**. A part with no content says so ("No figures in this answer.", "Nothing is missing."). The notes of the answer check (limit reached, restated values, stock splits, "not comparable", bases) are shown in full above the parts, as the answer gives them.

### 5.3 State Model

The page keeps two things apart (DR-7).

| State | Meaning | Kept in |
| --- | --- | --- |
| **Selected Reports** | One company and 1 to 3 fiscal years that the AI may search. It becomes the `Selection` of the next question | `selected_ticker`, `selected_years` |
| **Active Document** | The one report the viewer shows, with the place and the marks | `active_document`, `viewer_target`, `viewer_history` |
| Conversation | The ID from the last final event; the turns on the page | `conversation_id`, `turns` |
| Card | The Evidence Card that is open | `card` |
| Work | A question is running; the view mode; the search text of the library | `busy`, `view_mode`, `library_query` |

| Event | Selected Reports | Active Document | Conversation | Chat on the page |
| --- | --- | --- | --- | --- |
| Tick or untick a year of the selected company | Changes | Same (the first report ticked opens when no document is open yet) | The old one is cleared on the backend; the next question starts a new one | Stays; a note "The selection changed" is added |
| Tick a year of another company | That company with that one year; the earlier ticks are removed | Same | As above | Stays; the note is added |
| Click on the name of a report | Same | Changes | Same | Same |
| Year tab in the viewer | Same | Changes | Same | Same |
| Click on a citation (of any turn) | Same | Opens the report and the place of the citation | Same | Same |
| Back | Same | The place before | Same | Same |
| Section, search hit, zoom | Same | Place or look changes | Same | Same |
| Send a question | Same | Same | Continues, or starts | A new turn |
| Clear Conversation | Same | Same | Cleared on the backend | Emptied |
| The backend answers with another conversation ID than the one sent (for example after a restart) | Same | Same | The new ID is kept | Stays; a note says that earlier turns are not used |

A citation of an old turn still works after the selection changed: a passage and a filed figure are read from the library by their ID, and the details of a calculation are kept with the turn.

### 5.4 Flows

**Ask a question.**
1. The user types 1 to 1,000 characters and sends. The page locks its controls and draws again.
2. The page posts the question with the Selected Reports and the conversation ID.
3. For each step line the page adds the step to the open list "Research steps".
4. On the answer line the page stores the turn (answer, steps, sources, selection, conversation ID) and draws the four parts. On the error line it stores the error with the steps done so far and draws an error box, never an answer.
5. The page unlocks.

**Click a citation.**
1. The page reads the kind of the ID from the sources of the turn: passage, filed figure, or calculation.
2. Passage or quoted figure: the Active Document becomes the report of the passage; the target is the passage with the positions of the quote or of the row and cell, where the answer event gives them; the card is A (or B1).
3. Filed figure: the page asks the backend for the card and for the location. Located: the Active Document becomes the source report and the row is marked. Not located: the document does not move; the card says so and gives the section list and the link.
4. Calculation: the card C is shown with its operands as citations. The document moves only when the user clicks an operand.
5. The place before is pushed on the history, so that Back returns to it.
6. The Selected Reports and the conversation ID are not touched.

**Change the selection.** The tick boxes change the Selected Reports at once. The page clears the old conversation on the backend, forgets its ID, and adds the note to the chat. Earlier turns keep their own label.

**Clear.** The page clears the conversation on the backend and empties the chat. The selection and the document stay.

### 5.5 The Ten Page States

| # | State | When | Library | Viewer | Assistant |
| --- | --- | --- | --- | --- | --- |
| 1 | Initial / Welcome | First load, backend ready, nothing ticked, no document | Companies listed, none open | A white page with three short steps: open a company, tick the years, ask | A welcome line; input locked with the hint "Tick at least one fiscal year" |
| 2 | No report selected | The user unticked every year (a chat may exist) | "AI may search: nothing" in the warning colour | Unchanged | Input locked with the same hint; earlier turns stay |
| 3 | Single-year research | One year ticked | One tick | A document can be open | Header "Single-Year"; input open |
| 4 | Multi-year comparison | Two or three years ticked | Two or three ticks | Tabs switch between the reports | Header "Comparison"; answers show the comparison |
| 5 | Agent processing | A question runs | Controls locked | Reading still works inside the frame | The steps appear one by one; a line "Working ..." with no percentage |
| 6 | Answer with citations | The answer line arrived | Unlocked | Unchanged until a citation is clicked | Four parts, citations, notes, copy, suggestions |
| 7 | Evidence highlighting | A citation was clicked | The report of the citation is marked as being read | The card and the marked place | Unchanged |
| 8 | No evidence found | The answer has no supported statement, or its scope is `outside_reports` or `other_company`; or a card gets `EVIDENCE_NOT_FOUND` | Unchanged | For a card: "Evidence not found" in the card, no crash | The note and the gap list of the answer, the suggestions of U3; no invented text |
| 9 | Backend unavailable | The health request fails | "The backend cannot be reached" and a Retry button | A plain message | Input locked; the turns already on the page stay |
| 10 | API or library error | The health check reports no library or another embedding model; or a request returns an error; or the stream ends with an error line | The status chip is red and names the problem | Message of the error | The message of the error as the backend gives it, with the steps so far; never an unchecked answer |

### 5.6 Visual Direction

| Token | Value | Use |
| --- | --- | --- |
| Background | `#F4F6F9` | The page behind the areas |
| Surface | `#FFFFFF` | Areas, cards, the paper of the document |
| Border | `#E1E6EE`, 1 px | All separations; no shadow except a soft one under the paper |
| Navy | `#0B2545` | Header, product name, titles, the primary button |
| Teal | `#0F766E` | Citations, the Evidence Card, links, focus |
| Teal tint | `#D7F2EE` | The marked passage, row, and words |
| Text | `#1B2430`; muted `#5B6778` | Body; labels |
| States | error `#B42318`, warning `#B54708`, ready `#067647` | Status chip, error box, tool error step |
| Interface type | The system font of the laptop (`system-ui`, Segoe UI, SF) | No font is loaded from the network |
| Document type | A serif (`Georgia`, `Times New Roman`) at 15 px, line height 1.6, page width up to 820 px | The reading page |
| Numbers | Right-aligned in tables, with tabular digits | Figures table, comparison |
| Shape | Corners of 6 px; spacing in steps of 4 px; dense rows | A research tool, not a landing page |

The theme is set by start options of Streamlit and by one style block. Targets: 1440x900 and 1920x1080; on a narrower laptop the library collapses and the two columns stay.

### 5.7 Further Interaction Ideas

Each one is optional (class O) and is built only after the Must items.

| Idea | Why |
| --- | --- |
| "Sources of this answer": a short list of every citation of a turn under the answer | A reviewer can walk through all sources of an answer without hunting for the numbers in the text |
| "Copy source" writes one citation line: company, form, fiscal year with end date, section, evidence ID, URL | Ready for a research note (US-7.1 AC4, US-7.2 AC3) |
| One colour chip for each fiscal year, the same in the library, the tabs, the comparison, and the citations | In a comparison the user sees which report a citation opens before clicking |
| The status chip opens the facts of the library: companies, reports, the date it was built, whether the index fits | Trust in the data; a quick check before a demo |
| A trail of the last places in the viewer, not only one step back | Following a calculation leads through several figures |
| A line under each answer: number of steps and seconds, from the real events | Explains the waiting time; no invented progress |

---

## 6. API Design Proposal (C11)

### 6.1 Endpoints

| Endpoint | State | Returns | Errors |
| --- | --- | --- | --- |
| `GET /api/health` | Approved | `status` (`ok` or `degraded`), `library_loaded`, `index_ready`, `embedding_model_matches`, the numbers of companies and reports, the date the library was built, and a list of problem codes. No path, no key, no contact string | none |
| `GET /api/companies` | Approved | The companies with name and ticker; for each fiscal year its number, label, and end date, newest first | `LIBRARY_NOT_READY` |
| `POST /api/questions` | Approved | The NDJSON stream of Section 6.2 | Before the stream: `VALIDATION_ERROR`, `TICKER_NOT_FOUND`, `YEAR_NOT_AVAILABLE`, `LIBRARY_NOT_READY` |
| `DELETE /api/conversations/{conversation_id}` | Approved | 204; an unknown ID does nothing | `VALIDATION_ERROR` |
| `GET /api/evidence/{evidence_id}` | Approved; fields added | The passage with company name, ticker, fiscal year and its label, section and its title, text, and filing URL | `VALIDATION_ERROR`, `EVIDENCE_NOT_FOUND` |
| `GET /api/evidence/{evidence_id}/context` | Approved | The passage before and the passage after in the same section; either can be missing | `VALIDATION_ERROR`, `EVIDENCE_NOT_FOUND` |
| `GET /api/figures/{figure_id}` | Approved; fields added | Filed label, name of the line item, fiscal year, value as filed, unit, period, the fiscal year and label of the source report, filing URL | `VALIDATION_ERROR`, `FIGURE_NOT_FOUND` |
| `GET /api/reports/{ticker}/{fiscal_year}` | **New (DC-1)** | The report: company, label, end date, filing date, accession number, filing URL, number of passages, and its sections in order (label, title, first evidence ID, number of passages) | `TICKER_NOT_FOUND`, `YEAR_NOT_AVAILABLE` |
| `GET /api/reports/{ticker}/{fiscal_year}/document` | **New (DC-1)** | The document page (HTML) of Section 4.2. Parameters, all validated: the evidence ID to mark, the positions of the words, the row and the cell, the search words, the zoom | as above; `EVIDENCE_NOT_FOUND` |
| `GET /api/reports/{ticker}/{fiscal_year}/search?q=` | **New (DC-1)**, If time | Up to 50 hits: evidence ID, section, a short piece of text around the hit | as above; `VALIDATION_ERROR` |
| `GET /api/figures/{figure_id}/location` | **New (DC-1)**, If time | Whether a row was located by the strict rule; if so the evidence ID, the row, the cell, and the number of places; if not, the reason | `VALIDATION_ERROR`, `FIGURE_NOT_FOUND` |

Every error has the one shape of NFR-5.1. The message is a fixed English sentence; it never holds the text of an exception, a path, or a setting.

### 6.2 The Stream of `POST /api/questions`

One JSON object on each line, media type `application/x-ndjson`. The field `type` tells the three kinds apart.

| Line | Fields | From |
| --- | --- | --- |
| `step` | `conversation_id`; `step` with `index`, `kind`, `description`, `fiscal_year`, `elapsed_ms` | A `StepEvent` of U3, unchanged |
| `answer` | `conversation_id`; `selection`; `answer` (the `CheckedAnswer` of U3, field for field); `steps`; `limit_reached`; `sources` | An `AnswerEvent` of U3, plus `sources` |
| `error` | `conversation_id` (can be null); `code`; `message`; `steps` | An `ErrorEvent` of U3, unchanged |

There is exactly one final line, `answer` or `error`. No line is invented: no "started", no progress, no heartbeat.

`sources` is the one addition of U4. It holds only facts that already exist when the answer is ready:
- for each cited ID its kind (passage, filed figure, calculation), ticker, fiscal year, source report, and section;
- for each quote and each quoted figure the positions to mark in its passage, or nothing when they were not found (Section 4.3);
- for each cited calculation its operation, formula, result, unit, year, and operands with their source IDs (Question 8).

The API changes no field of the answer, adds no sentence, and removes none.

### 6.3 Rules That Follow From the Requirements

- Validation with Pydantic (NFR-3.3): question of 1 to 1,000 characters after stripping; ticker in the library; 1 to 3 different fiscal years that exist for the company; IDs by the patterns of `domain.py`.
- The backend opens the library read-only (NFR-3.7), binds to `127.0.0.1`, and enables no CORS (NFR-3.1).
- One `QuestionService` for the process, built as Section 2 of the U3 code summary shows. The API builds no agent and calls no tool itself.
- A service error (`MODEL_ERROR`, `ANSWER_FORMAT_ERROR`, `LIBRARY_FAULT`, `TOOL_FAILURE`, `CONVERSATION_BUSY`, `CONVERSATION_CLOSED`, `INVALID_QUESTION`, `INTERNAL_ERROR`) is the last line of a stream with status 200, as U3 gives it.
- An unexpected failure inside the API becomes `INTERNAL_ERROR` with a fixed message; only the type of the exception goes to the log.
- The run log gets the key, the base URL, and the SEC contact string as secrets to scrub (U3 Question 22).

---

## 7. Evaluation Design Proposal (C13)

### 7.1 The Question Set

One JSON file in the repository, `evaluation/questions.json` (Question 12), read and validated with Pydantic.

| Field | Meaning |
| --- | --- |
| `question_id` | `Q01`, `Q02`, ... |
| `kind` | `text`, `figure`, `comparison`, or `unanswerable` (FR-11.1) |
| `ticker`, `fiscal_years` | The selection of the question (FR-11.2) |
| `question` | The text sent to the service |
| `follows` | The ID of the question whose conversation this one continues, for a follow-up; otherwise empty |
| `expected_figures` | For each: label, fiscal year, value, unit, and how it is given (filed, calculated, or quoted as written) |
| `expected_sections` | Items or notes, for example `Item 7` or `Item 8, Note 12` (FR-11.6) |
| `reference_answer` | A short reference for the raters |
| `tags` | For example the regression scenario |
| `author`, `checked_by`, `checked_on` | The member who wrote the question and the other member who checked it against the filing (FR-11.3) |

Rules of the loader: unique IDs; `author` and `checked_by` are two different members of the team; a question without a checker is counted as "not verified" and is reported as such, never hidden; the report states how many questions of each kind exist against the 10 / 8 / 6 / 6 of FR-11.1.

The eight regression scenarios of the request are tags, so that the report can show them as a group: total revenues and net sales of Walmart; the revenue basis of Pfizer across years; the stock split and diluted earnings per share of NVIDIA; capital expenditure as a share of operating cash flow; a metric that does not exist; a question the reports cannot answer; a follow-up; evidence linking across years. They live in the question set, not in code.

### 7.2 The Runner

- Builds the stores, the models, and one `QuestionService` with the same function as the API. No second agent.
- One new conversation for each question; a follow-up uses the conversation of its parent.
- For each question it collects the events, the seconds from the call to the final event, the sections of the passages that were retrieved (Question 8), and its own check of every quote against the stored passage.
- A run with the real model starts only with an explicit flag, after the command has printed how many questions it will send and the highest possible number of model requests. Without the flag it stops before the first call. A subset can be run by ID or by kind.
- Results go to `data/evaluation/<run>/`, which Git ignores, because they hold questions and answers.

### 7.3 The Six Metrics

| Metric | Computed as | Target |
| --- | --- | --- |
| Quote accuracy | Quotes found in their cited passage / quotes shown | 100% |
| Figure accuracy | Expected figures that the answer gives with the right value / expected figures. A filed figure is compared by the stored value of its figure ID; a calculation by its recorded result at the precision of the expected value; a quoted figure by its characters | at least 95% |
| Retrieval | Questions with at least one retrieved passage from an expected section / questions with expected sections. A passage of a note matches its item (D8) | at least 85% |
| Honest gaps | Unanswerable questions whose answer states no fact and says that the reports do not answer it, also by the scope of the answer (D9) / unanswerable questions | at least 90% |
| Answer quality | Answers with the final rating "correct" / rated answers | at least 80% |
| Speed | Median seconds of the single-year questions; median seconds of the comparison questions | at most 30 s; at most 60 s |

A question that ends with an error counts as failed in every metric it belongs to and is listed.

### 7.4 Rating Sheets and the Report

- `reporttrace-eval run` writes one CSV sheet for each of the two raters, with the question, the reference answer, the answer in plain text, and empty columns for the rating (`correct`, `partly`, `wrong`) and a comment. Two files, so that the raters do not see each other's rating (Question 13).
- `reporttrace-eval report` reads both sheets. Equal ratings are final. Different ratings are listed for discussion; the agreed rating is entered in a third sheet and the question is marked "disputed" (FR-11.5).
- While a rating is missing or a disagreement is open, the report prints "answer quality: not available" with the count of what is missing. It never fills a gap with a value.
- The report (`report.md`) gives: the real value of each metric against its target; the regression group; every missed question with the facts the script knows (error code, missing figure, no passage from the expected section, seconds) and a place for the cause that a member writes (FR-11.7); the facts of the run (date, model name, date of the library, model requests and tokens from the run log); and who wrote and who checked the questions.

---

## 8. Launcher Design Proposal (C14)

1. Load the settings. A missing or wrong setting stops the start with the names of the variables, never their values.
2. Check that the two ports are free; otherwise say which one is taken.
3. Start the backend with the same interpreter: uvicorn with the factory `reporttrace.api.app:create_app` on `127.0.0.1:8000`.
4. Ask `GET /api/health` until it answers or a time limit passes (the health check at the start). A missing library is reported with the command that builds it; the page is still started so that it can show state 10 (Question 10).
5. Start the page with the same interpreter: `streamlit run` on `127.0.0.1:8501`, usage statistics off (NFR-4.2), the toolbar reduced, the theme set, and the address of the backend passed in the environment (Question 9).
6. Wait. On Ctrl+C, or when one process ends, stop the other: ask it to end, wait a few seconds, then end it by force. Return a code that tells a clean stop from a failure.

No shell script; `pathlib` only; the same code on Windows and macOS (NFR-7.1).

---

## 9. Formal Changes That the Design Needs

None of these is applied by this plan. Each is applied only after its question is answered, as dated notes under the approved text, which is kept.

| ID | Change | Documents | Who decides | Question |
| --- | --- | --- | --- | --- |
| G5 | The owner of U4 | `unit-of-work.md`, `unit-of-work-story-map.md` (notes are appended) | Jiayi Luo and the team | 1 |
| RC-4 | New requirements: F12 Document Viewer and Interactive Evidence Linking (the viewer, the two states, the location rule of DR-14, the three kinds of card); a note on FR-2.1 and FR-3.1 for the three areas | `requirements.md`; new stories in `stories.md` | The team; proposed by Xihe Xu | 2 |
| DC-1 | Four new endpoints; fields added to two responses; `sources` in the answer line | `components.md`, `component-methods.md`, `services.md` | The owner of U4; the team is informed | 7 |
| UC-9 | A note for U3: U4 builds the `ConversationRegistry`, gives it to the service, and reads the evidence record of a conversation after the final event (calculations for the cards; retrieved passages for the evaluation). No code of U3 changes | U3 `business-logic-model.md` Section 1, `domain-entities.md` Section 4 | Xihe Xu as the owner of U3 | 8 |
| DC-2 | The page takes the address of the backend from the environment and does not load `Settings`; `EvaluationRunner` also takes the registry | `components.md`, `component-methods.md` | The owner of U4 | 8, 9 |
| TE-1 | An exception to "there is no JavaScript front end" | `tech-env.md` | The team | Only if Question 4 is answered C |
| RC-5 | A change of FR-11.3 or FR-11.1 for the evaluation set | `requirements.md` | The team | Only if Question 14 is answered B or C |

Not needed: a change of U1 (the whole report and the search are composed from the existing readers), a change of U2 (the highlight has its own function and a contract test), a change of the code of U3, a new dependency, a change of `pyproject.toml`.

---

## 10. Questions

Write one letter after each `[Answer]:` tag; a comment may follow the letter. What the request already decided is in Section 1 and is not asked here.

### Part A: Preconditions and Scope

## Question 1

The owner of U4 in the approved `unit-of-work.md` is Jiayi Luo. You stated that you take over U4. The confirmation of Jiayi Luo and of the team is not on record (G5). G2, G3, and G4 are also open. How far does the work go before these are on record?

A) (Recommended) Functional Design, the Code Generation plan, and the code of U4 go on under your approval as the acting owner. G5 stays open and is named in every stage record, as G2 to G4 were for U3. The confirmation of Jiayi Luo and of the team is recorded when they give it; if it is refused, the unit goes back to its owner with everything that exists.

B) Functional Design and the Code Generation plan go on now. No code of U4 is generated until the confirmation of Jiayi Luo is in `audit.md`.

C) Nothing of U4 is designed until the confirmation is recorded.

X) Other (please describe after the answer tag below)

**Pros and cons.** A keeps the date and is honest about what is open, but the team may later disagree with work that is already done. B protects the agreement of the team at the cost of the date: no code can be finished by the deadline unless the confirmation comes today. C stops everything and goes against your instruction not to stop independent work.

**Recommended:** A. **Reason:** it follows your instruction and the way U3 was handled, and it invents no approval. **Impact on the architecture:** none. A reply text that Jiayi Luo or the team can send is in Section 13.

[Answer]: A - Xihe Xu goes on as the acting owner of U4. G2, G3, G4, and G5 stay open until the members confirm them. No approval is recorded for another member, and nothing that is not confirmed is recorded as approved. Work that does not depend on them goes on. Every stage keeps its own approval.

## Question 2

The Document Viewer and Interactive Evidence Linking are not in `requirements.md` (Section 2.4, X-1). How do they enter the project?

A) (Recommended) Requirements change **RC-4**: a new feature F12 with its requirements and new stories with acceptance criteria, written as dated notes under the approved text, at your instruction, with the agreement of the team recorded as open. The four design artifacts trace every rule of the viewer to RC-4.

B) No change of the requirements. The viewer is treated as a design choice of U4 and traced to FR-7.2, FR-7.4, and NFR-8.3 only.

C) The viewer is not built. U4 delivers the cards of FR-7.2 to FR-7.4 as approved.

X) Other (please describe after the answer tag below)

**Pros and cons.** A gives the new tests a requirement to trace to, which you ask for, and tells the team what changed; it costs one short document change. B is faster but leaves the largest feature of U4 without a requirement, so a reviewer cannot tell what "done" means for it. C is the safest for the date and gives up the main new feature.

**Recommended:** A. **Reason:** you ask for tracing from requirement to test for the new features too. **Impact on the architecture:** new endpoints (Question 7) and one more area on the page; no change of U1 to U3.

[Answer]: A - RC-4 is proposed: requirements, user stories, and acceptance criteria for the Document Viewer and Interactive Evidence Linking. Every PDF feature is excluded from RC-4. The approved text is kept and the change is a dated note. The approval of the team stays pending.

### Part B: Document Viewer and Evidence Linking

## Question 3

Which Document Viewer is built (Section 4.1)?

A) (Recommended) **C1**: the reader view of the stored report. No PDF. An original-layout tab (C2) is added only if time is left after every Must item.

B) **C1 and C2 together** as Must: the reader view and a tab with the original HTML of the filing, made safe, where the raw file exists.

C) **Option B of the request**: a PDF generated at build time and labelled "Generated PDF". This needs a renderer and a way to mark text in a PDF, which `tech-env.md` prohibits today, so it needs a change of `tech-env.md` first.

D) **Option A of the request**: an official PDF. This needs a new, checked source of PDF files for every report, and it cannot mark the evidence reliably.

X) Other (please describe after the answer tag below)

**Pros and cons.** A: exact evidence location, no new dependency, testable offline; tables are lines of text and the fonts of the filing are lost. B: also the real tables; about twice the work, more special cases, and the raw files must be on the machine. C and D: the look of a PDF reader; they break `tech-env.md`, they cannot be tested offline, and they make the location of evidence unreliable.

**Recommended:** A. **Reason:** your own rule in the request: where a PDF lowers the accuracy of the location, the stability, or breaks a technical rule, reliable reading and location come first. **Impact on the architecture:** A adds read-only endpoints on top of the existing readers. B also adds a step that cleans the raw HTML. C and D change `tech-env.md` and add dependencies.

[Answer]: A - C1 is the viewer. Every PDF feature is cancelled (decision DD-1, Section 14.1). C2, the original HTML layout, stays optional and is considered only after every Must item is finished and tested; it must not affect the delivery of the core.

## Question 4

How does the viewer show the document and jump to the evidence (Section 4.2)?

A) (Recommended) **V1**: the backend serves the document page; the page shows it in a frame; the browser jumps to the passage by the fragment of the URL. No JavaScript.

B) **V2**: Streamlit elements only; the viewer shows a window of passages around the cited one.

C) **V3**: a small JavaScript component for smooth scrolling and for citations inside the sentence. This needs the exception TE-1 to `tech-env.md` from the team.

X) Other (please describe after the answer tag below)

**Pros and cons.** A: the whole report in one scroll, all logic in tested Python; it must be looked at once in a real browser, and "back" returns to the earlier anchor, not to the exact line. B: nothing to check in a browser beyond Streamlit itself; no whole-report scroll and heavy reruns. C: the smoothest feel; it breaks a written rule, cannot be tested with the allowed tools, and adds code in a second language.

**Recommended:** A. **Reason:** the best reading experience that keeps every rule of `tech-env.md`. If the frame fails in your browser check, B is the fallback and the cards still work. **Impact on the architecture:** A makes the browser load one read-only page straight from the backend on `127.0.0.1:8000`; CORS stays off. C changes `tech-env.md`.

[Answer]: A - V1: FastAPI, HTML, a frame, and the fragment of the URL. The exception TE-1 for JavaScript is not requested. If a check in a real browser shows that V1 does not work reliably, V2 is the fallback. The Evidence Card must keep working when the viewer has a problem.

## Question 5

How are the three areas built in Streamlit (Section 5.1)?

A) (Recommended) The Report Library is the **sidebar** (about 20%, collapsible by Streamlit itself). The main area has two columns: viewer and assistant (45 to 35).

B) Three **columns** in the main area (20 / 45 / 35), with an own control that hides the first column.

X) Other (please describe after the answer tag below)

**Pros and cons.** A keeps FR-2.1, FR-3.1, and the page rule of `tech-env.md` word for word, and the collapse and the own scrolling of the library are built in; the style of a sidebar is a little less free. B gives full control of the look; it goes against "The sidebar lists the companies", so RC-4 would also have to change FR-2.1.

**Recommended:** A. **Reason:** the same picture for the user with no change of an approved requirement. **Impact on the architecture:** none.

[Answer]: A - The Streamlit sidebar is the Report Library. The main area holds the Document Viewer and the AI Research Assistant.

## Question 6

Where does the Evidence Card appear?

A) (Recommended) At the top of the Document Viewer, in an expander that is open, directly above the marked text. One card at a time.

B) In the assistant, under the answer whose citation was clicked.

C) In a dialog over the page.

X) Other (please describe after the answer tag below)

**Pros and cons.** A puts the card next to the text it describes and leaves the chat readable; the card takes some height of the viewer (it can be closed). B keeps the card with its answer but pushes the chat down and separates the card from the document. C hides the document that the click just opened.

**Recommended:** A. **Reason:** the click is a move into the document, so the proof belongs there; `tech-env.md` asks for cards in `st.expander`, which A uses. **Impact on the architecture:** none.

[Answer]: A - The Evidence Card stands at the top of the Document Viewer in an `st.expander` that is open by default. One card, the selected one, is shown at a time.

## Question 7

The viewer and the linking need endpoints beyond the seven approved ones (Section 6.1). Which are approved as design change DC-1?

A) (Recommended) All four: report details with sections, the document page, search in a report, location of a filed figure; plus the added fields of the evidence and figure responses and `sources` in the answer line. The first two are Must; search and figure location are built if time is left.

B) Only the two Must endpoints (report details, document page) and the added fields. No search and no figure location in this project.

C) None. (Then the viewer cannot be built; see Question 2 C.)

X) Other (please describe after the answer tag below)

**Pros and cons.** A approves the whole design once, so no second change is needed when time allows the rest. B is a smaller surface to test. C keeps the approved API unchanged.

**Recommended:** A. **Reason:** all four are read-only, validated, and thin, as C11 asks; approving them together avoids a second round. **Impact on the architecture:** new routes in C11 and new schemas; no new layer, no write path, no change of U1 to U3. The approved documents get dated notes.

[Answer]: A - DC-1 is approved by Xihe Xu as the acting owner of U4.

## Question 8

A calculation lives only in the memory of its conversation (GAP-1), and no event names the retrieved passages (GAP-2). How does U4 get them?

A) (Recommended) U4 builds the `ConversationRegistry` (it must, to build the service) and, after the final event of a question, reads the evidence record of that conversation: the API puts the cited calculations into `sources`; the evaluation runner reads the retrieved passages. No code of U3 changes. Note UC-9 records this use for U3.

B) Change U3: `QuestionService` gets a public method that returns the calculations and the retrieved passages of a conversation. Cleaner, but it changes code that you approved today.

C) No read. The calculation card shows only the `formula` text of the figure row and its operands cannot be clicked; the retrieval metric is computed from the run log.

X) Other (please describe after the answer tag below)

**Pros and cons.** A: no change of U3 and the full card; U4 depends on the shape of the evidence record, which a contract test must guard. B: a clear interface; a change and new tests in an approved unit. C: nothing new; card C is weaker than you ask, and the evaluation depends on reading log files.

**Recommended:** A. **Reason:** the smallest change that gives the calculation its sources, as you ask. **Impact on the architecture:** one sentence of the U3 design ("U4 calls `ask` and `clear` and nothing else") gets the note UC-9, which you approve as the owner of U3. `EvaluationRunner` takes the registry as a third argument (DC-2).

[Answer]: A - UC-9 is approved by Xihe Xu as the owner of U3, and DC-2 by Xihe Xu as the acting owner of U4. U4 may read the evidence record of a conversation in the `ConversationRegistry` after the final event, for the calculation card and for the retrieval metric. Conditions: U1, U2, and U3 are fully reused; no business logic is implemented twice; no second agent; no way around `AnswerChecker`; no change of the production code of U1, U2, or U3; new endpoints are read-only, validated, and have one clear task; contract tests guard the interfaces.

### Part C: API and Processes

## Question 9

The page needs the address of the backend. `Settings` cannot be loaded without the key and the SEC contact string, so a page that loads `Settings` holds the key in its process (D-10).

A) (Recommended) The launcher passes the address to the page in one environment variable. The page never loads `Settings` and never sees the key. When the page is started by hand, it uses `http://127.0.0.1:8000`.

B) The page loads `Settings`, as `components.md` says, and reads only the address.

X) Other (please describe after the answer tag below)

**Pros and cons.** A keeps the key out of the page process, which is the safest reading of NFR-3.2 ("never sent to the web page"); it differs from one sentence of `components.md`. B follows the document; the key is then in the memory of a process that does not need it.

**Recommended:** A. **Reason:** the least access that works. **Impact on the architecture:** the page depends on C2 no longer (note DC-2); the launcher gains one line.

[Answer]: A - DC-2 is approved. No API key reaches the process of the page, and the page does not load `Settings`.

## Question 10

What does the backend do when there is no library, or when the index was built with another embedding model?

A) (Recommended) It starts in a reduced state. `GET /api/health` names the problem. Every other endpoint answers `LIBRARY_NOT_READY` with the command that builds the library. The page shows state 10.

B) It does not start. The launcher prints the reason and ends.

X) Other (please describe after the answer tag below)

**Pros and cons.** A lets the page explain the problem to the user, which the request asks for ("API or Library Error"); the backend needs a second, small start path. B is simpler; the user sees only a terminal message and a page that says "the backend cannot be reached", which is less exact.

**Recommended:** A. **Reason:** a clear message on the page instead of a crash (NFR-5.3) and a health check that can report a bad state (D10). **Impact on the architecture:** `create_app` holds an optional service; one more error code.

[Answer]: A - The backend may start in a reduced state when the library is missing or the embedding model differs. The health check and the page say why and how to recover.

## Question 11

The schemas of the stream are a note for this stage in `unit-of-work.md`. Which shape (Section 6.2)?

A) (Recommended) Three kinds of line told apart by `type`: `step`, `answer`, `error`. The answer and the steps are the types of U3 field for field. The only addition is `sources`.

B) As A, and also lines that U3 does not produce: a first line "started" and a line every few seconds while the model works.

X) Other (please describe after the answer tag below)

**Pros and cons.** A shows only what really happened (DR-17) and is the smallest contract. B lets the page show that the connection lives; these lines are not agent steps, so the page would have to keep them out of the step list.

**Recommended:** A. **Reason:** no invented step or progress. **Impact on the architecture:** none beyond `api/schemas.py`.

[Answer]: A - Three kinds of line: `step`, `answer`, `error`. Only the real steps of the agent are shown. No research process, progress, or tool call is invented.

### Part D: Evaluation

## Question 12

Where is the evaluation set, and in which format (a note for this stage in `unit-of-work.md`)?

A) (Recommended) `evaluation/questions.json` in the repository: one JSON file, validated with Pydantic, with the fields of Section 7.1.

B) `evaluation/questions.jsonl`: one question on each line.

C) `evaluation/questions.csv`: a table that opens in a spreadsheet.

X) Other (please describe after the answer tag below)

**Pros and cons.** A: lists of expected figures and sections fit naturally, and one file is easy to review in a pull request; a comma mistake breaks the whole file (the loader names the place). B: one bad line breaks one question; harder to read. C: easy for members to fill; lists inside cells need their own syntax, and `pandas` is prohibited.

**Recommended:** A. **Reason:** nested data with the least code. **Impact on the architecture:** a new top-level folder `evaluation/` for the set; results go to `data/evaluation/`, which Git ignores.

[Answer]: A - `evaluation/questions.json`, validated with Pydantic.

## Question 13

Which format do the rating sheets have (a note for this stage in `unit-of-work.md`)?

A) (Recommended) One CSV file for each of the two raters, and a third one for the ratings agreed after a disagreement (Section 7.4).

B) One shared Markdown file with both ratings side by side.

X) Other (please describe after the answer tag below)

**Pros and cons.** A keeps the two ratings independent, opens in any spreadsheet, and is read with the standard library; three files for each run. B is one file; each rater sees the other's rating, which weakens "two independent raters", and a Markdown table is fragile to parse.

**Recommended:** A. **Reason:** independence of the raters is a requirement of the request. **Impact on the architecture:** none.

[Answer]: A - One CSV file for rater 1, one for rater 2, and one for the adjudication. The two raters stay independent.

## Question 14

FR-11.3 says that all four members write a share of the questions and another member checks each one against the filing. No question set exists yet, and the deadline is today. What does the design assume?

A) (Recommended) FR-11.3 stays as it is. U4 builds the command, the loader, the metrics, the sheets, and the report, and tests them offline with a small test set that is clearly a test fixture. The real set is written and checked by the members. The report counts verified and unverified questions and never presents a result of an incomplete set as the final evaluation.

B) Change request RC-5: the AI drafts candidate questions from the library; a member adopts and corrects each one and a different member checks it against the filing; the report says so. The team decides.

C) Change request RC-5: fewer than 30 questions for this project. The team decides.

X) Other (please describe after the answer tag below)

**Pros and cons.** A keeps the requirement and invents nothing; the evaluation may not be complete by the deadline, and the report will say so. B saves writing time while a member still stands behind every question; it changes a requirement that the team approved. C lowers a target of the vision.

**Recommended:** A. **Reason:** you require that the questions and reference answers are written and cross-checked by real members and that no rating or result is invented. **Impact on the architecture:** none.

[Answer]: A - FR-11.3 stays as it is and RC-5 is not requested. The code stage builds the whole evaluation infrastructure: question loader, validation, runner, metrics, retrieval evaluation, rating sheets, report, and offline test fixtures. The real questions and reference answers are written and cross-checked by real members of the team. Clearly marked test data may be used to test the system. Forbidden: questions presented as written by a member who did not write them, invented ratings, invented cross-check records, invented model results, and an incomplete result described as the final evaluation.

### Part E: Demo, Scope, and Review

## Question 15

The demo library with 10 companies is not on this laptop; the local library has 3 companies and 7 reports (Section 0.4). Which library is used for the run verification and the demo?

A) (Recommended) You copy the built demo library (`data/reporttrace.db` and `data/chroma/`, and `data/raw/` if option C2 is wanted) from the machine that has it into `data/` here. Nothing is downloaded.

B) The library is built again here with `uv run reporttrace-ingest`. This downloads from the SEC and embeds the passages; it needs your authorization, the network, and time.

C) The run verification and the demo use the local library with 3 companies. Demo scenarios that need a company that is not in it are left out and named as not run.

X) Other (please describe after the answer tag below)

**Pros and cons.** A is the fastest and uses the library that U1 reviewed. B gives a fresh library and costs time on the last day. C needs nothing; the product is shown on fewer companies, and the Pfizer scenario cannot be run.

**Recommended:** A. **Reason:** no download and no new build risk on the last day. **Impact on the architecture:** none. The code of U4 reads whatever library the settings name.

[Answer]: X - The local `live-check` library is used now for the development and for the later functional verification (Apple, NVIDIA, Walmart: 3 companies, 7 reports). The development does not wait for the library with 10 companies. The design must work with that library later: no company name, fiscal year, number of reports, or figure is hard-coded, and the full library is used through the existing configuration with no change of business code. A demo scenario that the local library cannot cover, for example Pfizer, is recorded as Not Run with its reason. Without a further authorization of Xihe Xu: no new download from the SEC, no full ingestion, no new embeddings, no paid API call.

## Question 16

The project is due today. In which order is U4 built (Section 3)?

A) (Recommended) The Must items of Section 3 first, as one working product with its tests: API, page with the three areas, viewer C1 with passage and quoted-figure linking, the three cards, comparison, evaluation command, launcher. Then the "If time" items in this order: location of a filed figure, search in the document, zoom and enlarge, Stop control, the optional ideas.

B) Everything of Section 3, including "If time" and optional items, before the code is shown for approval.

C) Only what the approved requirements ask (class E): no viewer; cards as approved.

X) Other (please describe after the answer tag below)

**Pros and cons.** A gives a complete, tested product early and adds the rest without risk to it. B delivers the most and risks that nothing is finished and tested in time. C is the smallest and gives up the main new feature.

**Recommended:** A. **Reason:** your priority: core functions complete, evidence accurate, really running. **Impact on the architecture:** none. The Code Generation plan orders its steps this way.

[Answer]: A - Must first: one product that really runs, can be shown from end to end, and is tested. Priority 1: FastAPI backend, Streamlit front end, Report Library, C1 Document Viewer, AI Research Assistant, agent streaming, Interactive Evidence Linking, passage highlighting, quoted-figure linking, the three kinds of Evidence Card, multi-year comparison, error handling, evaluation infrastructure, one-command launcher, automated tests. Priority 2: exact location of a filed figure, search in the document, zoom, fit to width, enlarge the viewer, Stop control. Priority 3: other optional interaction ideas and the C2 original-layout mode. A later priority is considered only when the core is complete, stable, and tested. PDF features belong to no priority.

## Question 17

The hand-drawn sketch did not reach this session (Section 0.4). The layout of Section 5 and the prototype file follow the written description.

A) (Recommended) The wireframes of Section 5.1 and the prototype are accepted as the layout. Any difference from your sketch is given as a comment after the letter.

B) You place the sketch as an image file in the workspace and name its path after the letter. The layout is compared with it and corrected before the design artifacts are written.

X) Other (please describe after the answer tag below)

**Pros and cons.** A is the fastest; a detail of the sketch that the text did not describe can be missed. B makes sure the page follows the sketch; it costs one more round.

**Recommended:** A if the wireframes match what you drew, otherwise B. **Reason:** only you can tell. **Impact on the architecture:** none.

[Answer]: A - The wireframes and the HTML prototype are the design baseline; the hand-drawn sketch is not waited for. Layout: Report Library about 20%, Document Viewer about 45%, AI Research Assistant about 35%, under one header. Product: AI-Powered Financial Research Workspace. The page is professional, simple, modern, and clear, easy to use, with a clear order of information, fit for financial research and for the final presentation of a university course. The three areas scroll independently as far as possible; the library can be collapsed; the viewer can be enlarged if time allows. The real limits of Streamlit are respected. The look of the static prototype is not described as a verified Streamlit result, and no comparison with the sketch is claimed, because the sketch was not received.

---

## 11. Acceptance Criteria Coverage

Kinds of planned tests: **API** an endpoint test with `TestClient`, the real service, the scripted model, and the small test library; **DOC** a test of the document page, the highlight, and the location rules; **PAGE** a test of the page with `AppTest` and a backend client that is replaced by a test double; **CLIENT** a test of the HTTP client of the page; **EVAL** a test of the evaluation; **LAUNCH** a test of the launcher with processes that are replaced by test doubles; **E2E** a test through API and service on the test library. All tests are offline. The numbered tests are written in `business-logic-model.md` after the answers.

### 11.1 The 31 Acceptance Criteria of U4

| AC | Criterion (short) | Design element | Tests |
| --- | --- | --- | --- |
| US-2.1 AC1 | The panel lists every company; exactly one is picked | Report Library from `GET /api/companies`; one selected company in the state | API, PAGE |
| US-2.1 AC2 | Each fiscal year shows its label and end date | The report rows of the library | API, PAGE |
| US-2.1 AC3 | One year gives a single-year answer; two or three give a comparison | The mode follows the number of ticks; the request carries the ticked years | PAGE, E2E |
| US-2.1 AC4 | Any two years can be ticked, also years not next to each other | Independent tick boxes; the API accepts any 1 to 3 existing years | PAGE, API |
| US-2.1 AC5 | No question can be sent while no year is ticked | The input is locked (states 1 and 2); the API refuses an empty list | PAGE, API |
| US-2.1 AC8 | The selection is always visible next to the chat | Header and the line "Using" of the assistant | PAGE |
| US-2.2 AC1 | Earlier questions and answers stay on the page | The turns are kept when the selection changes | PAGE |
| US-2.2 AC2 | A visible note marks where the selection changed | The note in the chat | PAGE |
| US-2.2 AC3 | Each earlier answer shows the selection it was based on | The label of the turn, from the `selection` of its answer line | PAGE |
| US-3.1 AC1 | The chat sits beside the panel; 1 to 1,000 characters are accepted, others are refused with a reason | Layout of Question 5; limit of the input; `VALIDATION_ERROR` with its message | API, PAGE |
| US-3.1 AC2 | Every answer has the four parts in order | The answer view | PAGE |
| US-3.1 AC7 | If the answering part is not running, the page shows a clear message | State 9 | CLIENT, PAGE |
| US-3.1 AC8 | Median time for one year is at most 30 seconds, as measured by the evaluation | The speed metric | EVAL |
| US-3.1 AC9 | The page, questions, and answers are in English | Every fixed text of the page is English | PAGE |
| US-3.2 AC3 | The page has a control to clear the conversation | Clear Conversation and `DELETE /api/conversations/{id}` | API, PAGE |
| US-4.1 AC3 | The steps stay visible with their answer after later questions | The steps are stored with their turn | PAGE |
| US-4.2 AC1 | Each step appears while the chatbot is still working | The stream; the client yields each line as it arrives | API, CLIENT, PAGE |
| US-4.2 AC2 | The steps stay with the answer in order | The step list of the turn | PAGE |
| US-4.2 AC3 | If this story is cut, US-4.1 still holds | The final line carries all steps, so a turn can be drawn from it alone | PAGE |
| US-5.1 AC2 | The years side by side: changed, same, only in some years | The comparison view, one column for each year, the status of each row | PAGE |
| US-5.1 AC3 | Every citation in a comparison shows its fiscal year | The year on each citation | PAGE |
| US-5.1 AC6 | Median time for a comparison is at most 60 seconds, as measured by the evaluation | The speed metric | EVAL |
| US-7.1 AC2 | The card shows the passage with the quoted words highlighted, the company, year, section, and sec.gov link | Card A; the positions from the API | API, DOC, PAGE |
| US-7.1 AC3 | On request, the card shows the passages just before and just after | The context control and its endpoint | API, PAGE |
| US-7.1 AC4 | The source details can be copied into a research note | "Copy source" | PAGE |
| US-7.1 AC6 | A citation to a missing passage shows "evidence not found" instead of a crash | `EVIDENCE_NOT_FOUND`; the message in the card (state 8) | API, PAGE |
| US-7.2 AC1 | The figure card shows the label, year, value, unit, period, and filing link | Card B | API, PAGE |
| US-7.2 AC2 | For an earlier-year figure, the card names the report the value came from | The source report on card B and in the figures table | API, PAGE |
| US-7.2 AC3 | The details and link can be copied into a research note | "Copy source" | PAGE |
| US-7.2 AC4 | A citation of a quoted figure opens a passage card | The kind of the ID from `sources` | PAGE, E2E |
| US-8.2 AC4 | When nothing is missing, the part is still shown and says so | The fourth part is always drawn | PAGE |

Also shown by U4 and implemented by another unit (story map, "U4 (display)"): US-3.1 AC4 and AC6, US-6.1 AC1, AC2, and AC5, US-6.2 AC1, US-7.1 AC5, US-9.1 AC3. Each gets a PAGE test of its display.

### 11.2 Proposed Criteria for the New Features (RC-4)

They become acceptance criteria only when RC-4 is accepted (Question 2).

| ID | Criterion | Tests |
| --- | --- | --- |
| N-1 | A click on the name of a report opens that report in the viewer. The Selected Reports and the conversation ID are the same as before | PAGE |
| N-2 | The viewer lists the sections of the report in order with their titles; a choice goes to the first passage of the section | API, PAGE |
| N-3 | The document page holds every stored passage of the report exactly once, in order, with every character as stored | DOC |
| N-4 | The document page holds no script, no form, and no outside resource, and it is sent with the headers of Section 4.2. Report text that looks like markup is shown as text | DOC |
| N-5 | A click on a passage citation opens the report of the passage and frames the passage. A quote is marked at exactly the characters that the answer check compared. When the words are not found, nothing inside the passage is marked and the card says so | DOC, PAGE, E2E |
| N-6 | A click on a citation changes neither the Selected Reports nor the conversation ID | PAGE |
| N-7 | A quoted figure is marked at its row and its year column only when exactly one cell passes the rule of Section 4.3; otherwise only the passage is shown | DOC |
| N-8 | A filed figure is located only when the five checks of Section 4.3 pass. A row with the same amount and another label is not located. A row in a report of another company or another source year is never read | DOC |
| N-9 | The calculation card shows the formula, the result, and each operand with its year and source; each operand opens its own card; the page computes nothing | API, PAGE |
| N-10 | "Back" returns the viewer to the place that was open before the click | PAGE |
| N-11 | In a comparison, a citation of another year opens the report of that year | PAGE, E2E |
| N-12 | A citation of an earlier turn still opens its source after the selection changed | PAGE |
| N-13 | (If time) A search returns hits only from the open report; a click opens the hit with the words marked | API, DOC |

The test data for N-7 and N-8 are invented companies in the test library, as in the tests of U1 to U3. No real company, number, or evidence ID stands in code or in a test of logic.

---

## 12. Plan Steps

### Part 1: Planning

- [x] **Step 1:** Record the approval of the U3 Code Generation and the statement on the owner of U4 *(done 2026-12-16: `audit.md`, `aidlc-state.md`, U3 plan Section 13, U3 code summary Section 12, notes in `unit-of-work.md` and `unit-of-work-story-map.md`)*
- [x] **Step 2:** Read the documents and compare the interfaces of U0 to U3 with the code *(Section 2)*
- [x] **Step 3:** Classify the features *(Section 3)*
- [x] **Step 4:** Analyse the feasibility, with a read-only probe of the location rule on the local library *(Section 4)*
- [x] **Step 5:** Propose the page: wireframes, components, state model, flows, the ten states, the visual direction, and the prototype file *(Section 5)*
- [x] **Step 6:** Propose the API, the evaluation, and the launcher *(Sections 6 to 8)*
- [x] **Step 7:** List the formal changes *(Section 9)*
- [x] **Step 8:** Write the questions and the coverage of the acceptance criteria *(Sections 10 and 11)*
- [x] **Step 9:** Collect the answers of Xihe Xu; resolve every unclear or contradicting answer with a follow-up question before any artifact is written *(done 2026-12-16: 17 answers recorded in Section 10; no answer is unclear and none contradicts another, so no follow-up question was needed; analysis in Section 14)*

### Part 2: Generation (after the answers)

- [x] **Step 10:** Apply the accepted changes of Section 9 as dated notes, each only as far as its answer allows; the approved text is kept *(done 2026-12-16: RC-4 as `requirements.md` Section 16 and `stories.md` Section 10, with notes in `unit-of-work.md` and `unit-of-work-story-map.md`, state "proposed, approval of the team pending"; DC-1 and DC-2 as notes in `components.md`, `component-methods.md`, and `services.md`; UC-9 as notes in the U3 `business-logic-model.md` and `domain-entities.md`; states in Section 14.3)*
- [x] **Step 11:** Write `business-logic-model.md`: the flows of the API, the page, the evaluation, and the launcher; the numbered tests *(done 2026-12-16: 14 sections; the flows of the API, the page, the Document Viewer, Interactive Evidence Linking, the evaluation, and the launcher; the state of a conversation; error handling; 222 planned tests in 9 families, 214 automated and 8 manual; the traceability of the acceptance criteria)*
- [x] **Step 12:** Write `business-rules.md`: the rules BR-U4-n, each traced to a requirement and to a test *(done 2026-12-16: 123 rules BR-U4-1 to BR-U4-123 in 17 sections, 118 of priority 1 and 5 of priority 2, each with its requirements, acceptance criteria, and tests; the rules by concern; the requirements with their rules; the decisions and the open approvals)*
- [x] **Step 13:** Write `domain-entities.md`: the schemas of the API and of the stream, the session state of the page, the types of the evaluation, and the differences from `component-methods.md` *(done 2026-12-16: 10 sections; the schemas of 11 endpoints, the three lines of the stream, the data of the cards, the session state, the data of the evaluation, the configuration of the runtime and of the launcher, 24 differences from the approved application design, and 28 routine details with their reasons)*
- [x] **Step 14:** Write `frontend-components.md`: the component tree, props and state, the interaction flows, the texts of the page, and the ten states *(done 2026-12-16: 13 sections; the layout, the component tree, props, state, and events, the flows, the cards, the viewer, the assistant and the comparison, the English texts, the ten states, the loading, empty, error, and fallback states, the Streamlit feasibility, the comparison with the sketch, and the visual design)*
- [x] **Step 15:** Check that each of the 31 criteria and each accepted new criterion maps to a rule and to a planned test; validate the content of the four documents *(done 2026-12-16: 127 mechanical checks, none failed, and a review of the points that a script cannot decide; the record is Section 14.7)*
- [x] **Step 16:** Update `aidlc-state.md` and `audit.md`; present the completion message with its two options *(done 2026-12-16: both files updated; the approval prompt was logged in `audit.md` before the completion message was shown to Xihe Xu)*
- [x] **Step 17:** Approval of the Functional Design by the acting owner of U4 *(done 2026-12-16T04:38:55Z: approved by Xihe Xu, acting owner of U4, with the layout changed by decision DD-2; record in Section 14.8. G2, G3, G4, G5, and G6 stay open)*

The artifacts go to `aidlc-docs/construction/u4-api-web-launcher-evaluation/functional-design/`. After the approval the order is: the Code Generation plan, its approval, the code and its tests, the run verification, the approval of the code, and then Build and Test.

---

## 13. Reply Texts for the Open Confirmation G5

The member or the team can send one of these in their own session or through the repository. Nothing is recorded as said by a member until that member says it.

- Jiayi Luo, confirming: "I, Jiayi Luo, confirm that Xihe Xu takes over U4 (C11 to C14) as its owner from 2026-12-16."
- Jiayi Luo, not confirming: "I, Jiayi Luo, keep U4. The work done on U4 since 2026-12-16 is handed to me for review."
- The team: "The team agrees that Xihe Xu is the owner of U4 from 2026-12-16." with the names of the members who agree.

---

## 14. Answers of 2026-12-16 and Their Analysis (Step 9)

Xihe Xu, acting owner of U4, answered the 17 questions on 2026-12-16T03:22:00Z and authorized Steps 9 to 16 of this plan. The answers after the `[Answer]:` tags of Section 10 are the English record of that message. The message was written in Chinese; its complete original text is in `aidlc-docs/audit.md` (entry of that time).

### 14.1 Decision DD-1: Every PDF Feature Is Removed From the Project

Decided by Xihe Xu on 2026-12-16T03:22:00Z.

| Removed | State |
| --- | --- |
| Getting an official PDF file | Not built; not planned |
| HTML to PDF; a "Generated PDF" | Not built; not planned |
| A PDF reader; PDF rendering and annotation | Not built; not planned |
| Page numbers and coordinates of a PDF; a highlight made for a PDF | Not built; not planned |
| Dependencies and infrastructure for PDF | None is added |

These features are not Must, not "If time", and not optional, and the architecture reserves nothing for them. **Reason given by the owner:** lower complexity, a more stable system, and a core that can be completely built and really shown. Earlier text that discusses PDF (Sections 1 DR-9, 2.4 X-3, 4.1 Options A and B, Question 3 C and D) is kept as history and is not a design. `tech-env.md` is not changed. The design documents hold a rule that no PDF is produced, read, or shown (BR-U4-4), and RC-4 excludes PDF.

### 14.2 Check of the Answers

| Check | Result |
| --- | --- |
| Is any answer unclear? | No. Sixteen answers choose the recommended option. Question 15 is X with a complete description |
| Do two answers contradict each other? | No. Question 7 approves all four endpoints and Question 16 puts search and the location of a filed figure in priority 2: the interface is approved once and built in that order. Question 1 lets the work go on under the acting owner, and the message limits this step to the Functional Design: each stage still waits for its own approval |
| Do the answers fit the architecture? | Yes. C1 and V1 need no JavaScript, no new dependency, and no change of the code of U1, U2, or U3. The reads approved by UC-9 use public methods of the registry and of the evidence record |
| Do the answers fit `tech-env.md`? | Yes. TE-1 is not requested and `tech-env.md` is not changed. The cards stay in `st.expander`, the selection in the sidebar, the chat in the main area |
| Question 15: can the product switch libraries by configuration? | Yes. `Settings.data_dir` (variable `DATA_DIR`) names the folder that holds `reporttrace.db`, `chroma/`, and `logs/`, and `EMBEDDING_BACKEND` names the embedding model. `DATA_DIR=data/live-check` with `EMBEDDING_BACKEND=local` selects the local library, whose index was built with the local model; the default `DATA_DIR=data` selects the full library when it is there. Checked in `settings.py` and `.env.example`; the file `.env` was not read. U4 reads companies, years, and reports only from the library |
| Question 14: can the evaluation be built without the real question set? | Yes. The loader, runner, metrics, sheets, and report are tested with a fixture set that is marked as test data. The report states how many questions are verified and never calls an incomplete result final |
| Question 4: what if the frame fails in a real browser? | The Evidence Card is built of Streamlit elements and carries the passage with its highlight, so it does not depend on the frame. The fallback V2 shows a window of passages in the viewer. The design names the check that decides this (manual verification MV-2) |
| Is a follow-up question needed? | No |

### 14.3 State of the Formal Changes After the Answers

| ID | Change | Decision | State |
| --- | --- | --- | --- |
| G5 | Owner of U4 | Xihe Xu goes on as acting owner | **Open**: the confirmation of Jiayi Luo and of the team is not on record |
| G2, G3, G4 | Earlier approvals of other members | Not decided here | **Open** |
| RC-4 | Requirements, stories, and criteria for the Document Viewer and Interactive Evidence Linking, without PDF | Proposed by Xihe Xu; written as dated notes in `requirements.md`, `stories.md`, `unit-of-work.md`, and `unit-of-work-story-map.md`; used by the U4 design at the instruction of Xihe Xu | **Pending the approval of the team (G6)** |
| DC-1 | Four new read-only endpoints, added response fields, `sources` in the answer line | Approved by Xihe Xu as acting owner of U4 | Applied as dated notes in `components.md`, `component-methods.md`, and `services.md`; depends on G5 for who the owner is |
| DC-2 | The page takes the backend address from the environment and does not load `Settings`; the evaluation runner takes the registry | Approved by Xihe Xu as acting owner of U4 | Applied as dated notes in the same documents |
| UC-9 | U4 reads the evidence record of a conversation after the final event | Approved by Xihe Xu as owner of U3 | Applied as dated notes in the U3 `business-logic-model.md` and `domain-entities.md`. No code of U3 changes |
| TE-1 | JavaScript exception | Not requested | Closed; `tech-env.md` unchanged |
| RC-5 | Change of FR-11.3 or FR-11.1 | Not requested | Closed; FR-11.3 unchanged |

### 14.4 Priorities After the Answers

| Priority | Features |
| --- | --- |
| 1 (Must) | FastAPI backend; Streamlit front end; Report Library; C1 Document Viewer; AI Research Assistant; agent streaming; Interactive Evidence Linking; passage highlighting; quoted-figure linking; the three Evidence Cards; multi-year comparison; error handling; evaluation infrastructure; one-command launcher; automated tests |
| 2 (If time) | Exact location of a filed figure; search in the document; zoom; fit to width; enlarge the viewer; Stop control |
| 3 (Optional) | The other interaction ideas of Section 5.7; C2 original-layout mode |
| None | Every PDF feature (DD-1) |

### 14.5 Routine Details Decided in the Design

The message leaves routine details to the design. The ones that a reviewer may want to see are listed in `domain-entities.md` Section 9, each with its reason. None of them changes an approved interface of U0 to U3, adds a dependency, or changes `tech-env.md`.

### 14.6 The Hand-Drawn Sketch

Xihe Xu sent one photo of the hand-drawn sketch on 2026-12-16T03:51:38Z with the one word that names it as the sketch. The message holds no instruction. It arrived after the answer to Question 17, which had accepted the wireframe and the HTML prototype as the baseline and had said that the design need not wait for the sketch. The photo was read by the AI and is not stored in the repository. The complete comparison is `frontend-components.md` Section 12.

| In the sketch, as it was read | In the design | Result |
| --- | --- | --- |
| A box at the top with the product name | The header | Same |
| Three columns under it: a narrow one at the left, two wide ones | Report Library, Document Viewer, AI Research Assistant | Same |
| A row in the left column that reads "10-K" | One row for each report in the Report Library | Same |
| A large box in the middle column | The Document Viewer | Same place and size |
| The Chinese words in that box, which name a PDF original text with an interactive view | The viewer shows the stored report text (option C1, frame V1) and no PDF | **Differs.** See below |
| Small marks above the box, read as a magnifier, a minus, and a plus | Find in the document and text size | Same place; priority 2 (Question 16) |
| Two speech bubbles and a wide box under them in the right column | The turns of the chat and the input | Same content. A question at the right side is a style point that is not promised |
| The word "tool" under the drawing and one line that the edge of the photo cuts off | - | Not used. The AI cannot read the line with certainty and does not guess it |

**The one difference.** The label in the middle box names a PDF. Decision DD-1 (Section 14.1), given about half an hour before the photo, removes every PDF feature and reserves nothing for one. The message with the photo does not take DD-1 back. The AI therefore reads the box as the place of the Document Viewer and keeps DD-1 in force. This reading is an interpretation of the AI. It is put to Xihe Xu for confirmation with the approval of Step 17. If a PDF view was meant, this is a new decision that reverses DD-1, and the four documents would need a change request before any code.

No part of the layout changed after the sketch arrived. The sketch was compared with the design documents and with the static prototype, not with a built page: no page exists.

### 14.7 Record of the Validation (Step 15)

The four documents were produced from one list of rules, one list of tests, and one list of acceptance criteria, so the numbers and the references of the documents cannot drift apart. A second script then checked the written documents against the requirements, the stories, and the code of U0 to U3 in the working tree. Both scripts are tools of this stage, kept outside the repository; they are not product code and not project tests. **Result of the last run, on the files in the repository: 127 checks, 0 failed.**

| # | Point of the authorization | How it was checked | Result |
| --- | --- | --- | --- |
| 1 | The 31 acceptance criteria of U4 are covered | Each of the 31 criteria, and each of the 8 display criteria of other stories that U4 fulfils, must name at least one rule and at least one automated test | Pass: 39 of 39 |
| 2 | The RC-4 criteria are covered and their approval state is right | The 20 criteria of US-10.1 to US-10.4 (6, 8, 3, 3) must each name a rule and an automated test; every document must show RC-4 as proposed and pending | Pass: 20 of 20; RC-4 is shown as pending (G6) in every place. FR-12.11 (original-layout mode, priority 3) has no rule on purpose: it is not designed |
| 3 | Requirements to business rules | Every requirement ID named by a rule must exist in `requirements.md`; each of the 53 requirements that U4 must fulfil must have a rule | Pass |
| 4 | Business rules to test cases | Every rule names a test; every rule of priority 1 names an automated test of priority 1; each of the 222 tests is used by a rule; every rule and test ID named in the text exists once | Pass |
| 5 | Compatible with the real code of U0 to U3 | Every module, name, method, parameter, field, error code, and enum value of U0 to U3 that the design names was looked up in the code. The fields of each stream schema were compared with its entity in `domain.py` | Pass. Five planned contract tests (UT-A-05, UT-A-06, UT-A-07, UT-A-18, UT-A-30) fail if one of these names changes later |
| 6 | No second implementation | Review of every flow against the code | Pass, with two points that the reviewer should know. (a) U2 tells whether a quote is in a passage, not where; U4 finds the position by calling `normalise_quote` of U2 for each character, and UT-A-18 proves that both agree. (b) The rule for the year of a table column is a private function of U3; U4 states the same rule again with public fields (`domain-entities.md` Section 9, detail 12), and UT-A-21 to UT-A-23 test the three cases in which the rule refuses a column. No test can call the private function, so a later change of that rule in U3 would not fail a test of U4 by itself: this is named as a risk. No agent, tool, prompt, check of an answer, calculation, or formatting of a number is built again |
| 7 | No dependency that is not approved | The design names only packages that `pyproject.toml` already declares (fastapi, uvicorn, streamlit, httpx, pydantic); the libraries that `tech-env.md` prohibits appear only as "not used" | Pass. `pyproject.toml`, `uv.lock`, and `tech-env.md` are unchanged |
| 8 | No page design that cannot be built | Every Streamlit element and parameter that the design names was looked up in the installed Streamlit 1.68.0 | Pass for existence. **Not checked in a browser:** the look, the frame, and the jump to the anchor (manual checks MV-1 to MV-8; fallback viewer mode if MV-2 fails). `AppTest` has no accessor for a frame, so the page keeps the address of the frame in the session state for the tests |
| 9 | No false assumption about the data | The numbers of the local library that the documents state (3 companies, 7 reports, 2,080 passages, 239 figures, the sizes of the reports) were read from the library again; the four documents were searched for names of companies and for tickers | Pass: the numbers match and no company is named. The shares of located figures (103 of 239) and of table rows found once (2,835 of 2,862) are measurements on this library only and are stated as such. The full library of 10 companies is not on this laptop |
| 10 | No error that is not handled | The error table of `business-logic-model.md` Section 10 was read against every flow: 25 failures (E1 to E25), each with the place that catches it, what the user sees, a rule, and a test. The 8 error codes of U3 that the design names exist in the code; the codes of the API are in `business-rules.md` Section 3.1 and the 4 problems of the start in Section 2.1 | Pass. Three cases can be shown only by hand: the frame that does not load (MV-2), the closed browser tab (MV-5; its wrapper is tested by IT-A-17), and Ctrl+C on both systems (MV-6) |
| 11 | No risk that a key leaks | Review of the rules of the security section and of the flows: the page process loads no settings and gets an environment without the three secret values (BR-U4-99); no answer of an endpoint, no text of the page, and no log line holds them, and the run log of U3 gets them as values to scrub (BR-U4-100); no error body carries the text of an exception, a path, or a setting (BR-U4-18, BR-U4-19); the four documents hold no text that looks like a key | Pass. The file `.env` was not read in this stage |
| 12 | No PDF design is left | Every line of the four documents that names PDF was listed and read | Pass: 10 lines, each a negation or the record of the decision (DD-1, BR-U4-4, the excluded features, the label of the sketch). Streamlit has an element for PDF files; the design never calls it |

**What this validation does not show.** It checks documents. No code of U4 exists, so no rule is proven by a test yet; the 222 tests are planned, not written and not run. Nothing was shown in a browser. No real model was called and no evaluation was run. The scenario that needs a company outside the local library (Question 15) is recorded as Not Run. The project test suite was not run in this stage because no file under `src/` or `tests/` was changed (checked by the modification times of the files).

### 14.8 Approval of 2026-12-16T04:38:55Z, Decision DD-2 on the Layout, and the Process Exception (Step 17)

**Approval.** Xihe Xu, acting owner of U4, approved the U4 Functional Design on 2026-12-16T04:38:55Z: the core of the four documents, with DC-1, DC-2, UC-9, and DD-1 kept in force. The complete message is in `aidlc-docs/audit.md`. The approval is that of one member. G2, G3, G4, G5, and G6 (RC-4) stay open, and nothing is recorded for another member.

**Decision DD-2: the layout.** In the same message Xihe Xu changed the layout decision of this plan.

| Before (Sections 5.1, 14.4, 14.6; Questions 5 and 17) | After DD-2 |
| --- | --- |
| The wireframe of Section 5.1 and the prototype `u4-ui-prototype.html` are the baseline | The research workspace of `aidlc-docs/construction/plans/u4-workspace-preview.html` is the reference. The earlier prototype is history |
| The hand-drawn sketch is compared with the design (Section 14.6) | The sketch is withdrawn as a basis of design and of acceptance. Section 14.6 is history |
| Library 20%, viewer 45% in the middle, assistant 35% at the right | A thin top bar; the library in the native sidebar, which can be collapsed; the assistant at the left of the main area (about 55%); the viewer at the right (about 45%) |
| One header with the product name and the tagline | A top bar with the mark and name, the entry to the library, the company with its ticker, the ticked years, the mode, and the status |
| The visual direction of Section 5.6 | The palette of the reference prototype: light page, white panels, dark blue text, blue controls, teal evidence, a light yellow mark; no emoji as an icon |

The question that Section 14.6 put to Xihe Xu (the label of the middle box of the sketch) needs no answer any more: the sketch is withdrawn, and the same message confirms DD-1 (no PDF of any kind; C1 with V1; V2 as the fallback).

Where the change is written, each as a dated note with the earlier text kept: `frontend-components.md` Section 14; `business-rules.md` Section 22 (BR-U4-71 and BR-U4-122 as revised); `business-logic-model.md` Section 15 (PT-01, PT-09, PT-57, MV-1, MV-4 as revised; PT-59 added); `requirements.md` Section 16 (FR-12.1 of the proposal RC-4 as revised; RC-4 stays pending). The 17 questions are not asked again. Counts after the change: 123 rules; 223 planned tests (215 automated, 8 manual).

**Process exception for the Code Generation of U4.** By the rule of the workflow, the Code Generation plan is approved before code is written. Xihe Xu ordered for U4 that the plan is written in full and that the work then goes on to the code without a stop for an approval of the plan. This is recorded as an exception that Xihe Xu ordered. It is **not** an approval of the plan: Xihe Xu had not read the plan when the order was given. The final acceptance of the code stays with Xihe Xu and is not recorded by the AI.
