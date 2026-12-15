# Domain Entities: U1 Report library

U1 uses the U0 types `Company`, `FiscalYear`, `Filing`, `Passage`, and `Figure` unchanged. It adds `FIGURE_ID_PATTERN` to `reporttrace.domain`, and the ingestion and storage types below.

## 1. Identifiers

| Identifier | Pattern | Example | Rule |
| --- | --- | --- | --- |
| Evidence ID | `^[A-Z]{1,5}-FY\d{4}-[A-Z0-9]{4,8}-\d{4}$` (U0) | `AAPL-FY2025-I8N2-0001` | BR-U1-10 |
| Section code | `ITEM` + item number (`ITEM1`, `ITEM1A`, `ITEM7A`, `ITEM15`), `I8N` + note number (`I8N12`), or `OTHER` | `ITEM1A` | BR-U1-10 |
| Figure ID | `^[A-Z]{1,5}-FIG-[A-Z0-9]{2,12}-FY\d{4}-R\d{4}$` (`FIGURE_ID_PATTERN`) | `AAPL-FIG-REV-FY2024-R2025` | BR-U1-17 |

## 2. Section Labels (Question 1, A)

| Label | Title stored with it | When |
| --- | --- | --- |
| `Item 1`, `Item 1A`, ..., `Item 16` | The standard 10-K title of the item, for example "Risk Factors" | A recognised item heading |
| `Item 8` | "Financial Statements and Supplementary Data" | Item 8 text outside any note |
| `Item 8, Note N` | The note's own heading text, for example "Revenue" | A recognised note heading inside Item 8 |
| `Other` | "Text outside the items" | Cover page, table of contents, unrecognised text |

## 3. Ingestion Types (`reporttrace.ingestion`)

| Type | Fields | Notes |
| --- | --- | --- |
| `ParsedSection` | `label: str`, `title: str`, `paragraphs: list[str]` | `title` added to the C4 signature (Question 1) |
| `LineItem` | `key: str`, `code: str`, `label: str`, `kind: Literal["duration", "instant"]`, `unit: str`, `concepts: list[str]`, `company_concepts: dict[str, list[str]]` | One entry of `line_items.json` (Question 5) |
| `LineItemMap` | `items: list[LineItem]` | Loaded by `load_line_item_map()` |
| `FigureMapping` | `figures: list[Figure]`, `missing: dict[str, list[int]]` | `missing` maps a line-item key to the fiscal years of ingested reports that have no value for it |
| `CompanyReport` | as in C4: `ticker`, `reports_ingested`, `sections_recognised`, `other_text_share`, `missing_line_items`, `error`; added: `passages: int`, `figures: int`, `embedded: int` | One company in the summary (FR-1.9) |
| `IngestionReport` | `companies: list[CompanyReport]`, added: `embedding_model: str`; property `succeeded: bool` | The whole run |

## 4. Stored Tables (`data/reporttrace.db`)

```text
companies 1 --- * filings 1 --- * sections 1 --- * passages
companies 1 --- * figures (each figure names the filing that reported it by source_fiscal_year)
line_items (the fixed list), library_info (key-value: embedding_model, built_at)
```

| Table | Columns | Key |
| --- | --- | --- |
| `companies` | `ticker`, `name`, `cik` | `ticker` |
| `filings` | `accession_number`, `ticker`, `fiscal_year`, `label`, `period_end`, `filed_on`, `filing_url` | `accession_number`; unique (`ticker`, `fiscal_year`) |
| `sections` | `ticker`, `fiscal_year`, `section`, `title`, `position` | (`ticker`, `fiscal_year`, `section`) |
| `passages` | `evidence_id`, `ticker`, `fiscal_year`, `section`, `position`, `text`, `filing_url` | `evidence_id`; index (`ticker`, `fiscal_year`, `section`, `position`) |
| `figures` | `figure_id`, `ticker`, `line_item`, `filed_label`, `fiscal_year`, `period_start`, `period_end`, `value` (text, exact decimal), `unit`, `source_fiscal_year`, `filing_url` | `figure_id`; index (`ticker`, `line_item`) |
| `line_items` | `key`, `code`, `label`, `unit` | `key` |
| `library_info` | `key`, `value` | `key` |

Dates are stored as ISO text (`2025-09-27`). Values are stored as text so that `Decimal` round-trips exactly.

## 5. Vector Index (`data/chroma/`)

One collection, `passages` (cosine distance). The document is the passage text and the ID is the evidence ID. Metadata: `ticker`, `fiscal_year`, `section`, `evidence_id` (FR-1.5), plus `position` and `filing_url` so that a search result becomes a `Passage` without a database read.

## 6. Storage Interfaces Added to C3

| Method | Purpose |
| --- | --- |
| `PassageStore.list_section_titles(ticker, fiscal_year) -> list[tuple[str, str]]` | Sections with their titles, in document order (Question 1) |
| `CompanyStore.get_filing_by_accession(accession_number) -> Filing \| None` | Used by the figure card of U4 to link a figure to its filing |
| `FigureStore.line_item_labels() -> dict[str, str]` | Display labels of the fixed line items |
| `IndexWriter.reset() -> None` and `IndexWriter.replace_filing(...) -> int` | `replace_filing` returns how many passages were embedded (0 when unchanged) |
| `LibraryWriter.replace_sections(filing, sections)`, `replace_line_items(items)`, `delete_company(ticker)`, `commit()`, `rollback()` | Needed for rebuilds and per-company rollback |
