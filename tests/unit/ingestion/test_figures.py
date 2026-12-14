import json
import re
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from reporttrace.domain import FIGURE_ID_PATTERN, Filing
from reporttrace.ingestion.figures import (
    FigureMapper,
    LineItem,
    LineItemMap,
    figure_id,
    fiscal_years_from_facts,
    load_line_item_map,
)
from tests.fakes.sample_report import sample_companyfacts_path

URL25 = "https://www.sec.gov/a25.htm"
URL24 = "https://www.sec.gov/a24.htm"
FY25 = Filing("0000320193-25-000079", "AAPL", 2025, date(2025, 9, 27), date(2025, 10, 31), URL25)
FY24 = Filing("0000320193-24-000123", "AAPL", 2024, date(2024, 9, 28), date(2024, 11, 1), URL24)


def _facts() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(sample_companyfacts_path().read_text(encoding="utf-8"))
    return data


def _mapping():  # type: ignore[no-untyped-def]
    return FigureMapper(load_line_item_map()).map(_facts(), [FY24, FY25])


def test_shipped_map_has_the_fixed_line_items() -> None:
    keys = [item.key for item in load_line_item_map().items]
    assert len(keys) == 13
    for key in ("revenue", "net_income", "eps_diluted", "total_assets", "capital_expenditure"):
        assert key in keys


def test_revenue_is_stored_once_per_report_that_filed_it() -> None:
    revenue = [f for f in _mapping().figures if f.line_item == "revenue"]
    assert [(f.fiscal_year, f.source_fiscal_year) for f in revenue] == [
        (2022, 2024),
        (2023, 2024),
        (2024, 2024),
        (2023, 2025),
        (2024, 2025),
        (2025, 2025),
    ]
    latest = revenue[-1]
    assert latest.figure_id == "AAPL-FIG-REV-FY2025-R2025"
    assert latest.value == Decimal("414530000000")
    assert latest.period_start == date(2024, 9, 29)
    assert latest.filing_url == URL25
    assert latest.filed_label.startswith("Revenue from Contract")


def test_values_filed_twice_keep_both_values() -> None:
    net = {f.figure_id: f.value for f in _mapping().figures if f.line_item == "net_income"}
    assert net["AAPL-FIG-NETINC-FY2024-R2024"] == Decimal("93736000000")
    assert net["AAPL-FIG-NETINC-FY2024-R2025"] == Decimal("93700000000")


def test_quarters_and_10q_values_are_ignored() -> None:
    values = {f.value for f in _mapping().figures if f.line_item == "revenue"}
    assert Decimal("102466000000") not in values
    assert Decimal("94036000000") not in values


def test_instant_items_and_per_share_units() -> None:
    figures = {f.figure_id: f for f in _mapping().figures}
    assets = figures["AAPL-FIG-ASSETS-FY2025-R2025"]
    assert assets.period_start is None and assets.period_end == date(2025, 9, 27)
    eps = figures["AAPL-FIG-EPSD-FY2025-R2025"]
    assert eps.unit == "USD/shares" and eps.value == Decimal("6.75")


def test_missing_line_items_name_the_years() -> None:
    missing = _mapping().missing
    assert missing["gross_profit"] == [2024, 2025]
    assert "revenue" not in missing
    assert "research_and_development" not in missing


def test_every_figure_id_matches_the_pattern() -> None:
    assert all(re.match(FIGURE_ID_PATTERN, f.figure_id) for f in _mapping().figures)
    assert figure_id("KO", "OCF", 2023, 2025) == "KO-FIG-OCF-FY2023-R2025"


def test_company_concepts_are_tried_first() -> None:
    item = LineItem(
        key="revenue",
        code="REV",
        label="Revenue",
        kind="duration",
        unit="USD",
        concepts=["RevenueFromContractWithCustomerExcludingAssessedTax"],
        company_concepts={"AAPL": ["NetIncomeLoss"]},
    )
    figures = FigureMapper(LineItemMap([item])).map(_facts(), [FY25]).figures
    assert {f.value for f in figures} >= {Decimal("101050000000")}
    assert item.concepts_for("MSFT") == item.concepts


def test_fiscal_years_come_from_the_filed_data() -> None:
    years = fiscal_years_from_facts(_facts())
    assert years["0000320193-25-000079"] == 2025
    assert years["0000320193-24-000123"] == 2024
    assert "0000320193-25-000057" not in years  # a 10-Q


def test_a_report_of_another_company_finds_nothing() -> None:
    other = replace(FY25, accession_number="0000000000-25-000001")
    mapping = FigureMapper(load_line_item_map()).map(_facts(), [other])
    assert mapping.figures == []
    assert len(mapping.missing) == 13


def test_bad_values_are_skipped() -> None:
    accn = FY25.accession_number
    values = [
        {"end": "not a date", "val": 1, "accn": accn, "form": "10-K"},
        {"end": "2025-09-27", "val": "abc", "accn": accn, "form": "10-K"},
        {"start": "2024-09-28", "end": "2025-09-27", "val": 5, "accn": accn, "form": "10-K"},
    ]
    facts = {"facts": {"us-gaap": {"Assets": {"label": "Assets", "units": {"USD": values}}}}}
    assert FigureMapper(load_line_item_map()).map(facts, [FY25]).figures == []


def test_line_item_map_is_checked(tmp_path: Path) -> None:
    entry = {
        "key": "a",
        "code": "A1",
        "label": "A",
        "kind": "duration",
        "unit": "USD",
        "concepts": [],
    }
    path = tmp_path / "map.json"
    path.write_text(json.dumps({"line_items": [entry, entry]}), encoding="utf-8")
    with pytest.raises(ValueError, match="unique"):
        load_line_item_map(path)
    path.write_text(json.dumps({"line_items": [{**entry, "kind": "month"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="kind"):
        load_line_item_map(path)
