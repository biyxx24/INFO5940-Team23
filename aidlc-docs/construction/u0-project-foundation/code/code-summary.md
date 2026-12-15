# Code Summary: U0 Project foundation

Generated on 2026-12-14 following `aidlc-docs/construction/plans/u0-project-foundation-code-generation-plan.md`.

## Files

| Path | Content | Rules |
| --- | --- | --- |
| `pyproject.toml` | Python `>=3.12,<3.13`, the libraries of `tech-env.md`, entry points `reporttrace`, `reporttrace-ingest`, `reporttrace-eval`, ruff (line length 100), mypy (`strict`), pytest with coverage | BR-U0-24 |
| `uv.lock` | Exact versions (langchain 1.6.0, langchain-core 1.9.4, langchain-openai 1.8.10, langchain-chroma 1.2.0, chromadb 1.5.9) | NFR-3.8 |
| `.env.example`, `.gitignore` | Every setting with the Cornell base URL and model defaults; `.env` and `data/` ignored | BR-U0-6, BR-U0-23 |
| `src/reporttrace/domain.py` | Every C1 type; `TICKER_PATTERN`, `EVIDENCE_ID_PATTERN`, `FIGURE_ID_PATTERN` (defined by U1 Functional Design); `Selection` validation | domain-entities.md |
| `src/reporttrace/settings.py` | `Settings`, `load_settings()` (raises `SettingsError` naming each missing variable), cached `get_settings()`, path properties `library_path`, `chroma_dir`, `raw_dir`, `logs_dir` | BR-U0-1 to BR-U0-5 |
| `src/reporttrace/agent/models.py` | `build_chat_model`, `build_embeddings`, `build_api_embeddings`, `embedding_model_name`, `ChromaDefaultEmbeddings` | BR-U0-7 to BR-U0-13 |
| `src/reporttrace/api_check.py` | The Cornell API check | BR-U0-14 to BR-U0-22 |
| `tests/conftest.py` | `make_settings()` and the `settings` fixture (never read `.env`) | |
| `tests/fakes/fake_model.py`, `embeddings.py`, `http.py` | `FakeToolCallingModel`, `scripted_model()`, `make_fake_embeddings()`, `sec_mock_transport()` | BR-U0-25, BR-U0-26, BR-U0-29 |
| `tests/fakes/sample_report/` | Invented AAPL 10-K pages for FY2025 and FY2024, `sample_companyfacts.json`, `sample_submissions.json`, and path helpers | BR-U0-27, BR-U0-28 |
| `tests/unit/test_domain.py`, `test_settings.py`, `test_fakes.py`, `test_api_check.py`, `agent/test_models.py` | Unit tests | |

## Deviations from the Functional Design (additive)

- **A second sample page.** BR-U0-27 names one sample page (FY2025). A shorter FY2024 page was added, with upper-case headings and `NOTE 1:` style notes, so that U1 can test a second heading style and U2 to U4 can test comparisons of two years. A sample EDGAR submissions file was added for the same reason.
- **`load_settings()` and `SettingsError`.** Added so that BR-U0-2 gives one readable message that names every missing variable; `get_settings()` calls it.
- **`build_api_embeddings()`.** Added so that the API check can try `check_embedding_ctx_length=False` without changing the settings.

## Checks run (2026-12-14, Windows 11, Python 3.12.16 installed by uv)

- `uv sync`: passed
- `uv run ruff check .` and `uv run ruff format --check .`: passed
- `uv run mypy src`: passed (strict)
- `uv run pytest`: 36 passed

## The Cornell API check

Run on 2026-12-14 by Zheng Kang's laptop with `uv run python -m reporttrace.api_check`:

| Check | Result | Time |
| --- | --- | --- |
| 1a embeddings, API, configured settings (`openai.text-embedding-3-large`, `check_embedding_ctx_length=true`) | passed | 1.76 s |
| 2 tool calling (`openai.gpt-4o`) | passed | 0.78 s |
| 3 `create_agent` + `response_format` | passed | 2.22 s |

All checks passed, so no embedding fallback is needed: `EMBEDDING_BACKEND=api` and `EMBEDDING_CHECK_CTX_LENGTH=true` (the `.env.example` defaults). Structured output through the Cornell API works (`application-design.md` Section 8, note 1). The team still needs to review this result.

## Review

U0 is owned by all four members. The other three members still need to review this code (unit-of-work.md Section 3, item 6).

## Change UC-1 (2026-12-15, requested by Xihe Xu during the review)

Plan steps 10 to 14; see `domain-entities.md` Section 7 and `audit.md`.

| Path | Change |
| --- | --- |
| `src/reporttrace/domain.py` | `Selection.fiscal_years` is `tuple[int, ...]`; the given years are stored as a sorted tuple, and the hand-written `__hash__` is removed (the dataclass hash is used). `Figure` gains `concept: str \| None = None` as its last field |
| `tests/unit/test_domain.py` | Tuples in the existing tests; new tests: a list of years is converted, the years cannot be changed after the checks, `Figure.concept` is `None` by default and holds the filed concept |

U1 is not changed: it builds `Figure` with keyword arguments, so its figures have `concept = None` until U1 records the concept in its own change. No code in `src/` creates a `Selection` yet.

Checks run on Xihe Xu's laptop (Windows 11, Python 3.12.10). Smart App Control blocks two compiled files there, so two checks ran in a different way:

- `uv run ruff check .` and `uv run ruff format --check .`: passed
- `mypy src` (strict, project configuration): passed (21 files). The compiled mypy 2.4.1 of `.venv` is blocked, so the uncompiled mypy 2.4.1 was installed into a temporary folder outside the project and put first on `PYTHONPATH`. `tests/unit/test_domain.py` also passes strict mypy
- `uv run python -m pytest -p no:hypothesispytest`: 130 passed (126 before the change); `domain.py` coverage 100%. The hypothesis pytest plugin is switched off because its compiled extension is blocked; no test uses hypothesis
