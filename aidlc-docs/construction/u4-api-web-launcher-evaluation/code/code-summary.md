# U4 API, Web, Launcher and Evaluation - Code Summary

**Status.** This code was written under the process exception that Xihe Xu, acting owner of U4, ordered on 2026-12-16T04:38:55Z: the Code Generation plan was written and carried out without a pause for its approval. Nobody has reviewed the plan step by step, and nobody has accepted this code yet. The final acceptance of U4 Code Generation is Xihe Xu's; the AI does not record it. The confirmation of Xihe Xu as acting owner by Jiayi Luo and the team (G5), and the open points G2, G3, G4, and G6, stay open. RC-4 (team approval of the layout) is pending.

**Approval.** Xihe Xu, acting owner of U4, approved this Code Generation on 2026-12-16T06:49:06Z ("Continue to Next Stage - Approve code generation and proceed to Build & Test"). G2 to G6 stay open; the approval is not one of Jiayi Luo or of the team.

All numbers in this document come from runs on this laptop (Windows 11) on 2026-12-16. No paid API call and no call of a real model was made.

## 1. Files

### Created: application code (`src/reporttrace/`)

| File | Lines | What it does |
| --- | --- | --- |
| `runtime.py` | 217 | `build_runtime`: opens the library read-only, checks the index and the embedding model, builds the U3 question service once; the four problem codes; the two levels of readiness (library, questions); `close` |
| `api/app.py` | 43 | `create_app`: the routers and the error handlers; no CORS, no documentation pages |
| `api/errors.py` | 172 | The one error shape `{"error": {"code", "message"}}`, the handlers, the fixed messages; no internal text leaves the backend |
| `api/schemas.py` | 499 | Every request and response model of the API, with unknown fields refused |
| `api/dependencies.py` | 94 | `get_runtime`, `require_library`, `require_questions` (called first inside each endpoint, after validation) |
| `api/reports.py` | 208 | The composed report (sections, passages, filing) and its cache of 8 |
| `api/document.py` | 189 | `render_document`: the stored text as one escaped HTML page with an anchor for each passage and section, the marks, find, zoom, fit; the security headers (CSP with `frame-ancestors` of the page, `nosniff`, `no-referrer`, `no-store`) |
| `api/locating.py` | 275 | `quote_span` (the exact characters of a quote), `quoted_figure_mark` (row, fiscal-year column, value, with the table rules of U2 and U3), `row_spans`, `filed_figure_places` (the row of a filed figure, or nothing) |
| `api/sources.py` | 228 | `build_sources`: for every citation of an answer, what it is, where it is, and whether it was found; refuses an ID that the answer did not retrieve |
| `api/routers/health.py` | 42 | `GET /api/health` |
| `api/routers/library.py` | 166 | Companies, report, document, search in a report |
| `api/routers/evidence.py` | 178 | Evidence, context (passage before and after), figure, figure location |
| `api/routers/questions.py` | 147 | `POST /api/questions` (a stream of JSON lines: steps, then the answer with its sources, or an error), `DELETE /api/conversations/{id}` |
| `ui/app.py` | 188 | The Streamlit page: page setup, housekeeping (a stale conversation is deleted; an interrupted stream is stopped), the two columns, the question run |
| `ui/views.py` | 1312 | Top bar, Report Library (sidebar), AI Research Assistant (turns, steps, the four parts, tables, citations, suggestions, input, Clear), Document Viewer (toolbar, Evidence Card, frame, text mode) |
| `ui/state.py` | 591 | `PageState` (frozen) and every transition as a pure function; the ten page states; the input lock |
| `ui/client.py` | 307 | `BackendClient`: HTTP to the backend only, local addresses only, no proxy from the environment, fixed timeouts; the document address of the frame |
| `ui/theme.py` | 239 | The palette of DD-2, the one style block (no script, no network), escaped HTML blocks, the mark of a passage |
| `ui/texts.py` | 242 | Every fixed English text of the page |
| `launcher.py` | 468 | `uv run reporttrace`: settings, ports, the backend, the health wait, the page with an environment without secrets, the browser, Ctrl+C stops both; exit codes 0, 1, 2 |
| `evaluation/question_set.py` | 390 | The question schema and loader; `check` output |
| `evaluation/runner.py` | 356 | `EvaluationRunner` on `build_runtime`; what cannot run, decided without a model call |
| `evaluation/metrics.py` | 751 | Quote accuracy, figure accuracy, retrieval, honest gaps, answer quality, speed; the comparison of a figure by way given, year, label, unit, amount |
| `evaluation/report.py` | 758 | Results, run facts, two rating sheets, adjudication, `report.md` |
| `evaluation/cli.py` | 507 | `reporttrace-eval` with `check`, `run`, `report`; `run` builds a model only after `--confirm-real-model` and holds a hard cap of model requests |

