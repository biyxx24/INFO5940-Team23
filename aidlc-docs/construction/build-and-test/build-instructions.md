# Build Instructions

ReportTrace is one Python package, `reporttrace`, in a `src/` layout. The five units (U0 to U4) are subpackages of it, so one install builds all of them. The commands are the same on Windows 11 and macOS (NFR-7.1); they were run on Windows 11 on 2026-12-16.

## Prerequisites

- **Build tool**: `uv` (run with 0.13.15). The build backend is `uv_build` (`pyproject.toml`).
- **Python**: 3.12 (run with 3.12.10). `uv` installs it when it is missing.
- **Dependencies**: fixed by `uv.lock` (141 packages resolved). `tech-env.md` lists what may and may not be used; no dependency was added in Construction after the lock was written.
- **Environment variables**: copied from `.env.example` into `.env`, which Git ignores (NFR-3.2):

| Variable | Needed for | Secret |
| --- | --- | --- |
| `OPENAI_API_KEY` | Questions and API embeddings | Yes |
| `SEC_USER_AGENT` | Building the library (SEC EDGAR) | Yes (contact string) |
| `OPENAI_BASE_URL` | The address of the model API | No, but the launcher keeps it from the page process, as it keeps the two secrets |
| `LLM_MODEL`, `EMBEDDING_MODEL`, `EMBEDDING_BACKEND`, `EMBEDDING_CHECK_CTX_LENGTH` | The model and the embedding fallback of NFR-7.3 | No |
| `DATA_DIR`, `BACKEND_HOST`, `BACKEND_PORT`, `PAGE_PORT` | Where the library is; the two local ports | No |

The tests need none of these: they never read `.env` and never use the network (NFR-6.9).

- **System**: Windows 11 or macOS; a browser for the page. The local library of 3 companies and 7 reports (`data/live-check`) takes 59 MB with its index.

## Build Steps

### 1. Install dependencies

```bash
uv sync --locked
```

`--locked` refuses to run when `uv.lock` does not match `pyproject.toml`, so every laptop gets the same versions (NFR-3.8). `uv lock --check` checks this without installing anything.

### 2. Configure the environment

Copy `.env.example` to `.env` and fill in `OPENAI_API_KEY` and `SEC_USER_AGENT`. Never commit `.env`, and never paste its values into an issue, a log, or a chat.

### 3. Build the report library (once, needs the network)

```bash
uv run reporttrace-ingest
```

It downloads the 10-K filings and the filed financial data from SEC EDGAR and writes the library and its index under `DATA_DIR`. With `EMBEDDING_BACKEND=api` (the default) the passages are embedded through the paid API, and each report only once (NFR-2.1); with `EMBEDDING_BACKEND=local` the local model is used. Apart from questions to the model, this is the only step that uses the network.

### 4. Build the package (optional)

```bash
uv build --out-dir <folder>
```

Not needed to run the product (`uv sync` installs it in editable form); it proves that the package can be built.

### 5. Verify the build

```bash
uv run reporttrace -h
uv run reporttrace-ingest --help
uv run reporttrace-eval --help
```

- **Expected output**: the usage of each command, exit code 0.
- **Build artifacts**: `.venv/` (the environment); with step 4, `reporttrace-0.1.0-py3-none-any.whl` and `reporttrace-0.1.0.tar.gz`.
- **Result of 2026-12-16** (all offline, `--offline`): `uv lock --check` resolved 141 packages; `uv sync --locked` checked 139 packages and changed nothing; `uv build` built both archives in under one second. The wheel holds 87 files: the seven subpackages (`agent`, `api`, `evaluation`, `ingestion`, `storage`, `tools`, `ui`), the top modules, and the three commands `reporttrace`, `reporttrace-ingest`, `reporttrace-eval`. Neither archive holds `.env`, `data/`, a database, or a test. The three commands printed their usage with exit code 0.

## Troubleshooting

### `uv sync --locked` fails

- **Cause**: `pyproject.toml` was changed without `uv lock`, or the lock is from another branch.
- **Solution**: do not change dependencies on your own (`tech-env.md`). Pull the branch again. A change of dependencies is agreed by the team first, and `pyproject.toml` and `uv.lock` are then committed together.

### A compiled file of the environment is blocked on Windows

- **Cause**: Windows Smart App Control can block unsigned compiled files in `.venv` (seen on one laptop on 2026-12-15, not since).
- **Solution**: do not switch Smart App Control off (it cannot be switched on again without reinstalling Windows). Run the tool as a module instead, for example `uv run python -m pytest`.

### `uv run reporttrace` exits with code 1 or 2

- **Code 1**: ReportTrace could not start: the settings in `.env` are missing or not valid, a port is in use, or the backend did not become ready. The command names the problem and the variables, never a value. Fix `.env`, stop the program that holds port 8000 or 8501, or set `BACKEND_PORT` and `PAGE_PORT` to free ports.
- **Code 2**: the backend or the page ended by itself while running; the launcher then stops the other one. Read the lines above the exit for the reason.
- **Code 0**: stopped with Ctrl+C, or `-h`.
