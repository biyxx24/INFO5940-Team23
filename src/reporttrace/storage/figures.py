"""Read access to filed financial figures."""

from __future__ import annotations

import sqlite3
from decimal import Decimal

from reporttrace.domain import Figure
from reporttrace.storage.database import to_date


def _figure(row: sqlite3.Row) -> Figure:
    return Figure(
        figure_id=row["figure_id"],
        ticker=row["ticker"],
        line_item=row["line_item"],
        filed_label=row["filed_label"],
        fiscal_year=row["fiscal_year"],
        period_start=to_date(row["period_start"]) if row["period_start"] else None,
        period_end=to_date(row["period_end"]),
        value=Decimal(row["value"]),
        unit=row["unit"],
        source_fiscal_year=row["source_fiscal_year"],
        filing_url=row["filing_url"],
    )


class FigureStore:
    """Every value of the fixed line items, once for each report that filed it."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def find(self, ticker: str, line_item: str, source_fiscal_years: list[int]) -> list[Figure]:
        """Return every filed value of a line item reported in the given reports.

        Ordered by fiscal year, then by the report that filed it. U2 chooses the value to use
        (FR-6.3, D1).
        """
        if not source_fiscal_years:
            return []
        marks = ", ".join("?" for _ in source_fiscal_years)
        query = (
            "SELECT * FROM figures WHERE ticker = ? AND line_item = ? "  # noqa: S608 - only "?"
            f"AND source_fiscal_year IN ({marks}) ORDER BY fiscal_year, source_fiscal_year"
        )
        rows = self._db.execute(query, (ticker, line_item, *source_fiscal_years))
        return [_figure(row) for row in rows]

    def get(self, figure_id: str) -> Figure | None:
        """Return one figure, or ``None``."""
        row = self._db.execute("SELECT * FROM figures WHERE figure_id = ?", (figure_id,)).fetchone()
        return _figure(row) if row else None

    def list_line_items(self) -> list[str]:
        """Return the keys of the fixed line items, in the order of the line-item map."""
        return [row["key"] for row in self._db.execute("SELECT key FROM line_items ORDER BY rowid")]

    def line_item_labels(self) -> dict[str, str]:
        """Return the display label of each fixed line item."""
        rows = self._db.execute("SELECT key, label FROM line_items ORDER BY rowid")
        return {row["key"]: row["label"] for row in rows}
