# Security Test Instructions

## Scope

ReportTrace runs on one laptop with no login: the backend and the page bind to `127.0.0.1`, and the only outside services are the model API and, while the library is built, the SEC. The requirements are NFR-3 (security) and NFR-4 (privacy). The AI-DLC Security Baseline extension is switched off (`aidlc-state.md`), so its rules are not applied; the checks below are those of `requirements.md`.

## Automated Checks (part of `uv run pytest`)

| Requirement | What is checked | Where |
| --- | --- | --- |
| NFR-3.1 | `BACKEND_HOST` must be `127.0.0.1` or `localhost`; no answer carries a CORS header; the backend serves no documentation address | `tests/unit/test_settings.py`, `tests/integration/test_api.py` (IT-A-31 and others) |
| NFR-3.2 | The key is a `SecretStr`; no answer holds a secret or a file path; the page process gets the backend address and no secret; a secret inside a problem text is not printed; the run log is scrubbed of the configured secrets | `tests/integration/test_api.py` (IT-A-03), `tests/unit/test_launcher.py` (UT-L-02, UT-L-06), `tests/unit/agent/test_run_log.py` |
| NFR-3.3 | The question has 1 to 1,000 characters, the ticker and years exist, evidence IDs match their pattern | `tests/unit/api/test_schemas.py`, `test_errors.py`, `tests/integration/test_api_questions.py` |
| NFR-3.4 | A tool refuses a year that is not selected | `tests/unit/tools/` |
| NFR-3.5 | The system prompt says that report text and questions are data, not instructions | `tests/unit/agent/test_prompts.py` (the prompt is the approved text) |
| NFR-3.6, NFR-3.7 | No code is run from text and U4 writes no SQL; the library opens read-only and cannot be written | `tests/unit/api/test_static.py` (UT-A-62), `tests/unit/storage/test_stores.py`, `tests/unit/test_runtime.py` (UT-A-56) |
| U4 page | Markup is built from escaped text only; the page imports only its own modules and the API schemas; the document page has a strict content policy and no script | `tests/unit/ui/test_ui_static.py`, `tests/unit/api/`, `tests/integration/test_api_evidence.py` |

All of them passed on 2026-12-16 (1,852 tests in the whole suite, 0 failed).

## Manual Checks of 2026-12-16

Run from the repository root; each should print nothing or what is stated.

```bash
grep -rnE "(^|[^.a-zA-Z_])(eval|exec|compile)\(" src/reporttrace --include=*.py
grep -rn "CORSMiddleware\|0\.0\.0\.0" src/reporttrace --include=*.py
git check-ignore -v .env
git ls-files uv.lock .env.example
```

| Check | Result |
| --- | --- |
| `eval`, `exec`, `compile` as built-ins in `src/` (NFR-3.6) | None; only `re.compile` |
| SQL with parameters only (NFR-3.7) | One f-string in `storage/writers.py` (U1) inserts a table name taken from a fixed tuple of four names; every value is a `?` parameter. Safe |
| SQLite read-only in the backend (NFR-3.7) | `runtime.py`, `evaluation/cli.py`, and `agent/live_check.py` open the library with `read_only=True` (`?mode=ro`) |
| Binding and CORS (NFR-3.1) | No `0.0.0.0`; no `CORSMiddleware`; `docs_url`, `redoc_url`, and `openapi_url` are `None` |
| `.env` ignored by Git (NFR-3.2) | Yes (`.gitignore` line 1); no `.env`, database, or index file is tracked |
| `.env.example` (NFR-3.2) | `OPENAI_API_KEY` and `SEC_USER_AGENT` have no value. The nine other variables carry their non-secret defaults (for example the model name and the ports). The wording of NFR-3.2 says "no values"; the file belongs to U0 and was not changed |
| Key-shaped strings in the repository | One: the placeholder `TEST_KEY` of the U0 test fixtures in `tests/conftest.py` (`sk-test-not-a-real-key-…`). No real key |
| `uv.lock` committed (NFR-3.8) | Yes |
| LangSmith off (NFR-4.2) | `agent/models.py` sets `LANGSMITH_TRACING` and `LANGCHAIN_TRACING_V2` to `false` |
| Usage reporting off (NFR-4.2) | The launcher starts Streamlit with `browser.gatherUsageStats false`; Chroma is opened with `anonymized_telemetry=False` |
| Hosts reached by the page (NFR-4.3) | In the offline run in headless Edge during Code Generation, the page requested only `127.0.0.1` (the backend and the page ports) |
| Built packages | The wheel and the source archive hold no `.env`, no data, no database, and no tests |

## Not Done

- **Dependency vulnerability scan** (for example `pip-audit`): not run. It needs the network and a tool that is not an approved dependency. The versions are pinned in `uv.lock`; a member can run a scan with the approval of the team.
- **Prompt injection with the real model** (NFR-3.5): the prompt holds the rule, and the answer check accepts only evidence from the tools, but how the real model behaves with a hostile passage was not tried (it needs a paid call).
