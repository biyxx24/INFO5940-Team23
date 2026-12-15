"""Build a small library with chosen figures and passages in ``tmp_path`` (U2 tests).

The sample library holds one invented company whose figures agree across its reports. Tests
of restated or split-adjusted figures, and of a library whose index and text disagree, need
their own data: this helper writes it with the real ``LibraryWriter`` and opens it read-only,
as the backend does.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from reporttrace.agent.context import AgentContext, EvidenceRecord
from reporttrace.domain import Company, Figure, Filing, Passage, Selection
from reporttrace.ingestion.figures import load_line_item_map
from reporttrace.storage.database import open_library
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.vectors import PassageIndex
from reporttrace.storage.writers import LibraryWriter
from tests.fakes.fake_index import FakePassageIndex

_LINE_ITEMS = {item.key: item for item in load_line_item_map().items}


@dataclass
class CustomLibrary:
    """A library written for one test, with its read-only stores."""

    connection: sqlite3.Connection
    passages: PassageStore
    figures: FigureStore

    def close(self) -> None:
        self.connection.close()

    def context(
        self, ticker: str, years: list[int], index: PassageIndex | None = None
    ) -> AgentContext:
        """An agent context on this library, with a fresh evidence record."""
        return AgentContext(
            selection=Selection(ticker, years),
            index=index or FakePassageIndex(),
            passages=self.passages,
            figures=self.figures,
            evidence=EvidenceRecord(),
        )


def filed(
    ticker: str,
    line_item: str,
    fiscal_year: int,
    source: int,
    value: str,
    *,
    filed_label: str | None = None,
    concept: str | None = None,
) -> Figure:
    """One filed value of a fixed line item, as a report of year ``source`` filed it."""
    item = _LINE_ITEMS[line_item]
    return Figure(
        figure_id=f"{ticker}-FIG-{item.code}-FY{fiscal_year}-R{source}",
        ticker=ticker,
        line_item=line_item,
        filed_label=filed_label or item.label,
        fiscal_year=fiscal_year,
        period_start=date(fiscal_year, 1, 1) if item.kind == "duration" else None,
        period_end=date(fiscal_year, 12, 31),
        value=Decimal(value),
        unit=item.unit,
        source_fiscal_year=source,
        filing_url=f"https://www.sec.gov/{ticker}/{source}",
        concept=concept,
    )


def passage(ticker: str, fiscal_year: int, number: int, text: str) -> Passage:
    """One passage of Item 7 of a report."""
    return Passage(
        evidence_id=f"{ticker}-FY{fiscal_year}-ITEM7-{number:04d}",
        ticker=ticker,
        fiscal_year=fiscal_year,
        section="Item 7",
        position=number,
        text=text,
        filing_url=f"https://www.sec.gov/{ticker}/{fiscal_year}",
    )


def build_custom_library(
    tmp_path: Path,
    ticker: str,
    years: list[int],
    *,
    figures: list[Figure] | None = None,
    passages: list[Passage] | None = None,
) -> CustomLibrary:
    """Write a library with one company and the given reports, and open it read-only."""
    path = tmp_path / f"{ticker.lower()}.db"
    connection = open_library(path, read_only=False)
    writer = LibraryWriter(connection)
    writer.create_schema()
    writer.upsert_company(Company(ticker, f"{ticker} Inc.", "0000000001"))
    for year in years:
        filing = Filing(
            accession_number=f"0000000001-{year % 100:02d}-000001",
            ticker=ticker,
            fiscal_year=year,
            period_end=date(year, 12, 31),
            filed_on=date(year + 1, 2, 1),
            filing_url=f"https://www.sec.gov/{ticker}/{year}",
        )
        writer.upsert_filing(filing, f"FY{year}")
        own = [p for p in passages or [] if p.fiscal_year == year]
        writer.replace_sections(filing, [(s, "") for s in sorted({p.section for p in own})])
        writer.replace_passages(filing, own)
    writer.replace_figures(ticker, list(figures or []))
    writer.replace_line_items((i.key, i.code, i.label, i.unit) for i in _LINE_ITEMS.values())
    writer.commit()
    connection.close()
    connection = open_library(path, read_only=True)
    return CustomLibrary(connection, PassageStore(connection), FigureStore(connection))
