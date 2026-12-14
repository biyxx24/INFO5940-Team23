"""The ``reporttrace-ingest`` command (FR-1.1, FR-1.9)."""

from __future__ import annotations

import argparse
import logging
import re
import sys
from collections.abc import Callable
from pathlib import Path

import httpx
from langchain_core.embeddings import Embeddings

from reporttrace.agent.models import build_embeddings, embedding_model_name
from reporttrace.domain import TICKER_PATTERN
from reporttrace.ingestion.edgar import EdgarClient
from reporttrace.ingestion.figures import FigureMapper, load_line_item_map
from reporttrace.ingestion.parser import TenKParser
from reporttrace.ingestion.pipeline import IngestionReport, IngestionService
from reporttrace.ingestion.splitter import PassageSplitter
from reporttrace.settings import Settings, SettingsError, load_settings
from reporttrace.storage.database import create_schema, open_library
from reporttrace.storage.library_info import LibraryInfoStore
from reporttrace.storage.vectors import IndexWriter
from reporttrace.storage.writers import LibraryWriter

DEMO_TICKERS = ["AAPL", "MSFT", "NVDA", "AMZN", "WMT", "COST", "KO", "NKE", "TSLA", "PFE"]
SUMMARY_FILE = "ingestion_summary.json"


def _ticker(value: str) -> str:
    ticker = value.strip().upper()
    if not re.match(TICKER_PATTERN, ticker):
        raise argparse.ArgumentTypeError(f"{value!r} is not a ticker of 1 to 5 letters")
    return ticker


def _years(value: str) -> int:
    years = int(value)
    if not 1 <= years <= 10:
        raise argparse.ArgumentTypeError("--years must be between 1 and 10")
    return years


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Read the command-line arguments (BR-U1-32)."""
    parser = argparse.ArgumentParser(
        prog="reporttrace-ingest",
        description="Download 10-K filings from SEC EDGAR and build the report library.",
    )
    parser.add_argument("--tickers", nargs="+", type=_ticker, default=DEMO_TICKERS)
    parser.add_argument("--years", type=_years, default=3)
    parser.add_argument("--verbose", action="store_true", help="Show progress messages")
    args = parser.parse_args(argv)
    args.tickers = list(dict.fromkeys(args.tickers))
    return args


def run(
    settings: Settings,
    tickers: list[str],
    years: int,
    *,
    http: httpx.Client | None = None,
    embeddings: Embeddings | None = None,
    edgar_options: dict[str, object] | None = None,
) -> IngestionReport:
    """Build the library with the given settings; tests pass a mock client and fake embeddings."""
    connection = open_library(settings.library_path, read_only=False)
    create_schema(connection)
    stored_model = LibraryInfoStore(connection).embedding_model()
    client = http if http is not None else httpx.Client(follow_redirects=True)
    try:
        edgar = EdgarClient(
            client,
            settings.sec_user_agent,
            settings.raw_dir,
            **(edgar_options or {}),  # type: ignore[arg-type]
        )
        line_items = load_line_item_map()
        service = IngestionService(
            edgar=edgar,
            parser=TenKParser(),
            splitter=PassageSplitter(),
            mapper=FigureMapper(line_items),
            writer=LibraryWriter(connection),
            index_writer=IndexWriter(
                settings.chroma_dir,
                embeddings if embeddings is not None else build_embeddings(settings),
            ),
            embedding_model=embedding_model_name(settings),
            line_items=line_items,
            stored_embedding_model=stored_model,
        )
        report = service.ingest(tickers, years)
    finally:
        if http is None:
            client.close()
        connection.close()
    save_summary(report, settings.logs_dir)
    return report


def save_summary(report: IngestionReport, logs_dir: Path) -> Path:
    """Save the summary to data/logs/ingestion_summary.json (FR-1.9)."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    path = logs_dir / SUMMARY_FILE
    path.write_text(report.to_json(), encoding="utf-8")
    return path


def main(
    argv: list[str] | None = None,
    *,
    settings_loader: Callable[[], Settings] = load_settings,
) -> int:
    """Entry point of reporttrace-ingest."""
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        settings = settings_loader()
    except SettingsError as error:
        print(error, file=sys.stderr)
        return 2
    report = run(settings, args.tickers, args.years)
    print(report.to_text())
    print(f"\nSummary saved to {settings.logs_dir / SUMMARY_FILE}")
    return 0 if report.succeeded else 1
