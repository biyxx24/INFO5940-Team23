"""Paths to the invented sample report files (BR-U0-27, BR-U0-28)."""

from __future__ import annotations

from pathlib import Path

_HERE = Path(__file__).parent


def sample_10k_path(fiscal_year: int = 2025) -> Path:
    """Return the sample 10-K web page of the given fiscal year (2024 or 2025)."""
    return _HERE / f"sample_10k_fy{fiscal_year}.html"


def sample_companyfacts_path() -> Path:
    """Return the sample financial data file in the SEC companyfacts format."""
    return _HERE / "sample_companyfacts.json"


def sample_submissions_path() -> Path:
    """Return the sample EDGAR submissions file that lists the two sample 10-K filings."""
    return _HERE / "sample_submissions.json"
