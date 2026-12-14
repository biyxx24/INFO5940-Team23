import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from reporttrace.domain import Company
from reporttrace.ingestion.edgar import (
    COMPANY_FACTS_URL,
    SUBMISSIONS_URL,
    TICKERS_URL,
    EdgarClient,
    EdgarError,
    filing_url,
    fiscal_year_from_period_end,
)
from tests.fakes.http import SecMock, sec_mock_transport
from tests.fakes.library import FY2025_URL, sample_routes

AGENT = "ReportTrace tests test@example.test"
COMPANY = Company("AAPL", "Sample Company Inc.", "0000320193")


def _client(mock: SecMock, tmp_path: Path, sleeps: list[float] | None = None) -> EdgarClient:
    record = sleeps if sleeps is not None else []
    return EdgarClient(mock.client(), AGENT, tmp_path / "raw", sleep=record.append)


def test_every_request_sends_the_contact_string(tmp_path: Path) -> None:
    mock = sec_mock_transport(sample_routes())
    client = _client(mock, tmp_path)
    client.get_company("AAPL")
    client.list_annual_reports(COMPANY, 2)
    client.download_company_facts(COMPANY.cik, "AAPL")
    assert len(mock.requests) == 3
    assert all(r.headers["User-Agent"] == AGENT for r in mock.requests)


def test_downloaded_files_are_not_downloaded_again(tmp_path: Path) -> None:
    mock = sec_mock_transport(sample_routes())
    first = _client(mock, tmp_path)
    assert first.get_company("AAPL") == COMPANY
    [latest] = first.list_annual_reports(COMPANY, 1)
    path = first.download_report(latest)
    assert path.parent == tmp_path / "raw" / "AAPL"
    count = len(mock.requests)
    second = _client(mock, tmp_path)
    second.get_company("AAPL")
    second.download_report(latest)
    assert len(mock.requests) == count
    assert second.requests_made == 0


def test_annual_reports_are_10k_only_newest_first(tmp_path: Path) -> None:
    client = _client(sec_mock_transport(sample_routes()), tmp_path)
    filings = client.list_annual_reports(COMPANY, 5)
    assert [f.period_end for f in filings] == [
        date(2025, 9, 27),
        date(2024, 9, 28),
        date(2023, 9, 30),
    ]
    assert filings[0].accession_number == "0000320193-25-000079"
    assert filings[0].filing_url == FY2025_URL
    assert filings[1].accession_number == "0000320193-24-000123"  # the 10-K/A is skipped
    assert len(client.list_annual_reports(COMPANY, 2)) == 2


def test_unknown_ticker_and_missing_file_raise_edgar_error(tmp_path: Path) -> None:
    routes = sample_routes()
    del routes[COMPANY_FACTS_URL.format(cik=COMPANY.cik)]
    client = _client(sec_mock_transport(routes), tmp_path)
    with pytest.raises(EdgarError, match="not listed"):
        client.get_company("ZZZZ")
    with pytest.raises(EdgarError, match="404"):
        client.download_company_facts(COMPANY.cik, "AAPL")


def test_company_without_10k_raises(tmp_path: Path) -> None:
    routes = sample_routes()
    routes[SUBMISSIONS_URL.format(cik=COMPANY.cik)] = {"filings": {"recent": {"form": ["8-K"]}}}
    with pytest.raises(EdgarError, match="no 10-K"):
        _client(sec_mock_transport(routes), tmp_path).list_annual_reports(COMPANY, 3)


def test_server_errors_are_retried_with_waits(tmp_path: Path) -> None:
    answers = iter([503, 429, 200])

    def handler(request: httpx.Request) -> httpx.Response:
        status = next(answers)
        body = json.dumps({"0": {"cik_str": 1, "ticker": "ABC", "title": "ABC"}})
        return httpx.Response(status, content=body.encode() if status == 200 else b"")

    sleeps: list[float] = []
    client = EdgarClient(
        httpx.Client(transport=httpx.MockTransport(handler)), AGENT, tmp_path, sleep=sleeps.append
    )
    assert client.get_cik("ABC") == "0000000001"
    assert 1.0 in sleeps and 2.0 in sleeps


def test_errors_after_the_retries_are_reported(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    client = EdgarClient(
        httpx.Client(transport=httpx.MockTransport(handler)), AGENT, tmp_path, sleep=lambda s: None
    )
    with pytest.raises(EdgarError, match="Could not download"):
        client.get_company("ABC")


def test_requests_are_spaced_to_the_fair_access_limit(tmp_path: Path) -> None:
    times = iter([0.0, 0.02, 0.1])
    sleeps: list[float] = []
    mock = sec_mock_transport(sample_routes())
    client = EdgarClient(
        mock.client(), AGENT, tmp_path, 10.0, sleep=sleeps.append, clock=lambda: next(times)
    )
    client.get_company("AAPL")
    client.download_company_facts(COMPANY.cik, "AAPL")
    assert sleeps == [pytest.approx(0.08)]


def test_bad_json_is_reported_and_not_kept(tmp_path: Path) -> None:
    client = _client(sec_mock_transport({TICKERS_URL: "<html>blocked</html>"}), tmp_path)
    with pytest.raises(EdgarError, match="JSON"):
        client.get_company("AAPL")
    assert not (tmp_path / "raw" / "company_tickers.json").exists()


def test_filing_url_and_fallback_fiscal_year() -> None:
    assert filing_url("0000320193", "0000320193-25-000079", "a.htm") == (
        "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/a.htm"
    )
    assert fiscal_year_from_period_end(date(2025, 1, 31)) == 2025
    assert fiscal_year_from_period_end(date(2025, 1, 3)) == 2024
    assert fiscal_year_from_period_end(date(2024, 9, 28)) == 2024


def test_company_name_comes_from_submissions(tmp_path: Path) -> None:
    client = _client(sec_mock_transport(sample_routes()), tmp_path)
    assert client.company_name(COMPANY) == "Sample Company Inc."
