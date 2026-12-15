# Code Summary: U1 Report library

Owner: Zheng Kang. Generated on 2026-12-14 following `aidlc-docs/construction/plans/u1-report-library-code-generation-plan.md` and the Functional Design in `aidlc-docs/construction/u1-report-library/functional-design/`.

## Files

| Path | Content | Rules |
| --- | --- | --- |
| `src/reporttrace/storage/database.py` | Schema (7 tables), `open_library(path, read_only=...)` (read-only URI, `check_same_thread=False`), `LibraryNotFoundError` | BR-U1-24, BR-U1-25 |
| `src/reporttrace/storage/companies.py` | `CompanyStore`: companies, fiscal years with labels, filing by year or accession | FR-1.7 |
| `src/reporttrace/storage/passages.py` | `PassageStore`: `get`, `neighbours`, `list_sections`, `list_section_titles`, `list_section` | FR-7.3, BR-U1-30 |
| `src/reporttrace/storage/figures.py` | `FigureStore`: `find`, `get`, `list_line_items`, `line_item_labels` | BR-U1-21 |
| `src/reporttrace/storage/library_info.py` | `LibraryInfoStore`: `embedding_model`, `matches_embedding_model` | D10, NFR-7.4 |
| `src/reporttrace/storage/vectors.py` | `PassageIndex` (`search`, `count`), `IndexWriter` (`replace_filing`, `retain_years`, `reset`); Chroma telemetry off | FR-1.5, NFR-2.1, BR-U1-27 to BR-U1-29, BR-U1-31 |
| `src/reporttrace/storage/writers.py` | `LibraryWriter` (only module that writes SQLite) | FR-1.10, BR-U1-26 |
| `src/reporttrace/ingestion/edgar.py` | `EdgarClient` (User-Agent, 10 requests per second, retries, cache in `data/raw/`), `EdgarError` | BR-U1-1 to BR-U1-6 |
| `src/reporttrace/ingestion/parser.py` | `TenKParser`, `ParsedSection`, item and note recognition, `section_code`, summary helpers | BR-U1-9 to BR-U1-14 |
| `src/reporttrace/ingestion/splitter.py` | `PassageSplitter`, `evidence_id` | BR-U1-15, BR-U1-16 |
| `src/reporttrace/ingestion/line_items.json` | The 13 fixed line items with their us-gaap concepts | FR-1.8 |
| `src/reporttrace/ingestion/figures.py` | `load_line_item_map`, `FigureMapper`, `figure_id`, `fiscal_years_from_facts` | BR-U1-7, BR-U1-17 to BR-U1-23 |
| `src/reporttrace/ingestion/pipeline.py` | `IngestionService`, `CompanyReport`, `IngestionReport` (text and JSON summary), `fiscal_year_label` | FR-1.9, D7, BR-U1-8, BR-U1-28 |
| `src/reporttrace/ingestion/cli.py` | `reporttrace-ingest` (`main`, `run`, `parse_args`) | BR-U1-32 to BR-U1-34 |
| `tests/fakes/fake_index.py` | `FakePassageIndex` (`with_sample_passages()`, word-overlap search) | for U2 to U4 |
| `tests/fakes/library.py` | `build_sample_library(tmp_path)`, `ingest_sample`, `sample_routes` | for U1 to U4 |
| `tests/unit/storage/`, `tests/unit/ingestion/`, `tests/integration/test_ingestion.py` | 89 U1 tests | |

## Interface Changes Against `component-methods.md` (for U2 to U4)

| Change | Reason |
| --- | --- |
| `EdgarClient.list_annual_reports(company: Company, count)` instead of `(cik, count)`; `download_company_facts(cik, ticker)`; added `get_company(ticker)` and `company_name(company)` | A `Filing` needs the ticker, and the cache folder is per ticker |
| `ParsedSection` has `title` | Functional Design Question 1 |
| `CompanyReport` has `missing_items`, `passages`, `figures`, `embedded`; `IngestionReport` has `embedding_model` | Summary of FR-1.9 |
| `IngestionService(..., line_items=None, stored_embedding_model=None)` | Writes the line-item list; detects a changed embedding model (D10) |
| Added: `PassageStore.list_section_titles`, `CompanyStore.get_filing_by_accession`, `FigureStore.line_item_labels`, `LibraryInfoStore.matches_embedding_model`, `PassageIndex.count`, `IndexWriter.retain_years`/`reset`, `LibraryWriter.replace_sections`/`replace_line_items`/`delete_company`/`set_info`/`commit`/`rollback` | domain-entities.md Section 6 |

