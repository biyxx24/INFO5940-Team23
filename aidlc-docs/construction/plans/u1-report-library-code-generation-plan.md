# Code Generation Plan: U1 Report library

This plan is the single source of truth for the Code Generation of U1 (owner: Zheng Kang). It follows `aidlc-docs/construction/u1-report-library/functional-design/`.

- **Workspace root:** `D:\Fall 2026\INFO5940\INFO5940-Team23`; modules under `src/reporttrace/storage/` and `src/reporttrace/ingestion/` (`unit-of-work.md` Section 5)
- **Stories:** US-7.1 AC5 (each passage stores the filing link on sec.gov); supporting requirement F1 (FR-1.1 to FR-1.10), D7, D10, NFR-2.1, NFR-3.7, NFR-4.3, NFR-7.4
- **Dependencies:** U0 (domain types, settings, `build_embeddings`, `embedding_model_name`, test fakes)
- **Used by:** U2 (`PassageStore`, `FigureStore`, `PassageIndex`, `FakePassageIndex`), U3, U4 (`CompanyStore`, `LibraryInfoStore`, `open_library`, `build_sample_library`)
- **Approval:** passed under the standing instruction of 2026-12-14T19:10:00Z (see `audit.md`)

## Steps

- [x] Step 1: Storage: `storage/__init__.py`, `database.py` (schema, `open_library`), `companies.py`, `passages.py`, `figures.py`, `library_info.py`, `vectors.py` (`PassageIndex`, `IndexWriter`), `writers.py` (`LibraryWriter`)
- [x] Step 2: Ingestion: `ingestion/__init__.py`, `edgar.py`, `parser.py`, `splitter.py`, `line_items.json`, `figures.py`, `pipeline.py`, `cli.py`
- [x] Step 3: Test support: `tests/fakes/fake_index.py` (`FakePassageIndex`), `tests/fakes/library.py` (`build_sample_library`)
- [x] Step 4: Unit tests: `tests/unit/storage/` (every store and writer) and `tests/unit/ingestion/` (EDGAR client with `httpx.MockTransport`, parser, splitter, figure mapper, CLI)
- [x] Step 5: Integration test `tests/integration/test_ingestion.py`: the whole ingestion on the sample report, read back through the stores (including US-7.1 AC5)
- [x] Step 6: Run `uv run ruff check .`, `uv run mypy src`, `uv run pytest`; coverage of `storage` and `ingestion` at least 80%
- [x] Step 7: Code summary in `aidlc-docs/construction/u1-report-library/code/code-summary.md`, including how to build the demo library
