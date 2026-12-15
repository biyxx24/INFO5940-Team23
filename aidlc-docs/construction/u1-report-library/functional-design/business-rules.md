# Business Rules: U1 Report library

## 1. Downloads (`ingestion/edgar.py`)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U1-1 | Every request sends `User-Agent: {SEC_USER_AGENT}`. Requests are spaced at least `1 / max_requests_per_second` seconds apart (default 10 per second) | FR-1.3 |
| BR-U1-2 | Addresses: `https://www.sec.gov/files/company_tickers.json`, `https://data.sec.gov/submissions/CIK{cik}.json`, `https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json`, and the report page `https://www.sec.gov/Archives/edgar/data/{cik without zeros}/{accession without dashes}/{primary document}`. No other service is called | FR-1.1, NFR-4.3 |
| BR-U1-3 | Every downloaded file is saved in `data/raw/{ticker}/` (the ticker list in `data/raw/`) and read from there on later runs, without a request | FR-1.4 |
| BR-U1-4 | Status 429 or 5xx is retried up to 3 times with waits of 1, 2, and 4 seconds. Any other error status, or a failure after the retries, raises `EdgarError` naming the address | D7 |
| BR-U1-5 | The annual reports are the most recent `N` filings whose form is exactly `10-K` (amendments `10-K/A` are skipped) | FR-1.1 |
| BR-U1-6 | A ticker that is not in `company_tickers.json` raises `EdgarError("Ticker XYZ is not listed on EDGAR")` | D7 |

## 2. Fiscal Years (Question 8, A)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U1-7 | The fiscal year of a report is the most common `fy` of the companyfacts values with that report's accession number and `form = 10-K`. Without such values: the year of the period end, minus one if the period ends between January 1 and January 7 | FR-1.7 |
| BR-U1-8 | The label is `FY{year} (ended {Mon} {day}, {year of period end})`, for example `FY2025 (ended Jan 31, 2025)` | FR-1.7, FR-2.2 |

## 3. Parsing (`ingestion/parser.py`)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U1-9 | The page is read with BeautifulSoup and lxml. Hidden content (`display:none`, `ix:header`), scripts, and styles are dropped. Each block element (`div`, `p`, `tr`, `li`, `h1` to `h6`, `br`) ends a line; table cells in one row are joined with a space. White space, including non-breaking spaces, is collapsed. Empty lines and lines that are only a page number are dropped | FR-1.6 |
| BR-U1-10 | An item heading is a line of at most 200 characters that starts with `Item` (any case), an item number from the standard 10-K list (1, 1A, 1B, 1C, 2, 3, 4, 5, 6, 7, 7A, 8, 9, 9A, 9B, 9C, 10 to 16), and then the end of the line, a separator, or a letter. The section code is `ITEM` + the number; the evidence ID is `{TICKER}-FY{year}-{code}-{position:04d}` | FR-1.5, FR-1.6 |
| BR-U1-11 | Item headings are grouped into runs in which the item numbers go strictly forward (the table of contents is one run, the body another). Runs are taken in order of how much text they hold, and each item comes from the first run that has it. The text under unused headings (the table of contents) and before the first item is "Other". A heading that repeats the item just before it ("Item 7 (continued)") continues that item. *Changed during Code Generation from "the longest occurrence": that rule let the last table-of-contents entry take the text between the table and Item 1* | FR-1.6 |
| BR-U1-12 | Inside Item 8, and inside Item 15 for companies that put their financial statements there (NVIDIA), a line of at most 150 characters that starts with `Note N` (any case), followed by a separator (`.`, `:`, `-`, en dash, em dash) or a capital letter, starts note N if N is greater than the last note found. The label is `Item 8, Note N` or `Item 15, Note N`; the section code `I8N{N}` or `I15N{N}`. Text before the first note stays in the item. After the last note, a line starting with "Schedule II", "Exhibit Index", "Index to Exhibits", "Exhibits", or "Signatures" ends the notes, and the rest goes back to the item. *Item 15 added after the first real build: NVIDIA's Item 8 only refers to Item 15, so no note was found* | FR-1.6, Question 4 |
| BR-U1-13 | Headings are not stored as paragraphs of their own section; the next paragraphs are | |
| BR-U1-14 | A report is "parsed" when at least Items 1, 1A, 7, and 8 are recognised. Otherwise the summary lists the missing items so that the team can replace the company (FR-1.2) | FR-1.2, FR-1.9 |