### Created: tests and test support

| File | Tests | What it covers |
| --- | --- | --- |
| `tests/fakes/u4.py`, `tests/fakes/page.py`, `tests/fakes/evaluation.py` | | Builders of libraries, runtimes, events, answers, sources, and evaluation results |
| `tests/fixtures/evaluation/fixture_questions.json` | | Six invented questions, marked `test_data: true`; not a question set of the team |
| `tests/unit/test_runtime.py` | 9 | UT-A-56, UT-A-57 |
| `tests/unit/api/test_schemas.py`, `test_contracts.py`, `test_errors.py` | 40, 5, 28 | UT-A-01 to UT-A-11, UT-A-58 |
| `tests/unit/api/test_locating.py` | 35 | UT-A-12 to UT-A-37, with contract tests against U2 |
| `tests/unit/api/test_document.py`, `test_sources.py` | 14, 10 | UT-A-38 to UT-A-55 |
| `tests/unit/api/test_static.py` | 190 | UT-A-59 to UT-A-63 on every U4 source file |
| `tests/integration/test_api.py`, `test_api_questions.py`, `test_api_evidence.py` | 18, 24, 16 | IT-A-01 to IT-A-33 |
| `tests/unit/ui/test_state.py`, `test_client.py`, `test_ui_static.py` | 208, 28, 21 | UT-P-01 to UT-P-23; the page has no arithmetic, no number conversion, escaped markup only |
| `tests/ui/` | 138 (23 library, 32 assistant, 34 evidence, 16 viewer, 33 states) | PT-01 to PT-59 with Streamlit `AppTest` and the real backend app on test libraries |
| `tests/unit/test_launcher.py` | 55 | UT-L-01 to UT-L-10 |
| `tests/unit/evaluation/` (4 files), `tests/integration/test_evaluation_runner.py` | 126, 19 | UT-E-01 to UT-E-18, IT-E-01 to IT-E-03 |
| `tests/acceptance/test_u4_real_library.py` | 6 | AT-U4-01 to AT-U4-06 on a copy of the local library |

### Changed files that U4 did not create

| File | Change | Why |
| --- | --- | --- |
| `tests/conftest.py` (U0, test code) | One autouse fixture: after each test module, stop the Chroma systems that the module opened | The whole suite reached the limit of open files on Windows (Section 5); no test changed |
| `README.md` | A short section "Running ReportTrace"; the layout sentence names `src/reporttrace/` and `tests/` | Plan Step 18 |

No production code of U0 to U3 was changed. `pyproject.toml`, `uv.lock`, `tech-env.md`, `.env`, `.env.example`, and `data/` are unchanged.

**Who wrote what.** The AI wrote the code in the main session, except three parts that subagents of the same session wrote from a written brief: `launcher.py` with `tests/unit/test_launcher.py`; the `evaluation/` package with its fixture and tests; and the page tests in `tests/ui/`. The main session read each part again and ran its tests, ruff, mypy, and the static checks before marking the step.

