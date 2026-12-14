"""The ingestion run: download, parse, split, map, and store each company (FR-1.1 to FR-1.9)."""

from __future__ import annotations

import dataclasses
import json
import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from reporttrace.domain import Filing
from reporttrace.ingestion.edgar import EdgarClient
from reporttrace.ingestion.figures import FigureMapper, LineItemMap, fiscal_years_from_facts
from reporttrace.ingestion.parser import (
    TenKParser,
    missing_required_items,
    other_text_share,
    recognised_items,
)
from reporttrace.ingestion.splitter import PassageSplitter
from reporttrace.storage.vectors import IndexWriter
from reporttrace.storage.writers import LibraryWriter

logger = logging.getLogger(__name__)


def fiscal_year_label(fiscal_year: int, period_end: date) -> str:
    """Return the label shown to the user, for example "FY2025 (ended Jan 31, 2025)"."""
    return f"FY{fiscal_year} (ended {period_end:%b} {period_end.day}, {period_end.year})"


@dataclass(frozen=True)
class CompanyReport:
    """The summary of one company (FR-1.9)."""

    ticker: str
    reports_ingested: list[str]
    sections_recognised: dict[str, list[str]]
    other_text_share: dict[str, float]
    missing_line_items: list[str]
    error: str | None
    missing_items: dict[str, list[str]] = field(default_factory=dict)
    passages: int = 0
    figures: int = 0
    embedded: int = 0


@dataclass(frozen=True)
class IngestionReport:
    """The summary of the whole run."""

    companies: list[CompanyReport]
    embedding_model: str = ""

    @property
    def succeeded(self) -> bool:
        """True when no company failed."""
        return all(c.error is None for c in self.companies)

    def to_json(self) -> str:
        """Return the summary as JSON, as saved in data/logs."""
        return json.dumps(dataclasses.asdict(self), indent=2)

    def to_text(self) -> str:
        """Return the summary as readable text, as printed at the end of the run."""
        lines = [f"Embedding model: {self.embedding_model}", ""]
        for c in self.companies:
            if c.error:
                lines.append(f"{c.ticker}: FAILED - {c.error}")
                lines.append("")
                continue
            lines.append(
                f"{c.ticker}: {len(c.reports_ingested)} reports, {c.passages} passages, "
                f"{c.figures} figures, {c.embedded} passages embedded"
            )
            for label in c.reports_ingested:
                sections = c.sections_recognised.get(label, [])
                notes = sum(1 for s in sections if ", Note " in s)
                items = [s for s in sections if ", Note " not in s]
                share = c.other_text_share.get(label, 0.0)
                lines.append(
                    f"  {label}: {len(items)} items, {notes} notes, {share:.0%} of text under Other"
                )
                if c.missing_items.get(label):
                    lines.append(f"    NOT RECOGNISED: {', '.join(c.missing_items[label])}")
            missing = ", ".join(c.missing_line_items) or "none"
            lines.append(f"  Missing line items: {missing}")
            lines.append("")
        failed = [c.ticker for c in self.companies if c.error]
        lines.append("Failed companies: " + (", ".join(failed) if failed else "none"))
        return "\n".join(lines)


