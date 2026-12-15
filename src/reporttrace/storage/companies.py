"""Read access to companies, fiscal years, and filings."""

from __future__ import annotations

import sqlite3

from reporttrace.domain import Company, Filing, FiscalYear
from reporttrace.storage.database import to_date


def _filing(row: sqlite3.Row) -> Filing:
    return Filing(
        accession_number=row["accession_number"],
        ticker=row["ticker"],
        fiscal_year=row["fiscal_year"],
        period_end=to_date(row["period_end"]),
        filed_on=to_date(row["filed_on"]),
        filing_url=row["filing_url"],
    )


class CompanyStore:
    """Companies in the library and their fiscal years and filings."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def list_companies(self) -> list[Company]:
        """Return every company, ordered by ticker."""
        rows = self._db.execute("SELECT ticker, name, cik FROM companies ORDER BY ticker")
        return [Company(row["ticker"], row["name"], row["cik"]) for row in rows]

    def get_company(self, ticker: str) -> Company | None:
        """Return one company, or ``None``."""
        row = self._db.execute(
            "SELECT ticker, name, cik FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
        return Company(row["ticker"], row["name"], row["cik"]) if row else None

    def list_fiscal_years(self, ticker: str) -> list[FiscalYear]:
        """Return the company's fiscal years with their labels, oldest first (FR-1.7)."""
        rows = self._db.execute(
            "SELECT ticker, fiscal_year, label, period_end FROM filings "
            "WHERE ticker = ? ORDER BY fiscal_year",
            (ticker,),
        )
        return [
            FiscalYear(row["ticker"], row["fiscal_year"], row["label"], to_date(row["period_end"]))
            for row in rows
        ]

    def get_filing(self, ticker: str, fiscal_year: int) -> Filing | None:
        """Return the 10-K of one fiscal year, or ``None``."""
        row = self._db.execute(
            "SELECT * FROM filings WHERE ticker = ? AND fiscal_year = ?", (ticker, fiscal_year)
        ).fetchone()
        return _filing(row) if row else None

    def get_filing_by_accession(self, accession_number: str) -> Filing | None:
        """Return a filing by its accession number, or ``None``."""
        row = self._db.execute(
            "SELECT * FROM filings WHERE accession_number = ?", (accession_number,)
        ).fetchone()
        return _filing(row) if row else None
