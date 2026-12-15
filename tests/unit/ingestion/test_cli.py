from pathlib import Path

import pytest

from reporttrace.ingestion import cli
from reporttrace.ingestion.pipeline import CompanyReport, IngestionReport
from reporttrace.settings import Settings, SettingsError
from tests.conftest import make_settings


def _report(error: str | None) -> IngestionReport:
    company = CompanyReport("AAPL", ["FY2025 (ended Sep 27, 2025)"], {}, {}, [], error)
    return IngestionReport([company], "model-x")


def test_defaults_are_the_ten_demo_companies_and_three_years() -> None:
    args = cli.parse_args([])
    assert args.tickers == cli.DEMO_TICKERS
    assert len(args.tickers) == 10
    assert args.years == 3


def test_tickers_are_upper_cased_and_deduplicated() -> None:
    args = cli.parse_args(["--tickers", "aapl", "msft", "AAPL", "--years", "2"])
    assert args.tickers == ["AAPL", "MSFT"]
    assert args.years == 2


@pytest.mark.parametrize("argv", [["--tickers", "BRK.B"], ["--years", "0"], ["--years", "11"]])
def test_bad_arguments_are_rejected(argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        cli.parse_args(argv)


def test_missing_settings_exit_with_code_2(capsys: pytest.CaptureFixture[str]) -> None:
    def loader() -> Settings:
        raise SettingsError("Invalid settings: SEC_USER_AGENT is missing")

    assert cli.main(["--tickers", "AAPL"], settings_loader=loader) == 2
    assert "SEC_USER_AGENT" in capsys.readouterr().err


@pytest.mark.parametrize(("error", "code"), [(None, 0), ("EdgarError: boom", 1)])
def test_exit_code_follows_the_run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    error: str | None,
    code: int,
) -> None:
    settings = make_settings(tmp_path)
    monkeypatch.setattr(cli, "run", lambda s, tickers, years: _report(error))
    assert cli.main(["--tickers", "AAPL"], settings_loader=lambda: settings) == code
    out = capsys.readouterr().out
    assert "AAPL" in out and "Summary saved" in out


def test_summary_text_shows_failures_and_unrecognised_items() -> None:
    ok = CompanyReport(
        "AAPL",
        ["FY2025 (ended Sep 27, 2025)"],
        {"FY2025 (ended Sep 27, 2025)": ["Item 1", "Item 8", "Item 8, Note 1"]},
        {"FY2025 (ended Sep 27, 2025)": 0.25},
        ["gross_profit: FY2025"],
        None,
        missing_items={"FY2025 (ended Sep 27, 2025)": ["Item 1A", "Item 7"]},
    )
    failed = CompanyReport("TSLA", [], {}, {}, [], "EdgarError: status 403")
    text = IngestionReport([ok, failed], "model-x").to_text()
    assert "2 items, 1 notes, 25% of text under Other" in text
    assert "NOT RECOGNISED: Item 1A, Item 7" in text
    assert "gross_profit: FY2025" in text
    assert "TSLA: FAILED - EdgarError: status 403" in text
    assert "Failed companies: TSLA" in text
