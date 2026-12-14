"""Downloads from SEC EDGAR with httpx, cached in ``data/raw`` (FR-1.1, FR-1.3, FR-1.4)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from reporttrace.domain import Company, Filing

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}"
RETRY_STATUSES = {429, 500, 502, 503, 504}
RETRY_WAITS = (1.0, 2.0, 4.0)


class EdgarError(RuntimeError):
    """A download from EDGAR failed, or EDGAR does not have what was asked for."""


def filing_url(cik: str, accession_number: str, document: str) -> str:
    """Return the sec.gov address of a filing's main document."""
    return ARCHIVES_URL.format(
        cik=int(cik), accession=accession_number.replace("-", ""), document=document
    )


def fiscal_year_from_period_end(period_end: date) -> int:
    """The fallback fiscal year: a year ending in the first week of January belongs to the
    year before (52/53-week years), otherwise the year of the period end (BR-U1-7)."""
    if period_end.month == 1 and period_end.day <= 7:
        return period_end.year - 1
    return period_end.year


class EdgarClient:
    """Fetch the few public EDGAR files that the library needs, each at most once."""

    def __init__(
        self,
        http: httpx.Client,
        user_agent: str,
        raw_dir: Path,
        max_requests_per_second: float = 10.0,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = http
        self._headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}
        self._raw_dir = raw_dir
        self._interval = 1.0 / max_requests_per_second
        self._sleep = sleep
        self._clock = clock
        self._last_request: float | None = None
        self.requests_made = 0

    # --- low level -------------------------------------------------------------------

    def _wait_for_turn(self) -> None:
        if self._last_request is not None:
            wait = self._interval - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()

    def _get(self, url: str) -> bytes:
        for attempt in range(len(RETRY_WAITS) + 1):
            self._wait_for_turn()
            self.requests_made += 1
            try:
                response = self._http.get(url, headers=self._headers, timeout=60.0)
            except httpx.HTTPError as error:
                if attempt == len(RETRY_WAITS):
                    raise EdgarError(f"Could not download {url}: {error}") from error
                self._sleep(RETRY_WAITS[attempt])
                continue
            if response.status_code == httpx.codes.OK:
                return response.content
            if response.status_code in RETRY_STATUSES and attempt < len(RETRY_WAITS):
                self._sleep(RETRY_WAITS[attempt])
                continue
            raise EdgarError(f"EDGAR returned status {response.status_code} for {url}")
        raise EdgarError(f"Could not download {url}")  # pragma: no cover

    def _cached(self, path: Path, url: str) -> bytes:
        """Return the file from data/raw, downloading it only if it is not there (FR-1.4)."""
        if path.exists():
            return path.read_bytes()
        content = self._get(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return content

    def _json(self, path: Path, url: str) -> Any:
        try:
            return json.loads(self._cached(path, url))
        except json.JSONDecodeError as error:
            path.unlink(missing_ok=True)
            raise EdgarError(f"{url} did not return JSON") from error

    # --- public ----------------------------------------------------------------------

    def get_company(self, ticker: str) -> Company:
        """Return the company of a ticker, with its 10-digit CIK."""
        table = self._json(self._raw_dir / "company_tickers.json", TICKERS_URL)
        for entry in table.values():
            if str(entry.get("ticker", "")).upper() == ticker:
                cik = f"{int(entry['cik_str']):010d}"
                return Company(ticker=ticker, name=str(entry["title"]), cik=cik)
        raise EdgarError(f"Ticker {ticker} is not listed on EDGAR")

    def get_cik(self, ticker: str) -> str:
        """Return the 10-digit CIK of a ticker."""
        return self.get_company(ticker).cik

    def company_name(self, company: Company) -> str:
        """Return the company's name as written in its EDGAR submissions, if available."""
        submissions = self._submissions(company)
        return str(submissions.get("name") or company.name)

    def _submissions(self, company: Company) -> dict[str, Any]:
        path = self._raw_dir / company.ticker / "submissions.json"
        data: dict[str, Any] = self._json(path, SUBMISSIONS_URL.format(cik=company.cik))
        return data

    def list_annual_reports(self, company: Company, count: int) -> list[Filing]:
        """Return the ``count`` most recent 10-K filings, newest first (BR-U1-5).

        The fiscal year is provisional (from the period end); the pipeline sets the
        company's own fiscal year from the filed data (BR-U1-7).
        """
        recent = self._submissions(company).get("filings", {}).get("recent", {})
        filings: list[Filing] = []
        rows = zip(
            recent.get("form", []),
            recent.get("accessionNumber", []),
            recent.get("reportDate", []),
            recent.get("filingDate", []),
            recent.get("primaryDocument", []),
            strict=False,
        )
        for form, accession, report_date, filing_date, document in rows:
            if form != "10-K" or not report_date or not document:
                continue
            period_end = date.fromisoformat(report_date)
            filings.append(
                Filing(
                    accession_number=accession,
                    ticker=company.ticker,
                    fiscal_year=fiscal_year_from_period_end(period_end),
                    period_end=period_end,
                    filed_on=date.fromisoformat(filing_date),
                    filing_url=filing_url(company.cik, accession, document),
                )
            )
        filings.sort(key=lambda f: (f.period_end, f.filed_on), reverse=True)
        unique: list[Filing] = []
        for filing in filings:
            if all(f.period_end != filing.period_end for f in unique):
                unique.append(filing)
        if not unique:
            raise EdgarError(f"EDGAR lists no 10-K filing for {company.ticker}")
        return unique[:count]

    def download_report(self, filing: Filing) -> Path:
        """Return the cached 10-K web page; download it only if it is not in data/raw (FR-1.4)."""
        name = filing.filing_url.rsplit("/", 1)[-1]
        path = self._raw_dir / filing.ticker / f"{filing.accession_number}_{name}"
        self._cached(path, filing.filing_url)
        return path

    def download_company_facts(self, cik: str, ticker: str) -> Path:
        """Return the cached companyfacts file of a company."""
        path = self._raw_dir / ticker / "companyfacts.json"
        self._cached(path, COMPANY_FACTS_URL.format(cik=cik))
        return path
