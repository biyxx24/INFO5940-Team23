# U4 Code Generation Plan: API, Web Page, Launcher, and Evaluation

**Unit:** U4 (C11 API, C12 web page, C13 evaluation, C14 launcher).
**Stage:** CONSTRUCTION, Code Generation, Part 1 (Planning) and Part 2 (Generation).
**Prepared:** 2026-12-16, at the request of Xihe Xu of 2026-12-16T04:38:55Z (the complete text is in `aidlc-docs/audit.md`).
**Design:** the four documents in `aidlc-docs/construction/u4-api-web-launcher-evaluation/functional-design/`, approved by Xihe Xu, acting owner of U4, on 2026-12-16T04:38:55Z, with the layout of decision DD-2 (`frontend-components.md` Section 14).
**State:** see Section 10 (progress log). This plan is the single source of truth for the Code Generation of U4.

---

## 0. Status and Preconditions

### 0.1 The Process Exception

The workflow asks for an approval of this plan before code is written. Xihe Xu ordered for U4 that the plan is written in full and that the work goes on to the code without a stop. This is recorded as an exception ordered by Xihe Xu. **It is not an approval of this plan: Xihe Xu had not read it when the order was given.** The work stops only for a major conflict of architecture, a paid call that becomes necessary, a needed change of production code of another unit, or a blocker that cannot be solved inside U4. The final acceptance of the code stays with Xihe Xu and is not recorded by the AI.

### 0.2 Approvals

| Item | State |
| --- | --- |
| U4 Functional Design | Approved by Xihe Xu, acting owner of U4 (2026-12-16T04:38:55Z) |
| DC-1, DC-2 (acting owner of U4), UC-9 (owner of U3), DD-1 (no PDF), DD-2 (layout) | In force |
| G2 (U2 after UC-3, Chengcheng Chen), G3 (UC-4, other owners of U0), G4 (RC-3, team), G5 (owner of U4, Jiayi Luo and team), G6 (RC-4, team) | **Open.** Nothing is recorded for another member. The code is written before them at the instruction of Xihe Xu |

### 0.3 Limits of This Stage

- No paid API call and no real model. Every automated test and every verification is offline, with the scripted model and the fake or local embeddings.
- No download from the SEC, no ingestion, no new embeddings, no change of the library in `data/`. The file `.env` is not changed and its values are not read or printed.
- No change of production code of U0 to U3, of `tech-env.md`, or of the dependencies in `pyproject.toml`. No new third-party package.
- No company, year, number of reports, financial number, evidence ID, or answer in the code of U4.
- No commit and no push.
- No test is removed, skipped, or weakened to get a pass. Results are reported from real runs only.

### 0.4 The Code As It Stands

Checked in the working tree on 2026-12-16 before this plan: no file of U4 exists (`api/`, `ui/`, `evaluation/`, `runtime.py`, `launcher.py`). `pyproject.toml` declares fastapi, uvicorn, streamlit, httpx, pydantic and the three entry points (`reporttrace`, `reporttrace-ingest`, `reporttrace-eval`). The interfaces of U0 to U3 that the design names were read again in the code; they are as `domain-entities.md` Section 1 lists them.

---

## 1. Unit Context

| Topic | Content |
| --- | --- |
| Stories | The 31 acceptance criteria assigned to U4, the 8 display criteria of other stories, and the 20 criteria of US-10.1 to US-10.4 (RC-4, pending): `business-logic-model.md` Section 12 |
| Depends on | U0 `domain`, `settings`; U1 `storage` (read side); U2 `agent/checking.py`, `agent/context.py`, `tools/numbers.py`; U3 `agent/service.py`, `conversations.py`, `factory.py`, `models.py`, `run_log.py`, `tables.py`, and for the real-model run of the evaluation the call budget of `agent/live_check.py`. Public names only |
| Interfaces of U4 | 11 HTTP endpoints; the NDJSON stream; the document page; `build_runtime`; `create_app`; the three commands |
| Data owned by U4 | None in the library. In memory: the cache of composed reports. On disk: the files of an evaluation run under the data folder |
| Layers | `ui` -> HTTP -> `api` -> `runtime` -> U3 -> U2 -> U1. `ui` imports of the package only `reporttrace.api.schemas` |

## 2. Details That the Design Leaves to This Plan

