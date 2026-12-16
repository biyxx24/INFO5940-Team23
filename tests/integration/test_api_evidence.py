"""Sources, reports, and document pages over HTTP (U4): IT-A-20 to IT-A-29."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from reporttrace.domain import Figure
from tests.fakes.u4 import Backend, ReportSpec, sample_backend, write_library, written_backend

ITEM7_25 = "AAPL-FY2025-ITEM7-0000"
ITEM7_24 = "AAPL-FY2024-ITEM7-0000"
REV_24_IN_25 = "AAPL-FIG-REV-FY2024-R2025"
REV_24_IN_24 = "AAPL-FIG-REV-FY2024-R2024"

STATEMENT = (
    "Consolidated statements (in millions, except per share amounts)\n"
    "2030 2029\n"
    "Total revenues 1,250 1,100\n"
    "Other revenues 1,250 90\n"
    "Net income 300 250\n"
)
NOTES = ("First note about leases.", "Second note about taxes.", "Third note about Sales.")


def _revenue(value: str, year: int = 2030, source: int = 2030) -> Figure:
    return Figure(
        figure_id=f"QQQ-FIG-REV-FY{year}-R{source}",
        ticker="QQQ",
        line_item="revenue",
        filed_label="Total revenues",
        fiscal_year=year,
        period_start=date(year, 1, 1),
        period_end=date(year, 12, 31),
        value=Decimal(value),
        unit="USD",
        source_fiscal_year=source,
        filing_url=f"https://www.sec.gov/Archives/QQQ/{source}",
    )


@pytest.fixture(scope="module")
def sample(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Backend]:
    kit = sample_backend(Path(tmp_path_factory.mktemp("sample")))
    yield kit
    kit.close()


@pytest.fixture(scope="module")
def written(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Backend]:
    """A library with two companies; one report has a statement and a section of three
    passages."""
    tmp_path = Path(tmp_path_factory.mktemp("written"))
    reports = [
        ReportSpec(
            "QQQ",
            "Test Company",
            2030,
            sections=(
                ("Item 7", "Discussion", ("Sales rose. The sales team grew.",)),
                ("Item 8", "Financial Statements", (STATEMENT,)),
                ("Item 8, Note 1", "Notes", NOTES),
                ("Item 9", "Nothing here", ()),
            ),
        ),
        ReportSpec("QQQ", "Test Company", 2029, sections=(("Item 7", "Discussion", ("Old.",)),)),
        ReportSpec("RRR", "Other Company", 2030, sections=(("Item 7", "Discussion", ("Sales.",)),)),
    ]
    figures = [
        _revenue("1250000000"),
        _revenue("1100000000", year=2029),
        _revenue("1100000000", year=2029, source=2029),
        _revenue("777000000", year=2028),
    ]
    kit = written_backend(write_library(tmp_path, reports, figures), tmp_path)
    yield kit
    kit.close()


def _error(answer: object) -> tuple[int, str]:
    return answer.status_code, answer.json()["error"]["code"]  # type: ignore[attr-defined]


# --- IT-A-20 to IT-A-22 ---------------------------------------------------------------------


def test_it_a_20_evidence_is_returned_with_what_the_card_shows(sample: Backend) -> None:
    """IT-A-20: the company, the label of the year, the section with its title, the text,
    and the filing URL."""
    stored = sample.library.passages.get(ITEM7_25)
    assert stored is not None

    answer = sample.client.get(f"/api/evidence/{ITEM7_25}")

    assert answer.status_code == 200
    assert answer.json() == {
        "evidence_id": ITEM7_25,
        "ticker": "AAPL",
        "company_name": sample.library.companies.get_company("AAPL").name,
        "fiscal_year": 2025,
        "fiscal_year_label": "FY2025 (ended Sep 27, 2025)",
        "period_end": "2025-09-27",
        "section": "Item 7",
        "section_title": dict(sample.library.passages.list_section_titles("AAPL", 2025))["Item 7"],
        "position": 0,
        "text": stored.text,
        "filing_url": stored.filing_url,
    }
    assert answer.json()["filing_url"].startswith("https://www.sec.gov/")


def test_it_a_21_unknown_evidence_is_not_found_and_a_wrong_form_is_not_valid(
    sample: Backend,
) -> None:
    """IT-A-21."""
    for path in ("/api/evidence/AAPL-FY2025-ITEM7-9999", "/api/evidence/ZZZZ-FY2025-ITEM7-0000"):
        for suffix in ("", "/context"):
            answer = sample.client.get(path + suffix)
            assert _error(answer) == (404, "EVIDENCE_NOT_FOUND")
            assert answer.json()["error"]["message"] == "Evidence not found."
    for bad in ("not-an-id", "aapl-FY2025-ITEM7-0000", "AAPL-FY25-ITEM7-0000", REV_24_IN_25):
        assert _error(sample.client.get(f"/api/evidence/{bad}")) == (422, "VALIDATION_ERROR")
        assert _error(sample.client.get(f"/api/evidence/{bad}/context")) == (
            422,
            "VALIDATION_ERROR",
        )


def test_it_a_22_context_is_the_passage_before_and_the_passage_after(written: Backend) -> None:
    """IT-A-22: the first passage of a section has none before, the last none after; the
    neighbours never come from another section."""
    ids = [written.library.id_of("QQQ", 2030, "Item 8, Note 1", n) for n in range(3)]
    contexts = [written.client.get(f"/api/evidence/{i}/context").json() for i in ids]

    assert [c["evidence_id"] for c in contexts] == ids
    assert contexts[0]["before"] is None
    assert contexts[0]["after"] == {
        "evidence_id": ids[1],
        "section": "Item 8, Note 1",
        "position": 1,
        "text": NOTES[1],
    }
    assert (contexts[1]["before"]["text"], contexts[1]["after"]["text"]) == (NOTES[0], NOTES[2])
    assert contexts[2]["before"]["evidence_id"] == ids[1]
    assert contexts[2]["after"] is None
    # A section of one passage has no neighbour, although the report goes on.
    alone = written.client.get(
        f"/api/evidence/{written.library.id_of('QQQ', 2030, 'Item 8')}/context"
    ).json()
    assert alone["before"] is None and alone["after"] is None


# --- IT-A-23, IT-A-24 -----------------------------------------------------------------------


def test_it_a_23_a_figure_is_returned_as_filed_with_its_source_report(sample: Backend) -> None:
    """IT-A-23: for a figure of an earlier year filed in a later report the source report is
    the later one."""
    stored = sample.library.figures.get(REV_24_IN_25)
    assert stored is not None and stored.source_fiscal_year == 2025

    answer = sample.client.get(f"/api/figures/{REV_24_IN_25}")

    assert answer.status_code == 200
    assert answer.json() == {
        "figure_id": REV_24_IN_25,
        "ticker": "AAPL",
        "company_name": sample.library.companies.get_company("AAPL").name,
        "line_item": "revenue",
        "line_item_label": sample.library.figures.line_item_labels()["revenue"],
        "filed_label": stored.filed_label,
        "fiscal_year": 2024,
        "fiscal_year_label": "FY2024 (ended Sep 28, 2024)",
        "period_start": "2023-10-01",
        "period_end": "2024-09-28",
        "value": "391035000000",
        "value_text": "391,035,000,000",
        "unit": "USD",
        "source_fiscal_year": 2025,
        "source_report_label": "FY2025 (ended Sep 27, 2025)",
        "filing_url": stored.filing_url,
    }
    own = sample.client.get(f"/api/figures/{REV_24_IN_24}").json()
    assert (own["source_fiscal_year"], own["source_report_label"]) == (
        2024,
        "FY2024 (ended Sep 28, 2024)",
    )
    assert own["value"] == answer.json()["value"]
    assert own["filing_url"] != answer.json()["filing_url"]


def test_it_a_23_a_year_without_a_report_in_the_library_has_no_label(written: Backend) -> None:
    """The figure of a year whose own report is not in the library still has its card."""
    body = written.client.get("/api/figures/QQQ-FIG-REV-FY2028-R2030").json()

    assert body["fiscal_year"] == 2028 and body["fiscal_year_label"] is None
    assert body["source_report_label"] == "FY2030"
    assert (body["value"], body["value_text"]) == ("777000000", "777,000,000")


def test_it_a_24_an_unknown_figure_is_not_found_and_a_wrong_form_is_not_valid(
    sample: Backend,
) -> None:
    """IT-A-24."""
    for suffix in ("", "/location"):
        answer = sample.client.get(f"/api/figures/AAPL-FIG-REV-FY1999-R1999{suffix}")
        assert _error(answer) == (404, "FIGURE_NOT_FOUND")
        assert answer.json()["error"]["message"] == "Figure not found."
        for bad in ("AAPL-FY2024-REV-FY2025", "CALC-001", ITEM7_25, "aapl-FIG-REV-FY2024-R2025"):
            assert _error(sample.client.get(f"/api/figures/{bad}{suffix}")) == (
                422,
                "VALIDATION_ERROR",
            )


# --- IT-A-25, IT-A-26 -----------------------------------------------------------------------


def test_it_a_25_a_report_is_returned_with_its_facts_and_its_sections_in_order(
    sample: Backend,
) -> None:
    """IT-A-25."""
    filing = sample.library.companies.get_filing("AAPL", 2025)
    assert filing is not None

    body = sample.client.get("/api/reports/AAPL/2025").json()

    facts = {key: value for key, value in body.items() if key != "sections"}
    assert facts == {
        "ticker": "AAPL",
        "company_name": sample.library.companies.get_company("AAPL").name,
        "fiscal_year": 2025,
        "fiscal_year_label": "FY2025 (ended Sep 27, 2025)",
        "period_end": filing.period_end.isoformat(),
        "filed_on": filing.filed_on.isoformat(),
        "accession_number": filing.accession_number,
        "filing_url": filing.filing_url,
        "form": "10-K",
        "passage_count": sum(section["passage_count"] for section in body["sections"]),
    }
    stored = sample.library.passages.list_section_titles("AAPL", 2025)
    assert [(s["section"], s["title"]) for s in body["sections"]] == [
        (label, title) for label, title in stored
    ]
    assert [s["index"] for s in body["sections"]] == list(range(1, len(stored) + 1))
    for section in body["sections"]:
        first = sample.library.passages.list_section("AAPL", 2025, section["section"])[0]
        assert section["first_evidence_id"] == first.evidence_id


def test_it_a_25_a_section_without_passages_is_left_out(written: Backend) -> None:
    """Only sections with text are listed, numbered without a gap."""
    body = written.client.get("/api/reports/QQQ/2030").json()

    assert [(s["index"], s["section"], s["passage_count"]) for s in body["sections"]] == [
        (1, "Item 7", 1),
        (2, "Item 8", 1),
        (3, "Item 8, Note 1", 3),
    ]
    assert body["passage_count"] == 5


def test_it_a_26_an_unknown_company_and_a_year_without_a_report(sample: Backend) -> None:
    """IT-A-26: for the report, the document, and the search."""
    for suffix in ("", "/document", "/search?q=sales"):
        assert _error(sample.client.get(f"/api/reports/ZZZZ/2025{suffix}")) == (
            404,
            "TICKER_NOT_FOUND",
        )
        assert _error(sample.client.get(f"/api/reports/AAPL/2023{suffix}")) == (
            404,
            "YEAR_NOT_AVAILABLE",
        )
        for bad in ("aapl/2025", "AAPL/1989", "AAPL/2101", "AAPL/twenty", "TOOLONG/2025"):
            assert _error(sample.client.get(f"/api/reports/{bad}{suffix}")) == (
                422,
                "VALIDATION_ERROR",
            )


# --- IT-A-27 --------------------------------------------------------------------------------


def test_it_a_27_the_document_is_the_page_of_one_report(sample: Backend) -> None:
    """IT-A-27: an HTML page of stored text only, that nothing can frame but the page of
    ReportTrace."""
    answer = sample.client.get("/api/reports/AAPL/2025/document")

    assert answer.status_code == 200
    assert answer.headers["content-type"].startswith("text/html")
    policy = answer.headers["content-security-policy"]
    port = sample.runtime.settings.page_port
    assert "default-src 'none'" in policy and "script-src" not in policy
    assert f"frame-ancestors http://127.0.0.1:{port} http://localhost:{port}" in policy
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert answer.headers["cache-control"] == "no-store"
    assert "<script" not in answer.text.lower() and "<mark" not in answer.text
    report = sample.client.get("/api/reports/AAPL/2025").json()
    for section in report["sections"]:
        assert f'id="p-{section["first_evidence_id"]}"' in answer.text
    assert ITEM7_24 not in answer.text


def test_it_a_27_a_mark_is_set_at_validated_positions(sample: Backend) -> None:
    """IT-A-27: with a mark the page marks exactly the stored characters."""
    stored = sample.library.passages.get(ITEM7_25)
    assert stored is not None
    start = stored.text.index("Net Sales")
    end = start + len("Net Sales")

    answer = sample.client.get(
        "/api/reports/AAPL/2025/document",
        params={"evidence_id": ITEM7_25, "mark": f"{start}-{end}", "n": 3},
    )

    assert answer.status_code == 200
    assert answer.text.count("<mark>") == 1
    assert "<mark>Net Sales</mark>" in answer.text
    assert f'<div class="passage target" id="p-{ITEM7_25}">' in answer.text
    assert answer.text.count('class="passage target"') == 1


def test_it_a_27_positions_and_ids_that_do_not_fit_are_refused(sample: Backend) -> None:
    """IT-A-27: positions outside the passage get 422; an evidence ID of another report
    gets 404."""
    stored = sample.library.passages.get(ITEM7_25)
    assert stored is not None
    length = len(stored.text)
    base = "/api/reports/AAPL/2025/document"

    def get(**params: object) -> tuple[int, str]:
        return _error(sample.client.get(base, params=params))

    not_valid = (422, "VALIDATION_ERROR")
    assert get(evidence_id=ITEM7_25, mark=f"0-{length + 1}") == not_valid
    assert get(evidence_id=ITEM7_25, mark=f"{length}-{length + 5}") == not_valid
    assert get(evidence_id=ITEM7_25, mark="9-9") == not_valid
    assert get(evidence_id=ITEM7_25, mark="12-4") == not_valid
    assert get(evidence_id=ITEM7_25, mark="-1-4") == not_valid
    assert get(evidence_id=ITEM7_25, mark="a-b") == not_valid
    assert get(evidence_id=ITEM7_25, row=f"0-{length + 1}") == not_valid
    assert get(evidence_id=ITEM7_25, row="10-20", cell="5-12") == not_valid
    assert get(evidence_id=ITEM7_25, cell="5-12") == not_valid
    assert get(mark="0-5") == not_valid
    assert get(row="0-5") == not_valid
    assert get(evidence_id="not-an-id") == not_valid
    assert get(zoom=95) == not_valid
    assert get(width="wide") == not_valid
    assert get(find="x") == not_valid
    assert get(evidence_id=ITEM7_24, mark="0-5") == (404, "EVIDENCE_NOT_FOUND")
    assert get(evidence_id=ITEM7_24) == (404, "EVIDENCE_NOT_FOUND")
    assert get(evidence_id="AAPL-FY2025-ITEM7-9999") == (404, "EVIDENCE_NOT_FOUND")
    whole = sample.client.get(base, params={"evidence_id": ITEM7_25, "mark": f"0-{length}"})
    assert whole.status_code == 200


# --- IT-A-28, IT-A-29 (priority 2) ----------------------------------------------------------


def test_it_a_28_a_figure_that_passes_the_checks_is_located(written: Backend) -> None:
    """IT-A-28: the row and the cell of the statement of the source report."""
    statement = written.library.id_of("QQQ", 2030, "Item 8")

    body = written.client.get("/api/figures/QQQ-FIG-REV-FY2030-R2030/location").json()

    assert body["located"] is True and body["places"] == 1
    assert (body["ticker"], body["fiscal_year"], body["evidence_id"]) == ("QQQ", 2030, statement)
    row, cell = body["row"], body["cell"]
    assert STATEMENT[row["start"] : row["end"]] == "Total revenues 1,250 1,100"
    assert STATEMENT[cell["start"] : cell["end"]] == "1,250"
    # The earlier year that the same report filed is found in its own column.
    earlier = written.client.get("/api/figures/QQQ-FIG-REV-FY2029-R2030/location").json()
    assert earlier["located"] is True and earlier["evidence_id"] == statement
    cell = earlier["cell"]
    assert STATEMENT[cell["start"] : cell["end"]] == "1,100"
    # The place is accepted by the document endpoint as it is.
    page = written.client.get(
        "/api/reports/QQQ/2030/document",
        params={
            "evidence_id": statement,
            "row": f"{row['start']}-{row['end']}",
            "cell": f"{cell['start']}-{cell['end']}",
        },
    )
    assert page.status_code == 200 and "<mark>1,100</mark>" in page.text


def test_it_a_28_a_figure_that_fails_a_check_is_not_located_and_keeps_its_card(
    written: Backend,
) -> None:
    """IT-A-28: ``located`` false without any place; the figure card is the same."""
    located_card = written.client.get("/api/figures/QQQ-FIG-REV-FY2030-R2030")
    for figure_id in ("QQQ-FIG-REV-FY2028-R2030", "QQQ-FIG-REV-FY2029-R2029"):
        body = written.client.get(f"/api/figures/{figure_id}/location").json()
        assert body == {
            "figure_id": figure_id,
            "located": False,
            "ticker": None,
            "fiscal_year": None,
            "evidence_id": None,
            "row": None,
            "cell": None,
            "places": 0,
        }
        card = written.client.get(f"/api/figures/{figure_id}")
        assert card.status_code == 200
        assert set(card.json()) == set(located_card.json())
        assert card.json()["filing_url"].startswith("https://www.sec.gov/")


def test_it_a_29_search_returns_the_hits_of_the_open_report_only(written: Backend) -> None:
    """IT-A-29: the case is ignored; no hit comes from another report or company."""
    body = written.client.get("/api/reports/QQQ/2030/search", params={"q": "sales"}).json()

    hits = body["hits"]
    assert [hit["evidence_id"] for hit in hits] == [
        written.library.id_of("QQQ", 2030, "Item 7"),
        written.library.id_of("QQQ", 2030, "Item 7"),
        written.library.id_of("QQQ", 2030, "Item 8, Note 1", 2),
    ]
    assert all(hit["evidence_id"].startswith("QQQ-FY2030-") for hit in hits)
    for hit in hits:
        stored = written.library.passages.get(hit["evidence_id"])
        assert stored is not None
        span, inner = hit["span"], hit["snippet_span"]
        assert stored.text[span["start"] : span["end"]].lower() == "sales"
        assert hit["snippet"][inner["start"] : inner["end"]].lower() == "sales"
    assert (
        written.client.get("/api/reports/QQQ/2030/search", params={"q": "zzzz"}).json()["hits"]
        == []
    )
    # A hit can be opened with the words marked.
    first = hits[0]
    page = written.client.get(
        "/api/reports/QQQ/2030/document",
        params={"evidence_id": first["evidence_id"], "find": "sales"},
    )
    assert page.status_code == 200 and 'class="found"' in page.text


def test_it_a_29_a_search_text_that_is_too_short_or_too_long_is_refused(
    written: Backend,
) -> None:
    """IT-A-29."""
    for text in ("s", "x" * 101):
        answer = written.client.get("/api/reports/QQQ/2030/search", params={"q": text})
        assert _error(answer) == (422, "VALIDATION_ERROR")
    assert _error(written.client.get("/api/reports/QQQ/2030/search")) == (422, "VALIDATION_ERROR")
    longest = written.client.get("/api/reports/QQQ/2030/search", params={"q": "x" * 100})
    assert longest.status_code == 200 and longest.json()["hits"] == []
