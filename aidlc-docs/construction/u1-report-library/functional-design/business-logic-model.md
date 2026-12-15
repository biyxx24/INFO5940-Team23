# Business Logic Model: U1 Report library

The rules referred to below are in `business-rules.md`.

## 1. The Ingestion Run

```text
uv run reporttrace-ingest --tickers AAPL MSFT --years 3
  |
  +-- load settings (missing variable -> message, exit 2)             (BR-U1-34)
  +-- open data/reporttrace.db for writing, create the schema
  +-- write the fixed line items
  +-- embedding model changed since last run? -> empty the index      (BR-U1-28)
  |
  +-- for each ticker:                                                (D7)
  |     +-- company   = edgar.get_company(ticker)                     (BR-U1-6)
  |     +-- filings   = edgar.list_annual_reports(company, years)     (BR-U1-5)
  |     +-- facts     = edgar.download_company_facts(company)
  |     +-- set each filing's fiscal year from the facts              (BR-U1-7)
  |     +-- delete the company's old rows; write company and filings
  |     +-- for each filing:
  |     |     html     = edgar.download_report(filing)                (BR-U1-3)
  |     |     sections = parser.parse(html)                           (BR-U1-9 to 14)
  |     |     passages = splitter.split(filing, sections)             (BR-U1-15, 16)
  |     |     write sections and passages; index_writer.replace_filing (BR-U1-27)
  |     +-- figures = mapper.map(facts, filings); write figures       (BR-U1-17 to 23)
  |     +-- commit; on any error: roll back, record the error, go on  (BR-U1-26)
  |
  +-- print and save the summary                                      (BR-U1-33)
  +-- exit 0 if every company succeeded, else 1
```

## 2. Parsing a 10-K Page

```text
html --> drop hidden/script/style --> lines (one per block, cells joined)
     --> find item headings; split into candidate sections
     --> per item keep the longest occurrence; the rest and the cover --> "Other"
     --> inside Item 8: split at note headings with increasing numbers
     --> list of ParsedSection(label, title, paragraphs) in page order
```

The table of contents of a real 10-K repeats each item heading in a short row; because the item itself holds far more text, rule BR-U1-11 keeps the item and moves the table of contents to "Other", where it stays searchable but rarely ranks high.

## 3. Mapping Figures

```text
for each line item in line_items.json:
  for each ingested report R:
     concept = first concept (company-specific first) with values where accn == R and form == 10-K
     keep full-year periods (duration) or instants (instant)
     fiscal year of each value = FY(R) - whole years between the period ends
     store Figure(id = TICKER-FIG-CODE-FY{year}-R{FY(R)})
  missing = reports whose own fiscal year has no value
```

Values filed by two reports (for example the FY2024 revenue in the FY2024 and FY2025 reports) are both stored. `lookup_figures` in U2 picks one according to FR-6.3 and D1.

## 4. Reading the Library (used by U2 to U4)

| Reader | Main reads |
| --- | --- |
| `CompanyStore` | companies, fiscal years with labels, a filing by year or by accession number |
| `PassageStore` | a passage by evidence ID, its neighbours, the sections (with titles) of a report, the passages of one section in order |
| `FigureStore` | every stored value of a line item filed by the given reports, a figure by ID, the line items |
| `PassageIndex` | search by meaning in one company and one fiscal year |
| `LibraryInfoStore` | the embedding model that built the index |

The backend opens the database read-only (`open_library(path, read_only=True)`) with `check_same_thread=False`, because FastAPI runs plain `def` endpoints in a thread pool and the connection is only read.

## 5. Test Support

| Helper | Used by | Behaviour |
| --- | --- | --- |
| `tests/fakes/fake_index.py` `FakePassageIndex` | U2 to U4 unit tests | In-memory passages; `search` ranks by shared words, filtered on ticker and fiscal year; `with_sample_passages()` parses the two sample pages |
| `tests/fakes/library.py` `build_sample_library(tmp_path)` | U1 to U4 integration tests | Runs the real ingestion on the sample report through `httpx.MockTransport` with fake embeddings, and returns the open stores and the index |

## 6. Traceability

| Requirement | Where it is met |
| --- | --- |
| FR-1.1 | BR-U1-2, BR-U1-5, BR-U1-32 |
| FR-1.2 | BR-U1-14, BR-U1-32 |
| FR-1.3 | BR-U1-1 |
| FR-1.4 | BR-U1-3 |
| FR-1.5 | BR-U1-10, BR-U1-15, BR-U1-16, entities Section 5 |
| FR-1.6 | BR-U1-9 to BR-U1-13 |
| FR-1.7 | BR-U1-7, BR-U1-8 |
| FR-1.8 | BR-U1-18 to BR-U1-22 |
| FR-1.9, D7 | BR-U1-23, BR-U1-26, BR-U1-33, BR-U1-34 |
| FR-1.10, NFR-3.7 | BR-U1-24, BR-U1-25 |
| FR-6.2, FR-6.3, D1 (storage side) | BR-U1-20, BR-U1-21 |
| FR-7.3 | BR-U1-30 |
| D10, NFR-7.4 | BR-U1-28 |
| NFR-2.1 | BR-U1-27 |
| NFR-4.2, NFR-4.3 | BR-U1-2, BR-U1-31 |
| US-7.1 AC5 | BR-U1-16 |
