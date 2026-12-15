"""Build a small library in ``tmp_path`` from the invented sample report (U1).

The real ingestion runs on the sample files through ``httpx.MockTransport`` with fake
embeddings, so later units test against the same library code that the product uses.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from langchain_core.embeddings import Embeddings

from reporttrace.ingestion.cli import run
from reporttrace.ingestion.edgar import COMPANY_FACTS_URL, SUBMISSIONS_URL, TICKERS_URL
from reporttrace.ingestion.pipeline import IngestionReport
from reporttrace.settings import Settings
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.database import open_library
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.library_info import LibraryInfoStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.vectors import PassageIndex
from tests.conftest import make_settings
from tests.fakes.embeddings import make_fake_embeddings
from tests.fakes.http import Body, SecMock, sec_mock_transport
from tests.fakes.sample_report import (
    sample_10k_path,
    sample_companyfacts_path,
    sample_submissions_path,
)

SAMPLE_TICKER = "AAPL"
SAMPLE_CIK = "0000320193"
SAMPLE_YEARS = [2024, 2025]
FY2025_URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm"
FY2024_URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm"


def sample_routes() -> dict[str, Body]:
    """Return the SEC addresses of the sample company and the sample files they return."""
    return {
        TICKERS_URL: {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Sample Company Inc."}},
        SUBMISSIONS_URL.format(cik=SAMPLE_CIK): sample_submissions_path().read_bytes(),
        COMPANY_FACTS_URL.format(cik=SAMPLE_CIK): sample_companyfacts_path().read_bytes(),
        FY2025_URL: sample_10k_path(2025).read_bytes(),
        FY2024_URL: sample_10k_path(2024).read_bytes(),
    }


@dataclass
class SampleLibrary:
    """An ingested sample library with its read-only stores."""

    settings: Settings
    report: IngestionReport
    mock: SecMock
    connection: sqlite3.Connection
    companies: CompanyStore
    passages: PassageStore
    figures: FigureStore
    info: LibraryInfoStore
    index: PassageIndex

    def close(self) -> None:
        self.connection.close()


def ingest_sample(
    settings: Settings, embeddings: Embeddings | None = None, mock: SecMock | None = None
) -> tuple[IngestionReport, SecMock]:
    """Run the real ingestion on the sample company (two fiscal years)."""
    mock = mock or sec_mock_transport(sample_routes())
    with mock.client() as client:
        report = run(
            settings,
            [SAMPLE_TICKER],
            2,
            http=client,
            embeddings=embeddings or make_fake_embeddings(),
            edgar_options={"sleep": lambda _seconds: None},
        )
    return report, mock


def build_sample_library(tmp_path: Path, embeddings: Embeddings | None = None) -> SampleLibrary:
    """Build the sample library in ``tmp_path`` and open it read-only, as the backend does."""
    settings = make_settings(tmp_path)
    embeddings = embeddings or make_fake_embeddings()
    report, mock = ingest_sample(settings, embeddings)
    connection = open_library(settings.library_path, read_only=True)
    return SampleLibrary(
        settings=settings,
        report=report,
        mock=mock,
        connection=connection,
        companies=CompanyStore(connection),
        passages=PassageStore(connection),
        figures=FigureStore(connection),
        info=LibraryInfoStore(connection),
        index=PassageIndex(settings.chroma_dir, embeddings),
    )
