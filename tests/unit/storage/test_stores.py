import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from reporttrace.domain import Company, Figure, Filing, Passage
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.database import LibraryNotFoundError, open_library
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.library_info import LibraryInfoStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.writers import LibraryWriter

URL = "https://www.sec.gov/Archives/edgar/data/1/0001/a.htm"
FILING = Filing("0001-25-1", "ABC", 2025, date(2025, 1, 31), date(2025, 3, 20), URL)


def _passage(section: str, position: int, code: str) -> Passage:
    return Passage(f"ABC-FY2025-{code}-{position:04d}", "ABC", 2025, section, position, "t", URL)


def _figure(fiscal_year: int, source: int, value: str) -> Figure:
    return Figure(
        figure_id=f"ABC-FIG-REV-FY{fiscal_year}-R{source}",
        ticker="ABC",
        line_item="revenue",
        filed_label="Revenues",
        fiscal_year=fiscal_year,
        period_start=date(fiscal_year - 1, 2, 1),
        period_end=date(fiscal_year, 1, 31),
        value=Decimal(value),
        unit="USD",
        source_fiscal_year=source,
        filing_url=URL,
    )


@pytest.fixture
def library(tmp_path: Path) -> Path:
    path = tmp_path / "lib.db"
    connection = open_library(path, read_only=False)
    writer = LibraryWriter(connection)
    writer.create_schema()
    writer.upsert_company(Company("ABC", "ABC Corp", "0000000001"))
    writer.upsert_filing(FILING, "FY2025 (ended Jan 31, 2025)")
    writer.replace_sections(FILING, [("Item 1", "Business"), ("Item 8, Note 2", "Revenue")])
    writer.replace_passages(
        FILING,
        [
            _passage("Item 1", 0, "ITEM1"),
            _passage("Item 1", 1, "ITEM1"),
            _passage("Item 1", 2, "ITEM1"),
        ],
    )
    writer.replace_figures(
        "ABC", [_figure(2025, 2025, "10.50"), _figure(2024, 2025, "9"), _figure(2024, 2024, "8.9")]
    )
    writer.replace_line_items(
        [("revenue", "REV", "Revenue", "USD"), ("assets", "A", "Assets", "USD")]
    )
    writer.set_embedding_model("model-x")
    writer.commit()
    connection.close()
    return path


def test_read_only_library_cannot_be_written(library: Path) -> None:
    connection = open_library(library, read_only=True)
    with pytest.raises(sqlite3.OperationalError):
        connection.execute("DELETE FROM companies")
    connection.close()


def test_missing_library_gives_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(LibraryNotFoundError, match="reporttrace-ingest"):
        open_library(tmp_path / "none.db", read_only=True)


def test_company_store_reads_companies_years_and_filings(library: Path) -> None:
    store = CompanyStore(open_library(library, read_only=True))
    assert store.list_companies() == [Company("ABC", "ABC Corp", "0000000001")]
    assert store.get_company("XYZ") is None
    [year] = store.list_fiscal_years("ABC")
    assert year.label == "FY2025 (ended Jan 31, 2025)"
    assert year.period_end == date(2025, 1, 31)
    assert store.get_filing("ABC", 2025) == FILING
    assert store.get_filing("ABC", 2020) is None
    assert store.get_filing_by_accession("0001-25-1") == FILING
    assert store.get_filing_by_accession("nope") is None


def test_passage_store_reads_passages_sections_and_neighbours(library: Path) -> None:
    store = PassageStore(open_library(library, read_only=True))
    assert store.get("ABC-FY2025-ITEM1-0001") == _passage("Item 1", 1, "ITEM1")
    assert store.get("ABC-FY2025-ITEM1-0009") is None
    before, after = store.neighbours("ABC-FY2025-ITEM1-0001")
    assert before is not None and before.position == 0
    assert after is not None and after.position == 2
    assert store.neighbours("ABC-FY2025-ITEM1-0000")[0] is None
    assert store.neighbours("ABC-FY2025-ITEM1-0002")[1] is None
    assert store.neighbours("ABC-FY2025-ITEM1-0099") == (None, None)
    assert store.list_sections("ABC", 2025) == ["Item 1", "Item 8, Note 2"]
    assert store.list_section_titles("ABC", 2025)[1] == ("Item 8, Note 2", "Revenue")
    assert [p.position for p in store.list_section("ABC", 2025, "Item 1")] == [0, 1, 2]


def test_figure_store_returns_every_filed_value_exactly(library: Path) -> None:
    store = FigureStore(open_library(library, read_only=True))
    found = store.find("ABC", "revenue", [2024, 2025])
    assert [(f.fiscal_year, f.source_fiscal_year) for f in found] == [
        (2024, 2024),
        (2024, 2025),
        (2025, 2025),
    ]
    assert found[-1].value == Decimal("10.50")
    assert [f.source_fiscal_year for f in store.find("ABC", "revenue", [2024])] == [2024]
    assert store.find("ABC", "revenue", []) == []
    assert store.get("ABC-FIG-REV-FY2024-R2025") == _figure(2024, 2025, "9")
    assert store.get("ABC-FIG-REV-FY2000-R2000") is None
    assert store.list_line_items() == ["revenue", "assets"]
    assert store.line_item_labels()["assets"] == "Assets"


def test_library_info_records_the_embedding_model(library: Path) -> None:
    info = LibraryInfoStore(open_library(library, read_only=True))
    assert info.embedding_model() == "model-x"
    assert info.matches_embedding_model("model-x")
    assert not info.matches_embedding_model("other")
    assert info.get("built_at") is not None


def test_rollback_and_delete_company(library: Path) -> None:
    connection = open_library(library, read_only=False)
    writer = LibraryWriter(connection)
    writer.delete_company("ABC")
    writer.rollback()
    assert PassageStore(connection).get("ABC-FY2025-ITEM1-0000") is not None
    writer.delete_company("ABC")
    writer.commit()
    assert PassageStore(connection).list_section("ABC", 2025, "Item 1") == []
    assert FigureStore(connection).find("ABC", "revenue", [2025]) == []


def test_a_new_filing_for_the_same_year_replaces_the_old_one(library: Path) -> None:
    connection = open_library(library, read_only=False)
    writer = LibraryWriter(connection)
    newer = Filing("0001-25-9", "ABC", 2025, date(2025, 1, 31), date(2025, 4, 1), URL)
    writer.upsert_filing(newer, "FY2025 (ended Jan 31, 2025)")
    writer.commit()
    assert CompanyStore(connection).get_filing("ABC", 2025) == newer