| # | Detail | Decision |
| --- | --- | --- |
| 1 | Highest number of model requests of a real evaluation run (routine detail 24 of the design) | The command takes `--max-model-calls`; its default is the number of questions to run times `QUESTION_LIMIT + 2` (12 with the limits of U3). The number is printed before the run and enforced with `CallBudget` and `attach_budget` of U3 (`agent/live_check.py`): a call beyond it is refused before it is sent. Without `--confirm-real-model` nothing is sent |
| 2 | How the page gets its client in a page test | The page takes the client from the session state when a test put one there (`BackendClient(http=TestClient(app))`); otherwise it builds one from `REPORTTRACE_BACKEND_URL` |
| 3 | The control "Report library" of the top bar (DD-2) | A session flag `library_open`, given to `st.set_page_config(initial_sidebar_state=...)` in every run |
| 4 | Theme of the page (DD-2) | The launcher passes the theme options of Streamlit; `ui/theme.py` holds the palette and the one style block. A unit test checks that both name the same colours |
| 5 | Heights of the areas | Constants of `ui/theme.py`: the box of the turns, the frame, and the text box of the card |
| 6 | The evaluation set of the team | `evaluation/questions.json` is written by the members, not by this stage. The commands say how to create it when it is missing. The tests use `tests/fixtures/evaluation/fixture_questions.json`, marked as test data |
| 7 | Test support | `tests/fakes/u4.py`: a runtime and an app on the sample library or on a custom library, with the scripted model; helpers for page tests |

## 3. Files

Application code (never in `aidlc-docs/`):

| File | Content | Phase |
| --- | --- | --- |
| `src/reporttrace/runtime.py` | `Runtime`, `RuntimeProblem`, `build_runtime` | 1 |
| `src/reporttrace/api/__init__.py`, `app.py`, `errors.py`, `dependencies.py`, `schemas.py` | The app factory, the error shape, the dependencies, every schema | 2 |
| `src/reporttrace/api/routers/__init__.py`, `health.py`, `library.py`, `questions.py`, `evidence.py` | The endpoints | 2 |
| `src/reporttrace/api/reports.py`, `document.py`, `locating.py`, `sources.py` | The composed report and its cache; the document page; the positions of marks; the sources of an answer | 3 |
| `src/reporttrace/ui/__init__.py`, `app.py`, `client.py`, `state.py`, `views.py`, `texts.py`, `theme.py` | The page | 4 |
| `src/reporttrace/launcher.py` | The one-command start | 5 |
| `src/reporttrace/evaluation/__init__.py`, `question_set.py`, `runner.py`, `metrics.py`, `report.py`, `cli.py` | The evaluation | 6 |

Tests:

| File | Tests |
| --- | --- |
| `tests/fakes/u4.py`, `tests/fixtures/evaluation/fixture_questions.json` | Support and test data |
| `tests/unit/test_runtime.py` | UT-A-56, UT-A-57 |
| `tests/unit/api/test_schemas.py`, `test_errors.py`, `test_contracts.py` | UT-A-01 to UT-A-11, UT-A-58 |
| `tests/unit/api/test_locating.py` | UT-A-12 to UT-A-30 (and UT-A-31 to UT-A-37 with priority 2) |
| `tests/unit/api/test_document.py`, `test_reports.py` | UT-A-38 to UT-A-43, UT-A-46, UT-A-47 (and UT-A-44, UT-A-45, UT-A-48 with priority 2) |
| `tests/unit/api/test_sources.py` | UT-A-49 to UT-A-55 |
| `tests/unit/api/test_static.py` | UT-A-59 to UT-A-63 |
| `tests/integration/test_api.py`, `test_api_questions.py`, `test_api_evidence.py` | IT-A-01 to IT-A-27, IT-A-30 to IT-A-33 (and IT-A-28, IT-A-29 with priority 2) |
| `tests/unit/ui/test_state.py`, `test_client.py`, `test_static.py` | UT-P-01 to UT-P-23 |
| `tests/ui/test_page_smoke.py`, `test_page_answer.py`, `test_page_evidence.py`, `test_page_states.py` | PT-01 to PT-54, PT-59 (and PT-55 to PT-58 with priority 2) |
| `tests/unit/test_launcher.py` | UT-L-01 to UT-L-10 |
| `tests/unit/evaluation/test_question_set.py`, `test_metrics.py`, `test_report.py`, `test_cli.py`; `tests/integration/test_evaluation_runner.py` | UT-E-01 to UT-E-18; IT-E-01 to IT-E-03 |
| `tests/acceptance/test_u4_real_library.py` | AT-U4-01 to AT-U4-05 (and AT-U4-06 with priority 2) |

