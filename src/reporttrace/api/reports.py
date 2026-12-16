"""One report of the library, composed from its stored sections and passages (BR-U4-35).

A report is read once through the read methods of U1 and kept in memory; at most
``CACHE_LIMIT`` reports are kept (BR-U4-40). The library cannot change while the backend
runs, because only the ingestion script writes to it.
"""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from reporttrace.api.errors import TICKER_NOT_FOUND, YEAR_NOT_AVAILABLE, ApiError
from reporttrace.api.schemas import (
    FORM_NAME,
    SEARCH_MAX_HITS,
    ReportResponse,
    SearchHit,
    SearchResponse,
    SectionSchema,
    Span,
)
from reporttrace.domain import Company, Filing, FiscalYear, Passage
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.passages import PassageStore

CACHE_LIMIT = 8
SNIPPET_LENGTH = 160


@dataclass(frozen=True)
class ReportSection:
    """One section of a report with its passages, in the order of the library."""

    index: int
    section: str
    title: str
    passages: tuple[Passage, ...]

    @property
    def heading(self) -> str:
        """The label of the section with its title, as the library stores them."""
        return f"{self.section} - {self.title}" if self.title else self.section


@dataclass(frozen=True)
class ComposedReport:
    """A report as the viewer shows it: its facts and every stored passage once."""

    company: Company
    year: FiscalYear
    filing: Filing
    sections: tuple[ReportSection, ...]
    places: dict[str, tuple[int, Passage]] = field(repr=False, compare=False)

    @property
    def passage_count(self) -> int:
        return len(self.places)

    def passage(self, evidence_id: str) -> Passage | None:
        """The passage with this evidence ID, when it is part of this report."""
        found = self.places.get(evidence_id)
        return found[1] if found else None

    def section_of(self, evidence_id: str) -> ReportSection | None:
        """The section that holds the passage."""
        found = self.places.get(evidence_id)
        return self.sections[found[0] - 1] if found else None

    def passages(self) -> list[Passage]:
        """Every passage, in the order of the report."""
        return [passage for section in self.sections for passage in section.passages]

    def response(self) -> ReportResponse:
        """The facts of the report and its sections, for the viewer."""
        return ReportResponse(
            ticker=self.company.ticker,
            company_name=self.company.name,
            fiscal_year=self.year.fiscal_year,
            fiscal_year_label=self.year.label,
            period_end=self.year.period_end,
            filed_on=self.filing.filed_on,
            accession_number=self.filing.accession_number,
            filing_url=self.filing.filing_url,
            form=FORM_NAME,
            passage_count=self.passage_count,
            sections=[
                SectionSchema(
                    index=section.index,
                    section=section.section,
                    title=section.title,
                    first_evidence_id=section.passages[0].evidence_id,
                    passage_count=len(section.passages),
                )
                for section in self.sections
            ],
        )


def compose_report(
    companies: CompanyStore, passages: PassageStore, ticker: str, fiscal_year: int
) -> ComposedReport:
    """Read one report from the library. An unknown company or year is refused (BR-U4-16)."""
    company = companies.get_company(ticker)
    if company is None:
        raise ApiError(TICKER_NOT_FOUND)
    filing = companies.get_filing(ticker, fiscal_year)
    year = next(
        (item for item in companies.list_fiscal_years(ticker) if item.fiscal_year == fiscal_year),
        None,
    )
    if filing is None or year is None:
        raise ApiError(YEAR_NOT_AVAILABLE)
    sections: list[ReportSection] = []
    places: dict[str, tuple[int, Passage]] = {}
    for label, title in passages.list_section_titles(ticker, fiscal_year):
        # A passage is listed once, also if the library should name a section twice.
        own = tuple(
            passage
            for passage in passages.list_section(ticker, fiscal_year, label)
            if passage.evidence_id not in places
        )
        if not own:
            continue
        index = len(sections) + 1
        sections.append(ReportSection(index, label, title or "", own))
        for passage in own:
            places[passage.evidence_id] = (index, passage)
    return ComposedReport(company, year, filing, tuple(sections), places)


class ReportCache:
    """The composed reports that were asked for last, at most ``limit`` of them."""

    def __init__(self, limit: int = CACHE_LIMIT) -> None:
        self._limit = max(1, limit)
        self._lock = threading.Lock()
        self._reports: OrderedDict[tuple[str, int], ComposedReport] = OrderedDict()

    def __len__(self) -> int:
        with self._lock:
            return len(self._reports)

    def get(
        self, companies: CompanyStore, passages: PassageStore, ticker: str, fiscal_year: int
    ) -> ComposedReport:
        """The report, from memory when it was composed before."""
        key = (ticker, fiscal_year)
        with self._lock:
            report = self._reports.get(key)
            if report is not None:
                self._reports.move_to_end(key)
                return report
            report = compose_report(companies, passages, ticker, fiscal_year)
            self._reports[key] = report
            while len(self._reports) > self._limit:
                self._reports.popitem(last=False)
            return report


def find_spans(text: str, words: str) -> list[Span]:
    """Every place of the words in the text, with the case ignored (priority 2).

    The text is searched as stored, so each span names stored characters.
    """
    if not words:
        return []
    pattern = re.compile(re.escape(words), re.IGNORECASE)
    return [Span(start=match.start(), end=match.end()) for match in pattern.finditer(text)]


def _snippet(text: str, span: Span) -> tuple[str, Span]:
    """Up to ``SNIPPET_LENGTH`` stored characters around a hit, and the hit inside them."""
    before = max(0, (SNIPPET_LENGTH - (span.end - span.start)) // 2)
    start = max(0, span.start - before)
    end = min(len(text), max(span.end, start + SNIPPET_LENGTH))
    return text[start:end], Span(start=span.start - start, end=span.end - start)


def search_report(report: ComposedReport, words: str) -> SearchResponse:
    """The hits of the words in one report, in its order, at most ``SEARCH_MAX_HITS``
    (BR-U4-120, priority 2). Only this report is read."""
    hits: list[SearchHit] = []
    truncated = False
    for section in report.sections:
        for passage in section.passages:
            for span in find_spans(passage.text, words):
                if len(hits) == SEARCH_MAX_HITS:
                    truncated = True
                    break
                snippet, inside = _snippet(passage.text, span)
                hits.append(
                    SearchHit(
                        evidence_id=passage.evidence_id,
                        section=section.section,
                        section_title=section.title or None,
                        span=span,
                        snippet=snippet,
                        snippet_span=inside,
                    )
                )
            if truncated:
                break
        if truncated:
            break
    return SearchResponse(query=words, hits=hits, truncated=truncated)
