# Unit Test Execution

Unit tests check one module at a time with test doubles: `FakeToolCallingModel` or the recording model instead of the chat model, `DeterministicFakeEmbedding` or the local embedding model, `httpx.MockTransport` instead of the SEC, and a small library written in `tmp_path` by each test (NFR-6.9). They never read `.env` and never use the network.

## Run Unit Tests

### 1. Execute all unit tests

```bash
uv run pytest tests/unit --no-cov
```

`--no-cov` skips the coverage report for a quick run; the coverage of the project is measured on the whole suite (Section 3).

### 2. Review the results

- **Expected**: 1,526 tests pass, 0 fail, 0 skipped (run of 2026-12-16, 21 seconds).

| Folder or file | Unit | Tests |
| --- | --- | --- |
| `tests/unit/test_settings.py`, `test_domain.py`, `test_fakes.py`, `test_api_check.py` | U0 | 36 |
| `tests/unit/ingestion/`, `tests/unit/storage/` | U1 | 79 |
| `tests/unit/tools/` | U2 | 209 |
| `tests/unit/agent/` | U3 | 433 |
| `tests/unit/api/`, `test_runtime.py` | U4 backend | 331 |
| `tests/unit/ui/` | U4 page (state, client, static checks) | 257 |
| `tests/unit/test_launcher.py` | U4 launcher | 55 |
| `tests/unit/evaluation/` | U4 evaluation | 126 |

- **Property-based tests**: `hypothesis` covers the `calculate` tool and the answer check (NFR-6.8); they run with the unit tests.
- **Static checks**: `tests/unit/api/test_static.py` and `tests/unit/ui/test_ui_static.py` read the source of U4 and refuse a second agent, tool or system prompt, imports other than the approved ones, code run from text, SQL written in U4, company names in code, a value turned into a number in the page, and markup that is not escaped.

### 3. Code checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```

- **Expected**: "All checks passed!", "173 files already formatted", "Success: no issues found in 72 source files" (2026-12-16).

### 4. Coverage

```bash
uv run pytest
```

The whole suite prints the coverage of `src/reporttrace` (`--cov=reporttrace --cov-report=term-missing` in `pyproject.toml`; the Streamlit page `src/reporttrace/ui/` is omitted, NFR-6.7).

- **Target (NFR-6.7)**: at least 80% line coverage for `tools`, `agent`, `storage`, and `ingestion`.
- **Result of 2026-12-16**: 99% of 7,319 statements. By package: `tools` 99%, `agent` 99%, `storage` 100%, `ingestion` 99%, `api` 99%, `evaluation` 100%; the top modules 97%.

### 5. Fix failing tests

1. Read the name of the failing test: most U4 tests carry their test ID (for example `test_ut_a_59_...` or `test_pt_31_...`), and the ID leads to the rule in the design of its unit.
2. Run that test alone with `-x -q` and read the assertion.
3. Decide whether the fault is in the code of the unit that the test belongs to or in another unit; a fault of another unit goes to its owner.
4. Fix the code, never the expectation, unless the expectation is wrong against the design; never delete or skip a test to pass.
5. Run the whole suite again.

A failure that appears only in the whole run and not in the single file can come from resources that tests keep open. On Windows, Chroma keeps one system with its files open for every index folder that a process opens; `tests/conftest.py` stops the systems of each test module after it ends, so that the whole run stays under the limit of open files.