## 2. How to Start It

```bash
uv run reporttrace
```

The command reads `.env`, starts the backend (FastAPI) on `http://127.0.0.1:8000`, waits for its health check, starts the page (Streamlit) on `http://127.0.0.1:8501`, and opens the page in the browser. Ctrl+C stops both. The page process gets no API key, no base URL, and no SEC contact string. `REPORTTRACE_NO_BROWSER=1` starts it without a browser.

In the page: open a company in the Report Library (the sidebar, closed and opened by "Report library" in the top bar); tick one fiscal year, or two or three to compare; ask in the AI Research Assistant on the left; click a citation number to see its source in the Document Viewer on the right. A click on a report name opens it in the viewer without changing what the AI may search.

## 3. What Works

**Priority 1 (Must), all built:** the backend endpoints of the design; the stream of steps and the answer; one conversation per selection, with Clear and a new conversation after a change of selection; the page in the layout of DD-2 (thin top bar, library in the native sidebar, assistant about 55%, viewer about 45%); the ten page states; the four parts of an answer, the figures table, the by-year and comparison tables, suggestions; the Evidence Card of a passage, a quoted figure, a filed figure, and a calculation; the document viewer in a frame (V1) with the text-mode fallback (V2, `REPORTTRACE_VIEWER_MODE=text`); the launcher; the evaluation tooling with its fixture.

**Priority 2 (If Time), built with their tests:** the location of a filed figure in the report (UT-A-31 to UT-A-37, IT-A-28, AT-U4-06); find in the open report (UT-A-45, UT-A-48, IT-A-29, PT-55); text size and fit to width (UT-A-44, PT-56); enlarge the viewer (PT-57); Stop of a running question (PT-58).

**Not built:** C2 (Optional). Nothing of DD-1's exclusions (PDF reader, download, generation, rendering, annotation, page navigation, coordinates) exists.

## 4. Interactive Evidence Linking as Built

The page never finds a place by matching a number string. Every place comes from the backend, which checks it against the stored text; the page only passes the place on to the frame as characters to mark.

| Evidence | What the backend checks | What the page shows |
| --- | --- | --- |
| Passage | The passage was retrieved in this conversation; a quote is found word for word (`quote_span`, the same normalisation as the U2 check) | The frame moves to the passage (anchor `#p-<evidence ID>`), the passage has a teal line; the quoted words are marked in light yellow. Without a quote the passage is shown whole and the card says so |
| Quoted figure | Company, report, fiscal-year column by the table heading, row label, unit, scale, and amount, with the table rules of U2 and U3 (`quoted_figure_mark`) | Row and cell marked, or the row only, or the value where it is written; the card names which of these was confirmed |
| Filed figure | The figure's own company and source report; a row whose label names the line item or the filed label, a heading with the fiscal year above one cell, one scale, and the cell times the scale equal to the filed value (`filed_figure_places`) | The frame opens the source report at the row with the cell marked; the card says that label, year, scale, and amount agree. On the real library 103 of 239 filed figures are located; the others get no place |
| Calculation | The recorded calculation of the conversation with its formula, operands, and result | The card shows the formula, the result as the answer shows it, and each input with its own citation, which opens that input |
| Missing | Evidence that is not found, not retrieved, or of another conversation is refused | The card with the reason and the available context ("Show the passages before and after"); no place, no mark, no number is made up |

## 5. Checks and Their Results

| Check | Result |
| --- | --- |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 173 files already formatted |
| `uv run mypy` | Success: no issues found in 72 source files |
| `uv run pytest` (whole suite, offline, with coverage) | 1,852 passed, 0 failed, 0 skipped (170 seconds) |
| Coverage | 99% of 7,319 statements (80 not covered). The U4 modules that are measured (backend, runtime, launcher, evaluation): 99% of 2,757 statements (16 not covered); the evaluation package 100% |