Documentation: `aidlc-docs/construction/u4-api-web-launcher-evaluation/code/code-summary.md`; a short update of `README.md` (how to start the product).

## 4. Rules for Every Step

- A step is done when its files exist, its tests are written and pass, and `ruff check`, `ruff format --check`, and `mypy` are clean for the files of the step. Then its box is marked.
- Each test function names its test ID in its name or in its docstring. A parametrized test keeps the ID.
- Work is incremental: after each module its tests are run and the faults are fixed before the next module.
- A fault found in code of U0 to U3 is recorded in Section 10 and in the code summary; the code of the other unit is not changed.

## 5. Steps (Part 2)

### Phase 0: Records

- [x] **Step 1:** Record the approval of the Functional Design, decision DD-2, and the process exception in `audit.md`, `aidlc-state.md`, the Functional Design plan (Step 17, Section 14.8), and the design documents (dated notes). Write this plan.

### Phase 1: Runtime and Infrastructure

- [x] **Step 2:** `runtime.py`: `build_runtime` with the six checks of `business-logic-model.md` Section 3.1, the four problem codes, the two levels of readiness, `close`. Test support `tests/fakes/u4.py`. Tests: UT-A-56, UT-A-57. Rules: BR-U4-9, BR-U4-10, BR-U4-100, BR-U4-102. Done when: a runtime on the sample library answers a scripted question through its service, and each problem gives its code without creating a file.

### Phase 2: FastAPI Backend

- [x] **Step 3:** `api/errors.py`, `api/schemas.py`, `api/dependencies.py`, `api/app.py`: the one error shape, the handlers, every schema of `domain-entities.md` Sections 2 to 4, `get_runtime`, `require_library`, `require_questions`, `create_app` without CORS and without documentation pages. Tests: UT-A-01 to UT-A-11, UT-A-58. Rules: BR-U4-13 to BR-U4-19, BR-U4-23.
- [x] **Step 4:** `routers/health.py` and the companies endpoint of `routers/library.py`. Tests: IT-A-01, IT-A-02, IT-A-04, IT-A-05, IT-A-31, IT-A-32, IT-A-33. Rules: BR-U4-11, BR-U4-12, BR-U4-14, BR-U4-34, BR-U4-104.

### Phase 3: Document Viewer and Evidence Linking (backend side)

- [x] **Step 5:** `api/reports.py` (the composed report and its cache of 8) and `api/document.py` (`render_document`, the headers), with the report and document endpoints in `routers/library.py`. Tests: UT-A-38 to UT-A-43, UT-A-46, UT-A-47, IT-A-25, IT-A-26, IT-A-27. Rules: BR-U4-35 to BR-U4-42, BR-U4-51.
- [x] **Step 6:** `api/locating.py`: `quote_span`, `quoted_figure_mark`, the mapping of a table row to its characters. Tests: UT-A-12 to UT-A-30. Rules: BR-U4-43 to BR-U4-48.
- [x] **Step 7:** `api/sources.py`: `build_sources` with its guards. Tests: UT-A-49 to UT-A-55. Rules: BR-U4-24, BR-U4-25, BR-U4-33, BR-U4-57, BR-U4-58.
- [x] **Step 8:** `routers/questions.py` (the stream, the conversations) and `routers/evidence.py` (evidence, context, figure). Tests: IT-A-06 to IT-A-24, IT-A-30, IT-A-03. Rules: BR-U4-3, BR-U4-20 to BR-U4-33, BR-U4-53 to BR-U4-56. Checked in particular: the evidence of one conversation never reaches another; a closed stream frees the conversation; a cleared conversation is started again.
- [x] **Step 9:** Static checks of the backend. Tests: UT-A-59 to UT-A-63. Rules: BR-U4-1, BR-U4-2, BR-U4-4 to BR-U4-8.

### Phase 4: Streamlit Front End

