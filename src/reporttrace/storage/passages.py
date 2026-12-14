"""Read access to stored passages and sections."""

from __future__ import annotations

import sqlite3

from reporttrace.domain import Passage


def _passage(row: sqlite3.Row) -> Passage:
    return Passage(
        evidence_id=row["evidence_id"],
        ticker=row["ticker"],
        fiscal_year=row["fiscal_year"],
        section=row["section"],
        position=row["position"],
        text=row["text"],
        filing_url=row["filing_url"],
    )


class PassageStore:
    """Passages by evidence ID, by section, and with their neighbours."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def get(self, evidence_id: str) -> Passage | None:
        """Return one passage, or ``None``."""
        row = self._db.execute(
            "SELECT * FROM passages WHERE evidence_id = ?", (evidence_id,)
        ).fetchone()
        return _passage(row) if row else None

    def neighbours(self, evidence_id: str) -> tuple[Passage | None, Passage | None]:
        """Return the passages just before and just after, in the same section (FR-7.3)."""
        passage = self.get(evidence_id)
        if passage is None:
            return None, None
        return self._at(passage, passage.position - 1), self._at(passage, passage.position + 1)

    def _at(self, passage: Passage, position: int) -> Passage | None:
        if position < 0:
            return None
        row = self._db.execute(
            "SELECT * FROM passages WHERE ticker = ? AND fiscal_year = ? AND section = ? "
            "AND position = ?",
            (passage.ticker, passage.fiscal_year, passage.section, position),
        ).fetchone()
        return _passage(row) if row else None

    def list_sections(self, ticker: str, fiscal_year: int) -> list[str]:
        """Return the section labels of one report, in page order."""
        return [label for label, _ in self.list_section_titles(ticker, fiscal_year)]

    def list_section_titles(self, ticker: str, fiscal_year: int) -> list[tuple[str, str]]:
        """Return (label, title) of every section of one report, in page order."""
        rows = self._db.execute(
            "SELECT section, title FROM sections WHERE ticker = ? AND fiscal_year = ? "
            "ORDER BY position",
            (ticker, fiscal_year),
        )
        return [(row["section"], row["title"]) for row in rows]

    def list_section(self, ticker: str, fiscal_year: int, section: str) -> list[Passage]:
        """Return the passages of one section, in order."""
        rows = self._db.execute(
            "SELECT * FROM passages WHERE ticker = ? AND fiscal_year = ? AND section = ? "
            "ORDER BY position",
            (ticker, fiscal_year, section),
        )
        return [_passage(row) for row in rows]
