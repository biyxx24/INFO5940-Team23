# Build and Test Summary

Build and Test of ReportTrace (U0 to U4), carried out on 2026-12-16 on Windows 11 at the instruction of Xihe Xu, after U4 Code Generation was approved. No paid API call, no real model call, no SEC download, no ingestion, and no new embeddings were made; `data/`, `.env`, and the dependencies were not changed; nothing was committed or pushed.

## Build Status

- **Build tool**: `uv` 0.13.15 with Python 3.12.10; build backend `uv_build`.
- **Build status**: Success.
- **Lock**: `uv lock --check` resolved 141 packages; `uv sync --locked` changed nothing.
- **Build artifacts**: `reporttrace-0.1.0-py3-none-any.whl` (87 files) and `reporttrace-0.1.0.tar.gz`, built offline in under one second; neither holds `.env`, data, a database, or a test. The three commands `reporttrace`, `reporttrace-ingest`, and `reporttrace-eval` start and print their usage.
- **Code checks**: `ruff check .` passed; `ruff format --check .` 173 files formatted; `mypy src` (strict) no issues in 72 files.

## Test Execution Summary

| Kind | Folder | Tests | Passed | Failed | Skipped |
| --- | --- | --- | --- | --- | --- |
| Unit | `tests/unit` | 1,526 | 1,526 | 0 | 0 |
| Integration | `tests/integration` | 163 | 163 | 0 | 0 |
| Acceptance on the real library | `tests/acceptance` | 25 | 25 | 0 | 0 |
| Page (end to end, offline) | `tests/ui` | 138 | 138 | 0 | 0 |
| **Whole suite** | `tests` | **1,852** | **1,852** | **0** | **0** |

The whole suite ran in 153 seconds with coverage. Each folder was also run alone, with the same results.

### Coverage (NFR-6.7: at least 80% for tools, agent, storage, ingestion)

| Package | Coverage |
| --- | --- |
| `tools` | 99% |
| `agent` | 99% |
| `storage` | 100% |
| `ingestion` | 99% |
| `api` | 99% |
| `evaluation` | 100% |
| Whole package (7,319 statements; the Streamlit page is omitted by design) | 99% |

### Performance

- **Speed target** (median at most 30 seconds for one year, 60 seconds for a comparison): **not measured**. It needs the real chat model and the team question set.
- **Offline, without model time**: a question with the real tools and the real answer check took a median of 0.2 seconds; every backend request took a few milliseconds (median 3 to 8 ms). See `performance-test-instructions.md`.

### Security

- **Status**: Pass for every check that can run offline: binding to `127.0.0.1` only, no CORS, the key held as `SecretStr` and never returned or passed to the page, no `eval`, `exec`, or `compile`, parameterized SQL, read-only library, `.env` ignored by Git, LangSmith and usage reporting off.
- **Not done**: a dependency vulnerability scan (needs the network and a new tool), and prompt injection against the real model.
- **Observation**: `.env.example` (U0) carries non-secret default values for nine variables; NFR-3.2 says "no values". Not changed.

### End to End

- **Page tests**: 138 passed under `AppTest`, with the real backend and the scripted model.
- **In a browser**: an offline run in headless Edge, done once by the AI during Code Generation.
- **Manual checks by a person (MV-1 to MV-8)**: none done yet.

## Generated Files

| File | Content |
| --- | --- |
| `build-instructions.md` | Prerequisites, build steps, results, troubleshooting |
| `unit-test-instructions.md` | Unit tests, code checks, coverage |
| `integration-test-instructions.md` | Seven scenarios across the units, from ingestion to the page |
| `performance-test-instructions.md` | The speed target, the paid evaluation run, offline numbers |
| `security-test-instructions.md` | NFR-3 and NFR-4 checks |
| `e2e-test-instructions.md` | Page tests, the offline browser run, MV-1 to MV-8 |
| `build-and-test-summary.md` | This summary |

## Overall Status

- **Build**: Success.
- **All automated tests**: Pass (1,852 of 1,852).
- **Ready for Operations**: the code builds and passes every automated test offline. Operations is a placeholder stage in AI-DLC.
- **Approval**: Xihe Xu approved the Build and Test results on 2026-12-16T07:07:20Z ("Approve & Continue"). This is not an approval by the other members; the items below stay open.

## What Is Still Open

| Item | Needs |
| --- | --- |
| Speed target and the metrics of the project | The team question set (`evaluation/questions.json`, at least 30 questions with authors and checkers) and a paid evaluation run (at most 12 model requests per question) |
| Short real-model check of the page | Budget approval of Xihe Xu (at most 36 requests) |
| MV-1 to MV-8 | A person, on Windows and macOS, in Chrome, Edge, and Safari |
| Dependency vulnerability scan | The approval of the team for a scan tool |
| Approvals of other members | Still open: G2 (U2 after UC-3, Chengcheng Chen), G3 (UC-4, the other owners of U0), G4 (RC-3, the team), G5 (the owner of U4, Jiayi Luo and the team), G6 (RC-4, the team). This stage records none of them |