**Notes for U2 (`lookup_figures`):** `FigureStore.find(ticker, line_item, source_fiscal_years)` returns every stored value, ordered by fiscal year and then by the report that filed it. Apply FR-6.3 and D1 on that list. Section labels are short (`"Item 7"`, `"Item 8, Note 2"`); show titles with `list_section_titles`.

## Checks Run (2026-12-14, Windows 11, Python 3.12.16)

- `uv run ruff check .`, `uv run ruff format --check .`: passed
- `uv run mypy src`: passed (strict)
- `uv run pytest`: 125 passed (36 U0, 89 U1); coverage 99% to 100% for `storage` and `ingestion` (98% overall)
- `uv run reporttrace-ingest --help`: works

## Demo Library Build (2026-12-14, FR-1.2, FR-1.9)

Built with `uv run reporttrace-ingest` (ten demo companies, three most recent 10-K filings each) after the Cornell API check passed. Embedding model: `openai.text-embedding-3-large` through the Cornell API. No company failed, so no company was replaced (FR-1.2).

| Ticker | Reports | Passages | Figures | Notes per report | Text under Other |
| --- | --- | --- | --- | --- | --- |
| AAPL | FY2024 to FY2026 | 579 | 114 | 13, 13, 14 | 4% |
| MSFT | FY2024 to FY2026 | 882 | 111 | 19, 18, 18 | 2% |
| NVDA | FY2024 to FY2026 | 894 | 114 | 17, 17, 17 (in Item 15) | 3% |
| AMZN | FY2023 to FY2025 | 744 | 93 | 10, 10, 10 | 2% |
| WMT | FY2024 to FY2026 | 976 | 87 | 14, 13, 12 | 4% |
| COST | FY2024 to FY2026 | 561 | 95 | 11, 11, 11 | 4% |
| KO | FY2023 to FY2025 | 1,586 | 93 | 21, 21, 21 | 1% |
| NKE | FY2024 to FY2026 | 984 | 90 | 19, 19, 19 | 2% |
| TSLA | FY2023 to FY2025 | 1,037 | 108 | 19, 18, 17 | 2% |
| PFE | FY2023 to FY2025 | 1,643 | 90 | 16, 17, 16 | 6% |

All 23 standard items were recognised in every one of the 30 reports. The fiscal years are each company's own (for example NVDA FY2025 ended Jan 26, 2025; WMT FY2026 ended Jan 31, 2026).

**Review findings.**
- The first build found no notes for NVDA: its Item 8 only refers to Item 15, where the statements and 17 notes are. BR-U1-12 was extended to Item 15 (with an end marker at the exhibit index), a test was added, and the library was rebuilt. On the rebuild only NVDA was embedded again; the nine other companies embedded 0 passages (NFR-2.1 confirmed on real data).
- Spot checks against the published statements: AAPL FY2024 revenue 391,035 million; MSFT FY2024 revenue 245,122 million; NVDA FY2025 net income 72,880 million; WMT FY2025 revenue 674,538 million; KO FY2024 diluted EPS 2.46. All match.
- Missing line items (the company does not file that concept, so they are true absences, not parser errors): gross profit for AMZN, WMT, COST, PFE; total liabilities for AMZN, WMT, KO, NKE; R&D for AMZN, WMT, COST, KO, NKE; operating income for NKE and PFE. The agent can compute gross profit with `calculate` (U2) where revenue and cost of revenue exist. If the team wants these, add company-specific concepts in `line_items.json` and run the ingestion again.

The full summary is in `data/logs/ingestion_summary.json` (ignored by Git; each member builds their own library).

## Known Limits

- A failed company is rolled back in SQLite, but vectors already written to Chroma for it stay. The next run compares IDs and texts and fixes the index without embedding unchanged filings again.
- Downloaded files are never refreshed. Delete `data/raw/{ticker}/submissions.json` to see newer filings of a company.
