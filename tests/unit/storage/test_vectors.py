from dataclasses import replace
from datetime import date
from pathlib import Path

from reporttrace.domain import Filing, Passage
from reporttrace.storage.vectors import IndexWriter, PassageIndex
from tests.fakes.embeddings import make_fake_embeddings

URL = "https://www.sec.gov/a.htm"


def _filing(ticker: str, year: int) -> Filing:
    return Filing(f"{ticker}-{year}", ticker, year, date(year, 6, 30), date(year, 8, 1), URL)


def _passages(ticker: str, year: int, count: int = 3) -> list[Passage]:
    return [
        Passage(f"{ticker}-FY{year}-ITEM7-{i:04d}", ticker, year, "Item 7", i, f"text {i}", URL)
        for i in range(count)
    ]


def test_each_filing_is_embedded_once(tmp_path: Path) -> None:
    writer = IndexWriter(tmp_path / "chroma", make_fake_embeddings())
    assert writer.replace_filing(_filing("ABC", 2025), _passages("ABC", 2025)) == 3
    assert writer.replace_filing(_filing("ABC", 2025), _passages("ABC", 2025)) == 0
    changed = _passages("ABC", 2025, 2)
    changed[0] = replace(changed[0], text="new text")
    assert writer.replace_filing(_filing("ABC", 2025), changed) == 2
    assert PassageIndex(tmp_path / "chroma", make_fake_embeddings()).count() == 2


def test_search_is_filtered_on_company_and_year(tmp_path: Path) -> None:
    embeddings = make_fake_embeddings()
    writer = IndexWriter(tmp_path / "chroma", embeddings)
    for ticker, year in (("ABC", 2024), ("ABC", 2025), ("XYZ", 2025)):
        writer.replace_filing(_filing(ticker, year), _passages(ticker, year))
    found = PassageIndex(tmp_path / "chroma", embeddings).search("text 1", "ABC", 2025, top_k=10)
    assert len(found) == 3
    assert {(p.ticker, p.fiscal_year) for p in found} == {("ABC", 2025)}
    assert all(p.filing_url == URL and p.section == "Item 7" for p in found)
    assert {p.position for p in found} == {0, 1, 2}


def test_retain_years_and_reset(tmp_path: Path) -> None:
    writer = IndexWriter(tmp_path / "chroma", make_fake_embeddings())
    writer.replace_filing(_filing("ABC", 2022), _passages("ABC", 2022))
    writer.replace_filing(_filing("ABC", 2025), _passages("ABC", 2025))
    assert writer.retain_years("ABC", [2025]) == 3
    index = PassageIndex(tmp_path / "chroma", make_fake_embeddings())
    assert index.count() == 3
    writer.reset()
    assert PassageIndex(tmp_path / "chroma", make_fake_embeddings()).count() == 0