## 4. Passages (`ingestion/splitter.py`, Question 2, A)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U1-15 | Paragraphs of one section are joined with a blank line in order, until adding the next would make the passage longer than 1,500 characters. A paragraph longer than 1,500 characters is split at sentence ends (`. `, `? `, `! `); a sentence longer than 1,500 characters is cut at a space. Passages never cross sections | FR-1.5 |
| BR-U1-16 | Positions start at 0 in each section and follow the order of the page. Each passage carries the filing's sec.gov link | FR-1.5, US-7.1 AC5 |

## 5. Figures (`ingestion/figures.py`, Questions 5 to 7)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U1-17 | Figure ID: `{TICKER}-FIG-{code}-FY{fiscal year}-R{fiscal year of the report that filed it}` | Note 5 |
| BR-U1-18 | For each report and line item, the concepts are tried in order (company-specific first); the first concept with any value in the line item's unit, reported in that report (`accn` matches, `form = 10-K`), is used | FR-1.8 |
| BR-U1-19 | `duration` items keep only periods of 330 to 400 days; `instant` items keep only values without a start date. Within one report, one value per fiscal year (the first) | FR-1.8 |
| BR-U1-20 | The fiscal year of a value is the report's fiscal year minus `round((report period end - value period end) / 365.25 days)` | FR-6.2 |
| BR-U1-21 | Every value is stored once for each report that filed it; U1 never chooses between them (`lookup_figures` in U2 applies FR-6.3 and D1) | FR-6.3, D1 |
| BR-U1-22 | `filed_label` is the concept's label in companyfacts; `value` is the exact `Decimal` of the filed number; `unit` is the companyfacts unit (`USD`, `USD/shares`) | FR-1.8 |
| BR-U1-23 | A line item is missing for a report when no value for the report's own fiscal year was found in it; the summary lists `key: FY…` | FR-1.9 |

## 6. Storage and the Index (`storage/`)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U1-24 | Only `storage/writers.py` writes, and only the ingestion script imports it. The backend opens the file with `mode=ro` | FR-1.10, NFR-3.7 |
| BR-U1-25 | Every SQL statement uses `?` parameters | NFR-3.7 |
| BR-U1-26 | Each company is written in one transaction: on an error the company's changes are rolled back and the run continues | D7 |
| BR-U1-27 | A filing is embedded only if the stored IDs and texts for it differ from the new passages; otherwise 0 passages are embedded. Old vectors of the filing are deleted before new ones are added | NFR-2.1 |
| BR-U1-28 | `library_info.embedding_model` holds `embedding_model_name(settings)`. If it differs from the configured model at the start of a run, the index is emptied and rebuilt | D10, NFR-7.4 |
| BR-U1-29 | `PassageIndex.search` always filters on `ticker` and `fiscal_year` | `tech-env.md` |
| BR-U1-30 | `PassageStore.neighbours` returns the passages at `position - 1` and `position + 1` in the same section, or `None` at the ends | FR-7.3 |
| BR-U1-31 | Chroma telemetry is switched off (`anonymized_telemetry=False`) | NFR-4.2 |

## 7. The Run (`ingestion/cli.py`, Questions 9 and 10)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U1-32 | `--tickers` defaults to AAPL MSFT NVDA AMZN WMT COST KO NKE TSLA PFE, `--years` to 3 (1 to 10). Tickers are upper-cased and checked against `TICKER_PATTERN` | FR-1.1, FR-1.2 |
| BR-U1-33 | The summary per company: reports ingested (labels), sections recognised per report, share of text under "Other" per report, missing line items, counts, and the error. It is printed and saved to `data/logs/ingestion_summary.json` | FR-1.9 |
| BR-U1-34 | Exit code 0 when every company succeeded, otherwise 1. Missing settings give a clear message and exit code 2 | D7 |