Coverage omits `src/reporttrace/ui/*` by the configuration in `pyproject.toml`; the page is covered by the page tests (PT) and the static checks instead.

**Fault of the suite found and fixed.** The first run of the whole suite had two failures with `OSError: [Errno 24] Too many open files`. Chroma keeps one system, with its files open, for every index folder that a process opens, and the suite opens hundreds of temporary libraries (the U1 ingestion tests among them). The fixture in `tests/conftest.py` stops the systems that each test module opened; open file descriptors stay at 17 instead of 518.

**Measured on a copy of the local library** (3 companies, 7 reports): every passage appears once and in order in its document; 2,862 table rows of 2,080 passages are all found again; 81 quotes of 84 sampled passages are marked at their exact characters; 239 filed figures, of which 103 are located (154 rows).

## 6. Offline Run Verification (Seen by the AI, Not by a Person)

1. `uv run reporttrace` with the local library and without a browser: backend health `ok` (3 companies, 7 reports, questions enabled), page answering; no question asked.
2. Headless Microsoft Edge on the running page at 1440x900, 1920x1080, and 1366x768: the three areas; a tick enables the input; another company's report opens without changing the scope; Previous, Next, Back; find (20 places, marks in the frame); enlarge; status panel; Single-Year and Comparison with two and three years; the library control.
3. A scratch harness (not in the repository) ran the real backend on a copy of the library with the scripted test model, and the real page against it: the four parts of an answer; a sentence citation moves the frame; a quote citation marks the words; a second click on the same citation loads the frame again; a filed-figure citation marks row and cell; Clear empties the chat; a failed question shows its plain message; the page requested only `127.0.0.1`.

Five faults that only a browser shows were found this way and fixed: the logo (Streamlit removes `<svg>` from `st.html`; it is now drawn by CSS), fixed heights that ran past a 900-pixel window (now relative to the window), a toolbar of seven rows (now five), library groups that folded when a year was unticked (each group keeps its state), and the default red and orange chat avatars (now the blue of the design).

## 7. Manual Checks by a Person (MV-1 to MV-8)

None of them has been done by a person. What the AI saw in headless Edge on Windows (Section 6) is listed beside each; it does not replace the check.

| Check | Seen by the AI | Still needs a person |
| --- | --- | --- |
| MV-1 Layout at 1440x900 and 1920x1080, areas scroll, library collapses | Yes, headless Edge | A real window, scrolling by hand |
| MV-2 Frame loads, jumps to the passage, mark visible, second click jumps again | Yes, with the scripted model | With a real answer |
| MV-3 Steps appear one by one, input locked | Input locked while the question ran; the scripted model is too fast to see the steps arrive | With a real model |
| MV-4 Chrome and Edge on Windows, Safari and Chrome on macOS | Edge on Windows only | Three browsers, macOS |
| MV-5 Closing the tab during a question | No | All of it |
| MV-6 One command starts both on `127.0.0.1`; Ctrl+C stops both, Windows and macOS | Start seen; stop was done by ending the processes, not by Ctrl+C | Ctrl+C on both systems |
| MV-7 Card marks, copy control of the source line, sec.gov link in a new tab | Marks and source line seen | Copy and the link |
| MV-8 Only `127.0.0.1` in the network view, apart from a clicked sec.gov link | Yes, for one session with two questions | In a real browser's network view |

## 8. Deviations from the Design

