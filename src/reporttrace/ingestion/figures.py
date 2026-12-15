"""Map the fixed line items to the filed financial data (FR-1.8)."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from reporttrace.domain import Figure, Filing

MIN_YEAR_DAYS = 330
MAX_YEAR_DAYS = 400
DAYS_PER_YEAR = 365.25


@dataclass(frozen=True)
class LineItem:
    """One line item of the fixed list, with the concepts to try in order."""

    key: str
    code: str
    label: str
    kind: Literal["duration", "instant"]
    unit: str
    concepts: list[str]
    company_concepts: dict[str, list[str]] = field(default_factory=dict)

    def concepts_for(self, ticker: str) -> list[str]:
        """Return the concepts to try for a company: its own ones first."""
        own = self.company_concepts.get(ticker, [])
        return own + [c for c in self.concepts if c not in own]


@dataclass(frozen=True)
class LineItemMap:
    """The fixed line items (FR-1.8)."""

    items: list[LineItem]


@dataclass(frozen=True)
class FigureMapping:
    """The figures found, and the fiscal years of reports that lack a line item."""

    figures: list[Figure]
    missing: dict[str, list[int]]


def default_line_item_path() -> Path:
    """Return the line-item map shipped with the package."""
    return Path(str(resources.files("reporttrace.ingestion").joinpath("line_items.json")))


def load_line_item_map(path: Path | None = None) -> LineItemMap:
    """Read ``line_items.json`` and check it."""
    data = json.loads((path or default_line_item_path()).read_text(encoding="utf-8"))
    items = []
    for entry in data["line_items"]:
        if entry["kind"] not in ("duration", "instant"):
            raise ValueError(f"Line item {entry['key']} has an unknown kind {entry['kind']!r}")
        items.append(
            LineItem(
                key=entry["key"],
                code=entry["code"],
                label=entry["label"],
                kind=entry["kind"],
                unit=entry["unit"],
                concepts=list(entry["concepts"]),
                company_concepts={k: list(v) for k, v in entry.get("company_concepts", {}).items()},
            )
        )
    keys = [item.key for item in items]
    codes = [item.code for item in items]
    if len(set(keys)) != len(keys) or len(set(codes)) != len(codes):
        raise ValueError("Line-item keys and codes must be unique")
    return LineItemMap(items=items)


def figure_id(ticker: str, code: str, fiscal_year: int, source_fiscal_year: int) -> str:
    """Return a figure ID, for example ``AAPL-FIG-REV-FY2024-R2025`` (BR-U1-17)."""
    return f"{ticker}-FIG-{code}-FY{fiscal_year}-R{source_fiscal_year}"


def fiscal_years_from_facts(company_facts: dict[str, Any]) -> dict[str, int]:
    """Return the company's own fiscal year of each 10-K accession number (BR-U1-7)."""
    votes: dict[str, Counter[int]] = {}
    for concept in company_facts.get("facts", {}).get("us-gaap", {}).values():
        for values in concept.get("units", {}).values():
            for fact in values:
                if fact.get("form") == "10-K" and isinstance(fact.get("fy"), int):
                    votes.setdefault(fact["accn"], Counter())[fact["fy"]] += 1
    return {accn: counter.most_common(1)[0][0] for accn, counter in votes.items()}


def _fiscal_year_of(report: Filing, period_end: date) -> int:
    years_back = round((report.period_end - period_end).days / DAYS_PER_YEAR)
    return report.fiscal_year - years_back


class FigureMapper:
    """Find the values of the fixed line items in a company's filed data."""

    def __init__(self, line_items: LineItemMap) -> None:
        self._items = line_items.items

    def map(self, company_facts: dict[str, Any], filings: list[Filing]) -> FigureMapping:
        """Return the figures of the fixed line items and the line items that are missing."""
        gaap: dict[str, Any] = company_facts.get("facts", {}).get("us-gaap", {})
        figures: list[Figure] = []
        missing: dict[str, list[int]] = {}
        for item in self._items:
            for report in filings:
                found = self._values(item, report, gaap)
                figures.extend(found)
                if all(f.fiscal_year != report.fiscal_year for f in found):
                    missing.setdefault(item.key, []).append(report.fiscal_year)
        for years in missing.values():
            years.sort()
        return FigureMapping(figures=figures, missing=missing)

    def _values(self, item: LineItem, report: Filing, gaap: dict[str, Any]) -> list[Figure]:
        """The values of one line item reported in one report (BR-U1-18, BR-U1-19)."""
        for concept_name in item.concepts_for(report.ticker):
            concept = gaap.get(concept_name)
            if not concept:
                continue
            by_year: dict[int, Figure] = {}
            for fact in concept.get("units", {}).get(item.unit, []):
                figure = self._figure(item, report, concept, fact)
                if figure is not None and figure.fiscal_year not in by_year:
                    by_year[figure.fiscal_year] = figure
            if by_year:
                return [by_year[year] for year in sorted(by_year)]
        return []

    def _figure(
        self, item: LineItem, report: Filing, concept: dict[str, Any], fact: dict[str, Any]
    ) -> Figure | None:
        if fact.get("accn") != report.accession_number or fact.get("form") != "10-K":
            return None
        try:
            end = date.fromisoformat(fact["end"])
            start = date.fromisoformat(fact["start"]) if fact.get("start") else None
            value = Decimal(str(fact["val"]))
        except (KeyError, ValueError, InvalidOperation):
            return None
        if item.kind == "instant" and start is not None:
            return None
        if item.kind == "duration" and (
            start is None or not MIN_YEAR_DAYS <= (end - start).days <= MAX_YEAR_DAYS
        ):
            return None
        fiscal_year = _fiscal_year_of(report, end)
        return Figure(
            figure_id=figure_id(report.ticker, item.code, fiscal_year, report.fiscal_year),
            ticker=report.ticker,
            line_item=item.key,
            filed_label=str(concept.get("label") or item.label),
            fiscal_year=fiscal_year,
            period_start=start,
            period_end=end,
            value=value,
            unit=item.unit,
            source_fiscal_year=report.fiscal_year,
            filing_url=report.filing_url,
        )
