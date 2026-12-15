# Code Generation Plan: U0 Project foundation

This plan is the single source of truth for the Code Generation of U0. It follows the approved Functional Design in `aidlc-docs/construction/u0-project-foundation/functional-design/`.

- **Workspace root:** `D:\Fall 2026\INFO5940\INFO5940-Team23` (greenfield, one package in a `src/` layout, as fixed by `tech-env.md` and `unit-of-work.md` Section 5)
- **Stories:** U0 implements no acceptance criterion directly; it provides the NFRs that every unit shares (NFR-1.2, NFR-3.2, NFR-3.8, NFR-4.2, NFR-6.1, NFR-6.3, NFR-6.6, NFR-6.9, NFR-6.10, NFR-7.2, NFR-7.3, NFR-7.5)
- **Dependencies:** none. U1 to U4 use the domain types, the settings, `agent/models.py`, and the test fakes
- **Approval:** the plan was passed under the standing instruction of 2026-12-14T19:10:00Z (see `audit.md`)

## Steps

- [x] Step 1: Project setup: `pyproject.toml` (Python `>=3.12,<3.13`, the libraries of `tech-env.md`, the three entry points, ruff, mypy, pytest), `.env.example`, `.gitignore`, `uv.lock` (BR-U0-6, BR-U0-23, BR-U0-24)
- [x] Step 2: `src/reporttrace/__init__.py` and `src/reporttrace/domain.py`: every C1 type of `domain-entities.md`, the shared patterns, `Selection` validation
- [x] Step 3: `src/reporttrace/settings.py`: `Settings` and the cached `get_settings()` (BR-U0-1 to BR-U0-5)
- [x] Step 4: `src/reporttrace/agent/__init__.py` and `src/reporttrace/agent/models.py`: `build_chat_model`, `build_embeddings`, `embedding_model_name`, the local Chroma adapter, tracing switched off (BR-U0-7 to BR-U0-13)
- [x] Step 5: `src/reporttrace/api_check.py`: the Cornell API check (BR-U0-14 to BR-U0-22)
- [x] Step 6: Test fakes in `tests/fakes/`: `fake_model.py`, `embeddings.py`, `http.py`, `sample_report/` with `sample_10k.html` and `sample_companyfacts.json`, and path helpers (BR-U0-25 to BR-U0-29)
- [x] Step 7: Unit tests: `tests/unit/test_domain.py`, `tests/unit/test_settings.py`, `tests/unit/agent/test_models.py`, `tests/unit/test_fakes.py`, `tests/unit/test_api_check.py`
- [x] Step 8: Run `uv sync`, `uv run ruff check .`, `uv run mypy src`, `uv run pytest`
- [x] Step 9: Code summary in `aidlc-docs/construction/u0-project-foundation/code/code-summary.md`

## Change Request UC-1 (2026-12-15, Xihe Xu)

Requested during the members' review of U0 (cross-unit review, findings F1.1, F2.1, F2.2, F2.6; see `audit.md`). Only U0 changes; U1 is not changed.

- [x] Step 10: `domain-entities.md`: `Selection.fiscal_years` is `tuple[int, ...]`; `Figure` gains `concept: str | None = None`
- [x] Step 11: `src/reporttrace/domain.py`: the two changes; `Selection` converts the given years to a sorted tuple and uses the generated hash
- [x] Step 12: `tests/unit/test_domain.py`: the years are a tuple and cannot be changed; a list is still accepted; `Figure.concept` defaults to `None` and can be set
- [x] Step 13: Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run python -m pytest`
- [x] Step 14: Code summary: record the change and the checks