- [x] **Step 10:** `ui/texts.py`, `ui/theme.py`, `ui/state.py`, `ui/client.py`. Tests: UT-P-01 to UT-P-23. Rules: BR-U4-28 to BR-U4-32, BR-U4-61 to BR-U4-70, BR-U4-75, BR-U4-79, BR-U4-91, BR-U4-96, BR-U4-97, BR-U4-99, BR-U4-101.
- [x] **Step 11:** `ui/views.py` and `ui/app.py` in the layout of DD-2: the top bar with the library control; the Report Library in the sidebar; the assistant (turns, live steps, the four parts, figures and comparison tables, citations, suggestions, input, Clear); the Document Viewer (toolbar, Evidence Card, frame, text mode); the ten states. Tests: PT-01 to PT-54, PT-59. Rules: Sections 8 to 13 of the rules, BR-U4-71 as revised.

### Phase 5: Launcher

- [x] **Step 12:** `launcher.py`: settings, ports, backend, health wait, page with an environment without the secrets, theme options, stop of both processes, exit codes 0, 1, 2. Tests: UT-L-01 to UT-L-10. Rules: BR-U4-116 to BR-U4-119, BR-U4-99, BR-U4-104.

### Phase 6: Evaluation Infrastructure

- [x] **Step 13:** `evaluation/`: the question schema and loader, the runner on `build_runtime`, the six metrics, the two rating sheets and the adjudication sheet, the report, the command line with `check`, `run`, `report`, the fixture set. Tests: UT-E-01 to UT-E-18, IT-E-01 to IT-E-03. Rules: BR-U4-105 to BR-U4-115. Checked in particular: the retrieval metric of a follow-up question counts only what its own turn retrieved or names how earlier evidence is treated; a figure is compared by label, year, unit, and amount; no rating and no checker is ever written by the tool.

### Phase 7: Testing and Integration

- [x] **Step 14:** Acceptance tests on a read-only copy of the local library: `tests/acceptance/test_u4_real_library.py`. Tests: AT-U4-01 to AT-U4-05. Rules: BR-U4-7, BR-U4-24, BR-U4-36, BR-U4-45, BR-U4-47.
- [x] **Step 15:** The whole suite: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest` with coverage. Every fault of U4 is fixed. The numbers are recorded in Section 10.
- [x] **Step 16:** Offline run verification: the backend and the page are started on the local library without a model call; the reading endpoints, the document page, and the page are checked; screenshots of the real page are taken where the tools of this laptop allow it. The eight manual checks MV-1 to MV-8 are prepared as a list with what was and what was not seen. Nothing is reported as seen that was not seen.
- [x] **Step 17 (priority 2, only after Steps 2 to 16):** The location of a filed figure with its endpoint (UT-A-31 to UT-A-37, IT-A-28, AT-U4-06); the search of the open report (UT-A-45, UT-A-48, IT-A-29, PT-55); zoom and fit (UT-A-44, PT-56); enlarge (PT-57); Stop (PT-58). Each feature is built whole with its tests or left out and reported as not built.
- [x] **Step 18:** Documentation: `code-summary.md` (what was built, the files, the checks with their real numbers, what was not verified, what needs a paid call), a short update of `README.md`, `aidlc-state.md`, `audit.md`.
- [x] **Step 19:** Present the completion message with its two options and wait for the acceptance of Xihe Xu. No approval is recorded by the AI.

## 6. Build Order and Dependencies

```text
Step 2 runtime
  -> Step 3 errors, schemas, app -> Step 4 health, companies
  -> Step 5 reports, document -> Step 6 locating -> Step 7 sources -> Step 8 questions, evidence -> Step 9 static checks
  -> Step 10 page state, client -> Step 11 page