1. The guards `require_library` and `require_questions` are called inside each endpoint, after validation, so a request that is not valid gets 422 and not 503 (BR-U4-15).
2. UT-A-61: `pydantic_core` is allowed; `runtime.py` names two `langchain_core` types inside `if TYPE_CHECKING:` only; U4 may import from `reporttrace.tools` only `numbers` and `formatting` (reuse of U2's number helpers).
3. The font keyword `-apple-system` was removed from the document style because the static check refuses company names in U4 code.
4. Launcher: the extra page option `--server.showEmailPrompt false`; equal ports are refused; the command takes no argument; `BACKEND_HOST` is not used (both processes are always on `127.0.0.1`).
5. The page state is a frozen dataclass with tuples and a few fields beyond the design (`card_turn`, `stale_conversation`, `in_flight`, `library_open`, `viewer_zoom`, `viewer_fit`, `viewer_find`).
6. Data text is drawn with `st.html` in escaped blocks; labels of controls are escaped for Markdown.
7. The frame and the turn list follow the height of the window by CSS (the design named fixed heights in pixels); the numbers in `views.py` remain as the floor.
8. Stop has no handler of its own: a click on it makes Streamlit end the run that reads the stream, the closed stream makes the backend cancel the question (IT-A-17), and the next run of the page marks the question as stopped. The behaviour of the button in a browser during a real stream is not seen.
9. Test client: Starlette's `TestClient` is built on `httpx2`; the stream limits are passed as a tuple that both accept.
10. Evaluation: `load_question_set` returns the whole set (its `test_data` and `version` are needed later); results carry `figure_sources` so that `report` needs no runtime; a follow-up question's retrieval counts only the passages its own turn retrieved; a figure is compared by way given, then year, label, unit, amount, which is stricter than the table of Section 7.3.

## 9. Known Limits of the Page

Found while the page tests were written, and not changed because they are small or need a change of the design. None of them shows a wrong number or a wrong place.

1. While the library is not loaded, the line "Based on" of earlier turns shows the ticker instead of the company name (the names come from the company list at the time of drawing).
2. The message and Retry of states 9 and 10 stand under the top bar, not inside the Document Viewer as the design words it.
3. Month names and "(ended ...)" come from the shared date function of `api/schemas.py`, not from `ui/texts.py` (BR-U4-79 asks for the texts module).
4. The figure card shows the label of the fiscal year as the library stores it; when that label has no end date, the card adds none (the Period field shows the end of the period).
5. In a comparison, a calculation citation names the bare year, because a calculation has no ticker of its own.
6. In state 10 with a missing library, the sidebar says that the library holds no report.
7. The chat input has no character limit of its own; a question over 1,000 characters is refused with its reason (PT-22).

Fixed while the page tests were written: the library is drawn disabled while the backend cannot be reached (state 9); an empty sidebar says that the backend cannot be reached instead of "the library holds no report"; a calculation card opened from a sentence or as an input shows the result of the figure row of the answer, not the raw recorded result; the result and its unit are two fields (they read "24.4% %" together).

## 10. Points for the Team to Decide

1. **Answer quality and errors.** The evaluation counts a question that ended in an error as not correct in answer quality (Section 7.3 says both "answers that were rated" and "an error counts as failed in every metric it belongs to"; the code follows the second).
2. **Model requests per question.** The cap is 12 requests per question (`QUESTION_LIMIT + 2`). A reading of the U3 middleware suggests 13 are possible in the worst case. The cap is always held; in that case the last questions of a run end as `not_run`. `--max-model-calls` sets another cap.
3. **The team question set.** `evaluation/questions.json` does not exist; the team writes it by hand (at least 30 questions with authors and checkers). The tool never writes questions, ratings, or checkers.

## 11. What Needs a Paid Call

Nothing above used a real model. Three things can only be shown with one, and each needs the budget approval of Xihe Xu:

| What | Model requests at most | Why |
| --- | --- | --- |
| A short real-model check of the page: one single-year question, one comparison question, one question the reports cannot answer, asked through `uv run reporttrace` | 36 (3 questions x 12) | MV-2, MV-3, and MV-7 with a real answer; the streaming of real steps |
| The closing of a browser tab during a real question (MV-5) | 12 | The backend must log the question as cancelled and accept the next one |
| The evaluation run with the team's question set | 12 per question (360 for 30 questions) | The metrics of the project; it needs the question set first |
