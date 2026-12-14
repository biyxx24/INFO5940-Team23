"""Opening the library file and its schema."""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    ticker TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    cik TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS filings (
    accession_number TEXT PRIMARY KEY,
    ticker TEXT NOT NULL REFERENCES companies(ticker),
    fiscal_year INTEGER NOT NULL,
    label TEXT NOT NULL,
    period_end TEXT NOT NULL,
    filed_on TEXT NOT NULL,
    filing_url TEXT NOT NULL,
    UNIQUE (ticker, fiscal_year)
);
CREATE TABLE IF NOT EXISTS sections (
    ticker TEXT NOT NULL,
    fiscal_year INTEGER NOT NULL,
    section TEXT NOT NULL,
    title TEXT NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (ticker, fiscal_year, section)
);
CREATE TABLE IF NOT EXISTS passages (
    evidence_id TEXT PRIMARY KEY,
    ticker TEXT NOT NULL,
    fiscal_year INTEGER NOT NULL,
    section TEXT NOT NULL,
    position INTEGER NOT NULL,
    text TEXT NOT NULL,
    filing_url TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS passages_by_section
    ON passages (ticker, fiscal_year, section, position);
CREATE TABLE IF NOT EXISTS figures (
    figure_id TEXT PRIMARY KEY,
    ticker TEXT NOT NULL,
    line_item TEXT NOT NULL,
    filed_label TEXT NOT NULL,
    fiscal_year INTEGER NOT NULL,
    period_start TEXT,
    period_end TEXT NOT NULL,
    value TEXT NOT NULL,
    unit TEXT NOT NULL,
    source_fiscal_year INTEGER NOT NULL,
    filing_url TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS figures_by_item ON figures (ticker, line_item);
CREATE TABLE IF NOT EXISTS line_items (
    key TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    label TEXT NOT NULL,
    unit TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS library_info (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class LibraryNotFoundError(FileNotFoundError):
    """Raised when the library file does not exist yet."""


def open_library(path: Path, *, read_only: bool) -> sqlite3.Connection:
    """Open the library file; ``read_only=True`` for the backend (NFR-3.7).

    The read-only connection may be used from several threads, because FastAPI runs plain
    ``def`` endpoints in a thread pool and the connection is never written.
    """
    if read_only:
        if not path.exists():
            raise LibraryNotFoundError(
                f"The library {path} does not exist. Build it with `uv run reporttrace-ingest`."
            )
        uri = path.resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, check_same_thread=False)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row
    return connection


def create_schema(connection: sqlite3.Connection) -> None:
    """Create the tables if they do not exist."""
    connection.executescript(SCHEMA)


def to_date(text: str) -> date:
    """Read an ISO date stored as text."""
    return date.fromisoformat(text)
