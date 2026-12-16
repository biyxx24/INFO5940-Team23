# Integration Test Instructions

## Purpose

Integration tests check that the units work together: each test runs the real code of two or more units on a small library, and replaces only what would leave the laptop. The chat model is the scripted recording model (bound with the strict `AgentAnswer` schema, as in production), the embeddings are the fake or the local model, and the SEC is never called. No test reads `.env`.

## Setup

No setup is needed. Each test builds its own sample library in a temporary folder (the U0 fixtures in `tests/conftest.py`), and the backend runs in the test process through the `TestClient` of FastAPI.

The acceptance tests (`tests/acceptance/`) also need the local report library in `data/live-check`, or a folder named by `REPORTTRACE_ACCEPTANCE_DATA`. They copy it to a temporary folder first and open the copy of the database read-only. Where the library does not exist, pytest collects nothing from that folder and reports nothing as skipped.

## Test Scenarios

### Scenario 1: U0 to U1, ingestion into the stores

- **Description**: the whole ingestion on the sample report, read back through the stores.
- **Test**: `tests/integration/test_ingestion.py` (11 tests).
- **Expected results**: companies, fiscal-year labels, passages with their section and filing link, neighbours, and figures with their source are read back; every SEC request carries the contact string (the SEC is an `httpx.MockTransport`); a second run downloads and embeds nothing; a changed embedding model rebuilds the index; a failing company does not stop the others, and a company that fails half way is rolled back.

### Scenario 2: U1 to U2, the tools on a library

- **Description**: the four tools read the sample library, and the answer check trusts only what they return. Figures that reports state on different bases (a stock split, a restatement, two concepts) are kept apart, following change request UC-3.
- **Tests**: `tests/integration/test_evidence.py` (3) and `test_figure_comparability.py` (11).
- **Expected results**: the tools record what the agent saw; an answer built from that evidence passes the check, and a changed number or quote is removed; values before and after a stock split, and a restated revenue, are not compared across reports under the approved rule; net sales are not shown as total revenues.

### Scenario 3: U2 to U3, the question service

- **Description**: the real service with the real agent loop, the four real tools, the real answer check, and the real run log; only the model is scripted. The tests cover change requests UC-6 (order of steps, corrected labels, honest gaps) and UC-7 (budget of tool calls, corrected evidence IDs, the table guard, stop after refused repeats).
- **Tests**: `tests/integration/test_question_service.py` (36, IT-1 to IT-34), `test_question_service_uc6.py` (9, IT-35 to IT-43), `test_question_service_uc7.py` (16, IT-44 to IT-53).
- **Expected results**: each answer either passes the answer check with its evidence, or the service gives the reason it could not answer.

### Scenario 4: U3 to U4, the backend over HTTP

- **Description**: the FastAPI app built by `build_runtime` on the sample library, called over HTTP.
- **Tests**: `tests/integration/test_api.py` (18; IT-A-01 to 05 and 30 to 33), `test_api_evidence.py` (16; IT-A-20 to 29), `test_api_questions.py` (24; IT-A-06 to 19).
- **Expected results**: health, companies, reports, sources, document pages, and questions answer as the design says; no answer holds a secret, a file path, a CORS header, or a documentation address; nothing writes to the library.

### Scenario 5: U4 runtime to evaluation

- **Description**: the evaluation runner on the sample library, with the runtime built as the backend builds it.
- **Test**: `tests/integration/test_evaluation_runner.py` (19; IT-E-01 to 03).
- **Expected results**: the fixture questions are answered and checked against the stored passages; an error is kept and the run goes on; a question that the library does not hold, or a follow-up without its parent, is not sent; the run stops sending when its budget is used up.

### Scenario 6: page to backend

- **Description**: the real Streamlit page (`ui/app.py`) under `AppTest`, with a client that sends its requests to the real backend app in the same process.
- **Tests**: `tests/ui/` (138; PT-01 to PT-59). See `e2e-test-instructions.md`.

### Scenario 7: the whole chain on the real library

- **Description**: the question service of U3 (AT-1 to AT-9) and the backend of U4 (AT-U4-01 to 06) on a read-only copy of the library that `reporttrace-ingest` built on this laptop, with the local embedding model. The U4 tests read every expectation from the stores of the copy and name no company, year, or number.
- **Tests**: `tests/acceptance/test_real_library.py` (19) and `test_u4_real_library.py` (6).

## Run Integration Tests

```bash
uv run pytest tests/integration --no-cov
uv run pytest tests/acceptance --no-cov
uv run pytest tests/ui --no-cov
```

## Results of 2026-12-16

| Folder | Tests | Passed | Failed | Time |
| --- | --- | --- | --- | --- |
| `tests/integration` | 163 | 163 | 0 | 14 s |
| `tests/acceptance` | 25 | 25 | 0 | 9 s |
| `tests/ui` | 138 | 138 | 0 | 69 s |

The acceptance run used `data/live-check` (3 companies, 7 reports); the library was copied and not changed.

## What These Tests Do Not Show

- **The real chat model**: every test uses the scripted model. Whether the real model chooses good tool calls, and how long it takes, is shown only by the live check and the evaluation run, which need a paid API call (see `performance-test-instructions.md`).
- **A browser**: `AppTest` has no browser. The frame of the document viewer, the layout, and clicks while a script runs were checked once in headless Edge during Code Generation; the checks by a person (MV-1 to MV-8) are still to be done.

## Cleanup

Nothing to clean up: every library and copy lives in a temporary folder that pytest removes.
