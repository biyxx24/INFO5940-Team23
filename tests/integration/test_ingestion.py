"""U0 to U1 boundary: the whole ingestion on the sample report, read back through the stores."""

import re
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest

from reporttrace.domain import EVIDENCE_ID_PATTERN, FIGURE_ID_PATTERN
from reporttrace.storage.database import open_library
from reporttrace.storage.passages import PassageStore
from tests.conftest import make_settings
from tests.fakes.embeddings import make_fake_embeddings
from tests.fakes.http import sec_mock_transport
from tests.fakes.library import (
    FY2025_URL,
    SampleLibrary,
    build_sample_library,
    ingest_sample,
    sample_routes,
)


@pytest.fixture
def library(tmp_path: Path) -> Iterator[SampleLibrary]:
    built = build_sample_library(tmp_path)
    yield built
    built.close()


def test_the_run_succeeds_and_reports_each_report(library: SampleLibrary) -> None:
    assert library.report.succeeded
    [company] = library.report.companies
    assert company.reports_ingested == [
        "FY2024 (ended Sep 28, 2024)",
        "FY2025 (ended Sep 27, 2025)",
    ]
    assert company.passages > 0 and company.embedded == company.passages
    assert "gross_profit: FY2024, FY2025" in company.missing_line_items
    assert company.missing_items == {}
    summary = library.settings.logs_dir / "ingestion_summary.json"
    assert '"ticker": "AAPL"' in summary.read_text(encoding="utf-8")


def test_companies_and_fiscal_year_labels(library: SampleLibrary) -> None:
    [company] = library.companies.list_companies()
    assert (company.ticker, company.cik) == ("AAPL", "0000320193")
    labels = [y.label for y in library.companies.list_fiscal_years("AAPL")]
    assert labels == ["FY2024 (ended Sep 28, 2024)", "FY2025 (ended Sep 27, 2025)"]


def test_passages_store_their_section_and_filing_link(library: SampleLibrary) -> None:
    sections = library.passages.list_sections("AAPL", 2025)
    assert "Item 1A" in sections and "Item 8, Note 2" in sections
    passages = library.passages.list_section("AAPL", 2025, "Item 8, Note 2")
    assert passages and passages[0].evidence_id == "AAPL-FY2025-I8N2-0000"
    for section in sections:
        for passage in library.passages.list_section("AAPL", 2025, section):
            assert re.match(EVIDENCE_ID_PATTERN, passage.evidence_id)
            assert passage.filing_url == FY2025_URL  # US-7.1 AC5
    other_year = library.passages.list_section("AAPL", 2024, "Item 1")
    assert other_year and other_year[0].fiscal_year == 2024


def test_neighbours_are_read_back(library: SampleLibrary) -> None:
    [first] = library.passages.list_section("AAPL", 2025, "Item 7")[:1]
    before, _after = library.passages.neighbours(first.evidence_id)
    assert before is None


def test_figures_are_read_back_with_their_source(library: SampleLibrary) -> None:
    found = library.figures.find("AAPL", "net_income", [2025])
    assert {f.figure_id: f.value for f in found} == {
        "AAPL-FIG-NETINC-FY2024-R2025": Decimal("93700000000"),
        "AAPL-FIG-NETINC-FY2025-R2025": Decimal("101050000000"),
    }
    assert all(re.match(FIGURE_ID_PATTERN, f.figure_id) for f in found)
    assert library.figures.list_line_items()[0] == "revenue"


def test_index_search_stays_in_the_selected_company_and_year(library: SampleLibrary) -> None:
    found = library.index.search("customer concentration", "AAPL", 2024, top_k=50)
    assert found and all(p.fiscal_year == 2024 and p.ticker == "AAPL" for p in found)
    stored = {p.evidence_id for s in library.passages.list_sections("AAPL", 2024)
              for p in library.passages.list_section("AAPL", 2024, s)}  # fmt: skip
    assert {p.evidence_id for p in found} == stored
    assert library.info.embedding_model() == "openai.text-embedding-3-large"


def test_every_request_sends_the_contact_string(library: SampleLibrary) -> None:
    assert len(library.mock.requests) == 5
    assert {r.headers["User-Agent"] for r in library.mock.requests} == {
        library.settings.sec_user_agent
    }
    assert all(r.url.host in {"www.sec.gov", "data.sec.gov"} for r in library.mock.requests)


def test_a_second_run_downloads_and_embeds_nothing(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    embeddings = make_fake_embeddings()
    ingest_sample(settings, embeddings)
    report, mock = ingest_sample(settings, embeddings)
    assert mock.requests == []
    assert report.companies[0].embedded == 0


def test_a_changed_embedding_model_rebuilds_the_index(tmp_path: Path) -> None:
    ingest_sample(make_settings(tmp_path))
    changed = make_settings(tmp_path, embedding_backend="local")
    report, _ = ingest_sample(changed)
    assert report.companies[0].embedded == report.companies[0].passages
    assert report.embedding_model == "chroma-default:all-MiniLM-L6-v2"


def test_a_failing_company_does_not_stop_the_others(tmp_path: Path) -> None:
    from reporttrace.ingestion.cli import run

    settings = make_settings(tmp_path)
    mock = sec_mock_transport(sample_routes())
    with mock.client() as client:
        report = run(
            settings,
            ["MSFT", "AAPL"],
            2,
            http=client,
            embeddings=make_fake_embeddings(),
            edgar_options={"sleep": lambda _s: None},
        )
    assert not report.succeeded
    msft, aapl = report.companies
    assert msft.error is not None and "not listed" in msft.error
    assert aapl.error is None
    connection = open_library(settings.library_path, read_only=True)
    assert PassageStore(connection).list_sections("AAPL", 2025)
    connection.close()


def test_a_company_failing_half_way_is_rolled_back(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    ingest_sample(settings)
    broken = tmp_path / "data" / "raw" / "AAPL" / "companyfacts.json"
    broken.write_text("not json", encoding="utf-8")
    report, _ = ingest_sample(settings)
    assert report.companies[0].error is not None
    connection = open_library(settings.library_path, read_only=True)
    assert PassageStore(connection).list_sections("AAPL", 2025)  # the old rows are kept
    connection.close()