Step 12 launcher        (needs only the settings and the name of the app factory)
Step 13 evaluation      (needs Step 2)
Step 14 to Step 19      (need everything above)
```

Text alternative: the runtime comes first. The backend is built on it in the order errors and schemas, health and companies, reports and document, locating, sources, questions and evidence. The page needs the schemas and the endpoints. The launcher needs only the settings; the evaluation needs only the runtime; both can be written beside the backend. The acceptance tests, the whole suite, the run verification, the features of priority 2, and the documentation come last.

## 7. What Is Verified How

| Concern of the request | Where |
| --- | --- |
| Evidence of one conversation is not seen by another | IT-A-13, IT-A-19, UT-A-53 |
| Evidence of earlier turns and the retrieval metric | UT-E-08, IT-E-01 (the rule is stated in the report of the evaluation) |
| Release of resources when the stream is cut | IT-A-17 |
| Clearing and starting a conversation again | IT-A-19, PT-24 |
| A figure of the evaluation agrees in label, year, unit, and amount | UT-E-07 |
| The year of a table column agrees with the check of U3 | UT-A-19 to UT-A-23, UT-A-30, AT-U4-04; one added contract test compares the decision of U4 with the public answer check of U3 on the same table |
| No key in the page process | UT-P-15, UT-P-22, UT-L-02 |
| No real model | Every test uses the scripted model; the evaluation command refuses a real run without its flag (UT-E-17) |

## 8. Risks

| Risk | Handling |
| --- | --- |
| The frame, the jump to the anchor, the live steps, the closed tab, and Ctrl+C need a real browser or a real terminal | Manual checks MV-1 to MV-8; the text mode of the viewer; the card does not depend on the frame |
| A style rule on inner markup of Streamlit breaks with another version | Used for looks only |
| The time left before the deadline | Must first; a feature of priority 2 is built whole or not at all |
| The real model with U4 is not measured | No paid call is authorized; the needed calls are listed in the code summary |

## 9. Completion Criteria of the Stage

Every box of Steps 1 to 16, 18, and 19 is marked; the suite passes with no test of U4 skipped except the acceptance tests on a laptop without the local library; `ruff`, the format check, and `mypy` are clean; the code summary gives the real numbers; the features of priority 2 are each reported as built with tests or as not built.

## 10. Progress Log

| Date (UTC) | Step | Result |
| --- | --- | --- |
| 2026-12-16T05:19:50Z | 1 | Done before the code: the approval of the Functional Design by Xihe Xu, decision DD-2, and the process exception are in `audit.md` (2026-12-16T04:46:01Z), in `aidlc-state.md`, and in the design documents. |
| 2026-12-16T05:19:50Z | 2 | `runtime.py` and `tests/fakes/u4.py` written. `tests/unit/test_runtime.py`: 9 passed, 0 skipped (UT-A-56, UT-A-57). A first run had 1 skipped test (the index folder of the sample library cannot be removed on Windows); the test now uses a written library without an index folder and is not skipped. |
| 2026-12-16T05:19:50Z | 3 | `api/errors.py`, `schemas.py`, `dependencies.py`, `app.py` written. `test_schemas.py` 40 passed, `test_contracts.py` 5 passed, `test_errors.py` 28 passed (UT-A-01 to UT-A-11, UT-A-58). Found and fixed: a dependency that raises ran before the validation was reported, so a request that is not valid got 503 without a library; the two guards are now plain functions that each endpoint calls first (BR-U4-15). |
| 2026-12-16T05:19:50Z | 5, 6, 7 | `api/reports.py`, `document.py`, `locating.py`, `sources.py` written. `test_document.py` 14 passed (UT-A-38 to UT-A-48), `test_locating.py` 35 passed (UT-A-12 to UT-A-37, with the two contract tests against U2), `test_sources.py` 10 passed (UT-A-49 to UT-A-55). |
| 2026-12-16T05:19:50Z | 4, 8 | The four routers written. `tests/integration/test_api.py`, `test_api_questions.py`, `test_api_evidence.py`: 58 passed (IT-A-01 to IT-A-33, with the two of priority 2, IT-A-28 and IT-A-29). The degraded states use the real `build_runtime`. No production code of U0 to U3 was changed. |
| 2026-12-16T05:19:50Z | 9 | `tests/unit/api/test_static.py`: 155 passed (UT-A-59 to UT-A-63, one case for each source file). Two checks were first too strict and were corrected, not the code: U4 reuses the number helpers `tools.numbers` and `tools.formatting` of U2, and a local variable named `requests` is not an import. One change of code: the font keyword `-apple-system` was removed from the document style. Noted deviation from the wording of UT-A-61: `pydantic_core` (the core of Pydantic) is allowed, and `runtime.py` names two types of `langchain_core` inside `if TYPE_CHECKING:` only, for the signature of `build_runtime`. The checks run again on the files of the page and of the evaluation when these exist. |
| 2026-12-16T05:19:50Z | 2 to 9 | Together: 354 passed, 0 failed, 0 skipped (`tests/unit/api`, `tests/unit/test_runtime.py`, the three `test_api*` files; run with `--no-cov`). `ruff check` and `ruff format --check` clean on these files; `mypy`: no issues in 65 source files. No model call, no network, no change of `data/`. |
| 2026-12-16T05:19:50Z | 12 (not finished) | `launcher.py` and `tests/unit/test_launcher.py` were written by a subagent and checked again in the main session: 54 passed, 1 failed. The failing case is UT-L-10 for `reporttrace-eval`: `reporttrace.evaluation.cli` does not exist yet (Step 13 is still running). The step stays open until the case passes. |
| 2026-12-16T05:57:18Z | 12 | UT-L-10 for `reporttrace-eval` passes now that `reporttrace.evaluation.cli` exists: `tests/unit/test_launcher.py` 55 passed, 0 failed. Deviations of the launcher, kept and to be named in the code summary: the extra page option `--server.showEmailPrompt false`; two equal ports are refused; the command takes no arguments (`-h` prints the help and exits 0). |
| 2026-12-16T05:57:18Z | 13 | `src/reporttrace/evaluation/` (`question_set`, `runner`, `metrics`, `report`, `cli`), the fixture `tests/fixtures/evaluation/fixture_questions.json` (marked `test_data: true`, invented authors and checkers), `tests/fakes/evaluation.py` and the tests were written by a subagent and checked again in the main session: `tests/unit/evaluation` with `tests/integration/test_evaluation_runner.py` 145 passed (UT-E-01 to UT-E-18, IT-E-01 to IT-E-03); ruff and mypy clean; the static checks pass on the new files. `run` builds a model only after `--confirm-real-model`; without it the command prints the bound of model requests (questions x 12) and stops. `evaluation/questions.json` was not created: the team writes it. Points the subagent left open for a decision, to be listed in the code summary: an error question counts as not correct in answer quality; 12 requests per question may be one too few in the worst case (the bound stays a hard cap). |
| 2026-12-16T05:57:18Z | 14 | `tests/acceptance/test_u4_real_library.py`: 6 passed (AT-U4-01 to AT-U4-06) on a copy of `data/live-check` made in a temporary folder; the library itself is only read. Measured on the copy: 3 companies, 7 reports, 2,080 passages, 2,862 table rows all found again in their passages, 81 quotes checked in 84 sampled passages, 239 filed figures of which 103 are located (154 places); the others get no location, as BR-U4-47 asks. The answers come from the scripted model; no real model is called. |
| 2026-12-16T05:57:18Z | static (2 to 13) | `tests/unit/api/test_static.py` now runs on every U4 source file, the page and the evaluation included: 190 passed. |
| 2026-12-16T06:19:00Z | 16 | Offline run verification, seen by the AI in headless Microsoft Edge on this laptop, not by a person. (a) `uv run reporttrace` with `DATA_DIR=data/live-check`, `EMBEDDING_BACKEND=local` and `REPORTTRACE_NO_BROWSER=1`: the backend answered on `127.0.0.1:8000` (health `ok`, 3 companies, 7 reports, questions enabled) and the page on `127.0.0.1:8501`; the document page has the Content-Security-Policy with `frame-ancestors` of the page, `nosniff`, `no-referrer`, `no-store`, no script and no outside address; no question was asked. In the browser: a tick enables the input; opening a report of another company does not change what the AI may search; Previous, Next, Back, find in the report (20 places, marks in the frame), enlarge, the status panel, Single-Year and Comparison with two and three years, and the library control of the top bar work. (b) The real backend on a copy of the library with the scripted test model (a scratch harness, no real model) and the real page: the answer with its four parts, a sentence citation moves the frame to its passage, a quote citation adds the mark, a second click on the same citation loads the frame again, a filed-figure citation locates row and cell and the card says why, Clear empties the chat, a failed question shows its plain message, and the page requested only `127.0.0.1`. Screenshots at 1440x900, 1920x1080, 1366x768 are in the scratchpad of the session, not in the repository. |
| 2026-12-16T06:19:00Z | 16 (faults found and fixed) | Five faults of the page, found only in the browser and fixed in `ui/theme.py` and `ui/views.py`: (1) Streamlit removes `<svg>` from `st.html`, so the logo did not show; it is now drawn by the style block, and the static test checks that; (2) the frame and the turns had fixed heights and the viewer ran below a 900-pixel window; both now follow the height of the window (CSS, Streamlit sets the height by `flex-basis`); (3) the toolbar of the viewer took seven rows; the note shares a row with the filing link and the year with the section; (4) unticking the last year of a company folded its group under the mouse; each group now keeps the state the reader gave it; (5) the chat avatars had the default red and orange of Streamlit; they use the blue of the design. Search results are left-aligned. `tests/unit/ui`: 257 passed after the changes; ruff and mypy clean. |
| 2026-12-16T06:19:00Z | 15 (interim) | A first run of the whole suite: 1,799 passed, 4 failed. Two failures were PT tests still being written. Two (UT-P-22, UT-P-23) failed only in the whole run with `OSError: [Errno 24] Too many open files`: Chroma keeps one system with its files open for every index folder that a process opens, and the suite opens hundreds of temporary libraries (the U1 ingestion tests among them). Fixed in test code only: `tests/conftest.py` stops, after each test module, the Chroma systems that the module opened (the acceptance folder, which shares one library for the session, is left alone). Open file descriptors now stay at 17 for the whole run instead of 518. No production code changed for it. The final numbers follow when the page tests are complete. |
| 2026-12-16T06:19:00Z | 18 (part) | `README.md`: a short section "Running ReportTrace" (one command, the two addresses, how to use the page) and the layout sentence now names `src/reporttrace/` and `tests/`. |
| 2026-12-16T06:43:01Z | 10, 11 | `ui/texts.py`, `theme.py`, `state.py`, `client.py`, `views.py`, `app.py` in the layout of DD-2. `tests/unit/ui`: 257 passed (UT-P-01 to UT-P-23 and the static checks of the page). The page tests `tests/ui/` (PT-01 to PT-59, 138 cases in 5 files) were written by a subagent and checked again in the main session: 138 passed. While they were written, three faults of `views.py` were fixed (the library is disabled while the backend cannot be reached; an empty sidebar says why; a calculation card opened from a sentence or as an input shows the result of the answer's figure row, which was PT-31). In the main session the result and the unit of a calculation became two fields (they read "24.4% %" together); the three expectations of PT-31 were changed with it. Known limits that were not changed are listed in Section 9 of the code summary. |
| 2026-12-16T06:43:01Z | 17 | Priority 2, built whole with their tests: the location of a filed figure (UT-A-31 to UT-A-37, IT-A-28, AT-U4-06), find in the open report (UT-A-45, UT-A-48, IT-A-29, PT-55), text size and fit (UT-A-44, PT-56), enlarge (PT-57), Stop (PT-58; the click that closes the stream in a browser is not seen). Not built: C2 (Optional). |
| 2026-12-16T06:43:01Z | 15 | The whole suite on the working tree: `ruff check .` all checks passed; `ruff format --check .` 173 files already formatted; `mypy` no issues in 72 source files; `pytest` 1,852 passed, 0 failed, 0 skipped (170 seconds), coverage 99% of 7,319 statements (80 not covered); the U4 modules that are measured (backend, runtime, launcher, evaluation) 99% of 2,757 statements (16 not covered), the evaluation package 100%. The page is outside coverage by the configuration and is covered by the page tests. No test was removed, skipped, or weakened to pass; no `# type: ignore` was added in `src`. |
| 2026-12-16T06:43:01Z | 18 | `aidlc-docs/construction/u4-api-web-launcher-evaluation/code/code-summary.md` written (files, how to start, what works, Interactive Evidence Linking as built, the checks, the run verification, MV-1 to MV-8, deviations, known limits, points for the team, what needs a paid call). `README.md` updated (Step 16 row). `aidlc-state.md` and `audit.md` updated. |
| 2026-12-16T06:43:01Z | 19 | The completion message with its two options is presented to Xihe Xu. No approval is recorded by the AI; the acceptance of U4 Code Generation is with Xihe Xu. |
| 2026-12-16T06:49:06Z | Approval | Xihe Xu, acting owner of U4, answered the completion message: "Continue to Next Stage - Approve code generation and proceed to Build & Test". G2 to G6 stay open. |
