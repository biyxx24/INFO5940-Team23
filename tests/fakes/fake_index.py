"""An in-memory passage index for unit tests of later units (U1)."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

from reporttrace.domain import Filing, Passage
from reporttrace.ingestion.parser import TenKParser
from reporttrace.ingestion.splitter import PassageSplitter
from reporttrace.storage.vectors import PassageIndex
from tests.fakes.library import FY2024_URL, FY2025_URL, SAMPLE_TICKER
from tests.fakes.sample_report import sample_10k_path

_WORD_RE = re.compile(r"[a-z0-9]+")


def _words(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def sample_passages() -> list[Passage]:
    """Return the passages of the two sample reports (AAPL FY2024 and FY2025)."""
    passages: list[Passage] = []
    reports = (
        (2024, date(2024, 9, 28), "0000320193-24-000123", FY2024_URL),
        (2025, date(2025, 9, 27), "0000320193-25-000079", FY2025_URL),
    )
    for year, period_end, accession, url in reports:
        filing = Filing(
            accession_number=accession,
            ticker=SAMPLE_TICKER,
            fiscal_year=year,
            period_end=period_end,
            filed_on=period_end,
            filing_url=url,
        )
        sections = TenKParser().parse(sample_10k_path(year).read_text(encoding="utf-8"))
        passages.extend(PassageSplitter().split(filing, sections))
    return passages


class FakePassageIndex(PassageIndex):
    """Searches in memory: passages are ranked by the number of query words they share."""

    def __init__(self, passages: list[Passage] | None = None) -> None:
        self._passages = list(passages or [])
        self.queries: list[tuple[str, str, int, int]] = []

    @classmethod
    def with_sample_passages(cls) -> FakePassageIndex:
        """Return an index of the passages of the two sample reports."""
        return cls(sample_passages())

    def add(self, passages: list[Passage]) -> None:
        """Add passages to the index."""
        self._passages.extend(passages)

    def search(self, query: str, ticker: str, fiscal_year: int, top_k: int) -> list[Passage]:
        """Return the passages of one company and year that share the most words with the query."""
        self.queries.append((query, ticker, fiscal_year, top_k))
        wanted = _words(query)
        candidates = [
            p for p in self._passages if p.ticker == ticker and p.fiscal_year == fiscal_year
        ]
        ranked = sorted(
            enumerate(candidates), key=lambda pair: (-len(wanted & _words(pair[1].text)), pair[0])
        )
        return [replace(p) for _, p in ranked[:top_k]]

    def count(self) -> int:
        return len(self._passages)