class IngestionService:
    """Build the library for a list of tickers."""

    def __init__(
        self,
        edgar: EdgarClient,
        parser: TenKParser,
        splitter: PassageSplitter,
        mapper: FigureMapper,
        writer: LibraryWriter,
        index_writer: IndexWriter,
        embedding_model: str,
        line_items: LineItemMap | None = None,
        stored_embedding_model: str | None = None,
    ) -> None:
        self._edgar = edgar
        self._parser = parser
        self._splitter = splitter
        self._mapper = mapper
        self._writer = writer
        self._index = index_writer
        self._embedding_model = embedding_model
        self._line_items = line_items
        self._stored_embedding_model = stored_embedding_model

    def ingest(self, tickers: list[str], years: int) -> IngestionReport:
        """Build the library for each ticker; continue after a failure (FR-1.9, D7)."""
        self._writer.create_schema()
        if self._line_items is not None:
            self._writer.replace_line_items(
                (i.key, i.code, i.label, i.unit) for i in self._line_items.items
            )
        if self._stored_embedding_model not in (None, self._embedding_model):
            logger.warning(
                "The embedding model changed from %s to %s: rebuilding the whole index.",
                self._stored_embedding_model,
                self._embedding_model,
            )
            self._index.reset()
        self._writer.set_embedding_model(self._embedding_model)
        self._writer.commit()

        reports = []
        for ticker in tickers:
            try:
                reports.append(self._ingest_company(ticker, years))
                self._writer.commit()
            except Exception as error:  # noqa: BLE001 - one company must not stop the run (D7)
                self._writer.rollback()
                logger.exception("Ingestion of %s failed", ticker)
                reports.append(
                    CompanyReport(
                        ticker=ticker,
                        reports_ingested=[],
                        sections_recognised={},
                        other_text_share={},
                        missing_line_items=[],
                        error=f"{type(error).__name__}: {error}",
                    )
                )
        return IngestionReport(companies=reports, embedding_model=self._embedding_model)

    def _ingest_company(self, ticker: str, years: int) -> CompanyReport:
        logger.info("Ingesting %s", ticker)
        company = self._edgar.get_company(ticker)
        company = dataclasses.replace(company, name=self._edgar.company_name(company))
        filings = self._edgar.list_annual_reports(company, years)
        facts_path = self._edgar.download_company_facts(company.cik, ticker)
        facts: dict[str, Any] = json.loads(facts_path.read_text(encoding="utf-8"))
        filings = self._with_own_fiscal_years(filings, facts)

        self._writer.delete_company(ticker)
        self._writer.upsert_company(company)
        labels: list[str] = []
        sections_recognised: dict[str, list[str]] = {}
        other_share: dict[str, float] = {}
        missing_items: dict[str, list[str]] = {}
        passage_count = 0
        embedded = 0
        for filing in sorted(filings, key=lambda f: f.fiscal_year):
            label = fiscal_year_label(filing.fiscal_year, filing.period_end)
            labels.append(label)
            self._writer.upsert_filing(filing, label)
            html = self._edgar.download_report(filing).read_text(encoding="utf-8", errors="replace")
            sections = self._parser.parse(html)
            passages = self._splitter.split(filing, sections)
            self._writer.replace_sections(filing, [(s.label, s.title) for s in sections])
            self._writer.replace_passages(filing, passages)
            embedded += self._index.replace_filing(filing, passages)
            passage_count += len(passages)
            sections_recognised[label] = recognised_items(sections)
            other_share[label] = other_text_share(sections)
            missing = missing_required_items(sections)
            if missing:
                missing_items[label] = missing
        self._index.retain_years(ticker, [f.fiscal_year for f in filings])

        mapping = self._mapper.map(facts, filings)
        self._writer.replace_figures(ticker, mapping.figures)
        missing_line_items = [
            f"{key}: " + ", ".join(f"FY{year}" for year in years_missing)
            for key, years_missing in mapping.missing.items()
        ]
        return CompanyReport(
            ticker=ticker,
            reports_ingested=labels,
            sections_recognised=sections_recognised,
            other_text_share=other_share,
            missing_line_items=missing_line_items,
            error=None,
            missing_items=missing_items,
            passages=passage_count,
            figures=len(mapping.figures),
            embedded=embedded,
        )

    @staticmethod
    def _with_own_fiscal_years(filings: list[Filing], facts: dict[str, Any]) -> list[Filing]:
        """Use the company's own fiscal year from the filed data when it has one (BR-U1-7)."""
        own = fiscal_years_from_facts(facts)
        updated = [
            dataclasses.replace(f, fiscal_year=own.get(f.accession_number, f.fiscal_year))
            for f in filings
        ]
        if len({f.fiscal_year for f in updated}) != len(updated):
            return filings
        return updated
