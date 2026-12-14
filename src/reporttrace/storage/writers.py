"""Writes to the library file. Imported by the ingestion script only (FR-1.10)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime

from reporttrace.domain import Company, Figure, Filing, Passage
from reporttrace.storage.database import create_schema
from reporttrace.storage.library_info import BUILT_AT_KEY, EMBEDDING_MODEL_KEY


class LibraryWriter:
    """Create and replace the rows of the library. Changes are kept until ``commit()``."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def create_schema(self) -> None:
        """Create the tables if they do not exist."""
        create_schema(self._db)
        self._db.commit()

    def commit(self) -> None:
        """Save the changes made since the last commit."""
        self._db.commit()

    def rollback(self) -> None:
        """Undo the changes made since the last commit (D7)."""
        self._db.rollback()

    def delete_company(self, ticker: str) -> None:
        """Remove every row of one company before it is written again."""
        for table in ("passages", "sections", "figures", "filings"):
            self._db.execute(f"DELETE FROM {table} WHERE ticker = ?", (ticker,))  # noqa: S608

    def upsert_company(self, company: Company) -> None:
        """Insert or update one company."""
        self._db.execute(
            "INSERT INTO companies (ticker, name, cik) VALUES (?, ?, ?) "
            "ON CONFLICT(ticker) DO UPDATE SET name = excluded.name, cik = excluded.cik",
            (company.ticker, company.name, company.cik),
        )

    def upsert_filing(self, filing: Filing, label: str) -> None:
        """Insert or replace one filing with its fiscal year label (FR-1.7)."""
        self._db.execute(
            "DELETE FROM filings WHERE ticker = ? AND fiscal_year = ? AND accession_number != ?",
            (filing.ticker, filing.fiscal_year, filing.accession_number),
        )
        self._db.execute(
            "INSERT OR REPLACE INTO filings (accession_number, ticker, fiscal_year, label, "
            "period_end, filed_on, filing_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                filing.accession_number,
                filing.ticker,
                filing.fiscal_year,
                label,
                filing.period_end.isoformat(),
                filing.filed_on.isoformat(),
                filing.filing_url,
            ),
        )

    def replace_sections(self, filing: Filing, sections: Iterable[tuple[str, str]]) -> None:
        """Replace the (label, title) list of one report's sections, in page order."""
        self._db.execute(
            "DELETE FROM sections WHERE ticker = ? AND fiscal_year = ?",
            (filing.ticker, filing.fiscal_year),
        )
        self._db.executemany(
            "INSERT INTO sections (ticker, fiscal_year, section, title, position) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                (filing.ticker, filing.fiscal_year, label, title, position)
                for position, (label, title) in enumerate(sections)
            ],
        )

    def replace_passages(self, filing: Filing, passages: list[Passage]) -> None:
        """Replace the passages of one report."""
        self._db.execute(
            "DELETE FROM passages WHERE ticker = ? AND fiscal_year = ?",
            (filing.ticker, filing.fiscal_year),
        )
        self._db.executemany(
            "INSERT INTO passages (evidence_id, ticker, fiscal_year, section, position, text, "
            "filing_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    p.evidence_id,
                    p.ticker,
                    p.fiscal_year,
                    p.section,
                    p.position,
                    p.text,
                    p.filing_url,
                )
                for p in passages
            ],
        )

    def replace_figures(self, ticker: str, figures: list[Figure]) -> None:
        """Replace every figure of one company."""
        self._db.execute("DELETE FROM figures WHERE ticker = ?", (ticker,))
        self._db.executemany(
            "INSERT INTO figures (figure_id, ticker, line_item, filed_label, fiscal_year, "
            "period_start, period_end, value, unit, source_fiscal_year, filing_url) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    f.figure_id,
                    f.ticker,
                    f.line_item,
                    f.filed_label,
                    f.fiscal_year,
                    f.period_start.isoformat() if f.period_start else None,
                    f.period_end.isoformat(),
                    str(f.value),
                    f.unit,
                    f.source_fiscal_year,
                    f.filing_url,
                )
                for f in figures
            ],
        )

    def replace_line_items(self, items: Iterable[tuple[str, str, str, str]]) -> None:
        """Replace the fixed line items as (key, code, label, unit), in map order."""
        self._db.execute("DELETE FROM line_items")
        self._db.executemany(
            "INSERT INTO line_items (key, code, label, unit) VALUES (?, ?, ?, ?)", list(items)
        )

    def set_info(self, key: str, value: str) -> None:
        """Record one fact about the library."""
        self._db.execute(
            "INSERT INTO library_info (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def set_embedding_model(self, name: str) -> None:
        """Record the embedding model that built the index, and when (D10)."""
        self.set_info(EMBEDDING_MODEL_KEY, name)
        self.set_info(BUILT_AT_KEY, datetime.now(UTC).isoformat(timespec="seconds"))
