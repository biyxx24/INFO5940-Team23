"""The document page and the composed report (U4): UT-A-38 to UT-A-48."""

from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from reporttrace.api.document import (
    STORED_NOTE,
    document_headers,
    marked_text,
    render_document,
)
from reporttrace.api.errors import ApiError
from reporttrace.api.reports import (
    CACHE_LIMIT,
    ComposedReport,
    ReportCache,
    compose_report,
    find_spans,
    search_report,
)
from reporttrace.api.schemas import Span
from tests.conftest import make_settings
from tests.fakes.u4 import ReportSpec, WrittenLibrary, write_library

TRICKY = (
    '<script>alert("x")</script> & <img src=x onerror=alert(1)> <b onload="run()">bold</b>\n'
    '</div></body> \'single\' "double" &amp; &lt;tag&gt; <a href="https://example.test">link</a>'
)
TABLE = "(in millions)\n2030 2029\nNet sales 1,250 1,100\n\n  Cost of sales   700   650  \n"
SECTIONS = (
    ("Item 1", "Business", ("First passage of the business.", TRICKY, "Third   passage.\n")),
    ("Item 7", "Discussion & Analysis", (TABLE, "Demand was strong.\nPage 12 of 80")),
    ("Item 8, Note 2", "", ("A note with\ttabs and a space.",)),
)
REPORTS = [
    ReportSpec("ABC", "Alpha <Beta> & Co.", 2030, SECTIONS, period_end=date(2030, 6, 30)),
    ReportSpec("ABC", "Alpha <Beta> & Co.", 2029, (("Item 1", "Business", ("Older text.",)),)),
    ReportSpec("XYZ", "Other Company", 2030, (("Item 1", "Business", ("Demand elsewhere.",)),)),
]

_TEXT_BLOCK = re.compile(
    r'<div class="(passage(?: target)?)" id="([^"]+)"><div class="eid">([^<]*)</div>'
    r'<div class="text">(.*?)</div></div>',
    re.DOTALL,
)
_TAG = re.compile(r"<[^>]+>")


@pytest.fixture
def library(tmp_path: Path) -> Any:
    written = write_library(tmp_path, REPORTS)
    yield written
    written.close()


def _report(library: WrittenLibrary, ticker: str = "ABC", year: int = 2030) -> ComposedReport:
    return compose_report(library.companies, library.passages, ticker, year)


def _blocks(page: str) -> list[tuple[str, str, str, str]]:
    """(classes, anchor, evidence ID, inner HTML of the text) of each passage of a page."""
    return [(m.group(1), m.group(2), m.group(3), m.group(4)) for m in _TEXT_BLOCK.finditer(page)]


def _stored(inner: str) -> str:
    """Take the tags away and unescape: what the reader sees."""
    return html.unescape(_TAG.sub("", inner))


# --- UT-A-38 --------------------------------------------------------------------------------


def test_ut_a_38_the_document_holds_every_passage_once_in_order_as_stored(
    library: WrittenLibrary,
) -> None:
    """UT-A-38: taking the tags away and unescaping gives back each stored text exactly."""
    report = _report(library)
    page = render_document(report)
    blocks = _blocks(page)
    expected = [
        passage
        for passage in library.all_passages
        if (passage.ticker, passage.fiscal_year) == ("ABC", 2030)
    ]

    assert len(expected) == 6
    assert [block[2] for block in blocks] == [passage.evidence_id for passage in expected]
    assert [_stored(block[3]) for block in blocks] == [passage.text for passage in expected]
    assert "white-space: pre-wrap" in page
    # No page number is added, and nothing of the other reports is in the page.
    assert not re.search(r">\s*Page \d+", _TAG.sub(">", page.replace("Page 12 of 80", "")))
    assert "Older text." not in page and "Demand elsewhere." not in page
    assert html.escape(STORED_NOTE) in page
    assert "Form 10-K" in page and "FY2030 (ended Jun 30, 2030)" in page


def test_ut_a_38_the_marks_change_no_character(library: WrittenLibrary) -> None:
    """UT-A-38 and BR-U4-51: with every kind of mark the stored text is the same."""
    report = _report(library)
    target = library.id_of("ABC", 2030, "Item 7", 0)
    row = Span(start=TABLE.index("Net sales"), end=TABLE.index("1,100") + 5)
    cell = Span(start=TABLE.index("1,250"), end=TABLE.index("1,250") + 5)
    page = render_document(
        report, evidence_id=target, mark=Span(start=1, end=12), row=row, cell=cell, find="sales"
    )
    assert [_stored(block[3]) for block in _blocks(page)] == [
        passage.text for passage in report.passages()
    ]


# --- UT-A-39 --------------------------------------------------------------------------------


def test_ut_a_39_stored_text_that_looks_like_markup_is_shown_as_text(
    library: WrittenLibrary,
) -> None:
    """UT-A-39: no element that can run, load, or link, and no event attribute."""
    page = render_document(_report(library), evidence_id=library.id_of("ABC", 2030, "Item 1", 1))
    lowered = page.lower()

    for element in ("script", "iframe", "form", "img", "link", "a", "object", "embed", "base"):
        assert not re.search(rf"<{element}[\s>/]", lowered), element
    without_text = _TEXT_BLOCK.sub("", page)
    assert not re.search(r"\son\w+\s*=", without_text)
    assert "javascript:" not in lowered and "http://" not in lowered
    assert "https://" not in without_text  # no outside resource
    # The text is there, escaped.
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in page
    assert "&lt;img src=x onerror=alert(1)&gt;" in page
    assert "&amp;amp; &amp;lt;tag&amp;gt;" in page
    # The name of the company and the title of a section are escaped too.
    assert "Alpha &lt;Beta&gt; &amp; Co." in page and "<Beta>" not in page
    assert "Item 7 - Discussion &amp; Analysis" in page
    assert page.count("<style>") == 1 and "@import" not in lowered and "url(" not in lowered


# --- UT-A-40 --------------------------------------------------------------------------------


def test_ut_a_40_anchors_of_passages_and_sections_and_the_class_of_the_target(
    library: WrittenLibrary,
) -> None:
    """UT-A-40: ``p-`` plus the evidence ID, ``s-`` plus the number; no anchor twice."""
    report = _report(library)
    target = library.id_of("ABC", 2030, "Item 7", 1)
    page = render_document(report, evidence_id=target)

    anchors = re.findall(r'id="([^"]+)"', page)
    assert len(anchors) == len(set(anchors))
    assert [anchor for anchor in anchors if anchor.startswith("s-")] == ["s-1", "s-2", "s-3"]
    assert [anchor for anchor in anchors if anchor.startswith("p-")] == [
        f"p-{passage.evidence_id}" for passage in report.passages()
    ]
    targets = [block for block in _blocks(page) if block[0] == "passage target"]
    assert [block[2] for block in targets] == [target]
    # Without a citation no passage is the target, and nothing is marked.
    plain = render_document(report)
    assert "passage target" not in plain and "<mark" not in plain


# --- UT-A-41 and UT-A-42 --------------------------------------------------------------------


def test_ut_a_41_the_mark_wraps_exactly_the_characters_between_the_positions(
    library: WrittenLibrary,
) -> None:
    """UT-A-41: also when they cross a line break of the passage."""
    report = _report(library)
    target = library.id_of("ABC", 2030, "Item 7", 1)
    text = "Demand was strong.\nPage 12 of 80"
    span = Span(start=text.index("strong"), end=text.index("Page") + 4)

    page = render_document(report, evidence_id=target, mark=span)

    marks = re.findall(r"<mark>(.*?)</mark>", page, re.DOTALL)
    assert [html.unescape(mark) for mark in marks] == ["strong.\nPage"]
    assert marked_text("a<b & c", mark=Span(start=1, end=4)) == "a<mark>&lt;b </mark>&amp; c"


def test_ut_a_42_the_row_and_the_cell_are_marked_and_no_other_row_changes(
    library: WrittenLibrary,
) -> None:
    """UT-A-42."""
    report = _report(library)
    target = library.id_of("ABC", 2030, "Item 7", 0)
    row = Span(start=TABLE.index("Net sales"), end=TABLE.index("1,100") + 5)
    cell = Span(start=TABLE.index("1,250"), end=TABLE.index("1,250") + 5)

    page = render_document(report, evidence_id=target, row=row, cell=cell)
    inner = next(block[3] for block in _blocks(page) if block[2] == target)

    in_row = "".join(re.findall(r'<span class="row">(.*?)</span>', inner, re.DOTALL))
    assert _stored(in_row) == "Net sales 1,250 1,100"
    assert re.findall(r"<mark>(.*?)</mark>", inner) == ["1,250"]
    outside = _TAG.sub("", re.sub(r'<span class="row">.*?</span>', "", inner, flags=re.DOTALL))
    assert html.unescape(outside) == TABLE.replace("Net sales 1,250 1,100", "")
    # The marks stand only in the cited passage.
    others = [block[3] for block in _blocks(page) if block[2] != target]
    assert all("<mark" not in other and "<span" not in other for other in others)


# --- UT-A-43 --------------------------------------------------------------------------------


def test_ut_a_43_the_headers_of_the_document(tmp_path: Path) -> None:
    """UT-A-43: ``frame-ancestors`` names the address of the page from the settings."""
    headers = document_headers(make_settings(tmp_path, page_port=8765))

    assert headers == {
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
            "form-action 'none'; frame-ancestors http://127.0.0.1:8765 http://localhost:8765"
        ),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    }


# --- UT-A-44 and UT-A-45 (priority 2) -------------------------------------------------------


def test_ut_a_44_zoom_and_fit_change_only_values_of_the_style(library: WrittenLibrary) -> None:
    """UT-A-44: the text of the document is the same for every size and width."""
    report = _report(library)
    normal = render_document(report)
    large = render_document(report, zoom=150, width="fit")

    assert normal != large
    assert "font-size: 100%;" in normal and "max-width: 46rem;" in normal
    assert "font-size: 150%;" in large and "max-width: none;" in large
    strip = re.compile(r"<style>.*?</style>", re.DOTALL)
    assert strip.sub("", normal) == strip.sub("", large)
    # A size that is not in the list falls back to the normal one; the endpoint refuses it.
    assert render_document(report, zoom=137) == normal


def test_ut_a_45_the_search_words_are_marked_with_the_case_ignored(
    library: WrittenLibrary,
) -> None:
    """UT-A-45: in every passage that holds them; the stored characters are unchanged."""
    report = _report(library)
    page = render_document(report, find="PASSAGE")

    found = re.findall(r'<mark class="found">(.*?)</mark>', page)
    assert found == ["passage", "passage"]
    assert [_stored(block[3]) for block in _blocks(page)] == [
        passage.text for passage in report.passages()
    ]
    assert "PASSAGE" not in page  # the words of the request are not written into the page


# --- UT-A-46 and UT-A-47 --------------------------------------------------------------------


def test_ut_a_46_sections_in_the_order_of_the_library_with_counts_and_first_ids(
    library: WrittenLibrary,
) -> None:
    """UT-A-46."""
    report = _report(library)
    answer = report.response()

    assert [(s.index, s.section, s.title, s.passage_count) for s in answer.sections] == [
        (1, "Item 1", "Business", 3),
        (2, "Item 7", "Discussion & Analysis", 2),
        (3, "Item 8, Note 2", "", 1),
    ]
    assert [section.first_evidence_id for section in answer.sections] == [
        library.id_of("ABC", 2030, "Item 1", 0),
        library.id_of("ABC", 2030, "Item 7", 0),
        library.id_of("ABC", 2030, "Item 8, Note 2", 0),
    ]
    assert [p.position for p in report.sections[0].passages] == [0, 1, 2]
    assert answer.passage_count == report.passage_count == 6
    assert (answer.ticker, answer.company_name, answer.fiscal_year) == (
        "ABC",
        "Alpha <Beta> & Co.",
        2030,
    )
    assert (answer.form, answer.fiscal_year_label) == ("10-K", "FY2030")
    assert (answer.period_end, answer.filed_on) == (date(2030, 6, 30), date(2031, 2, 1))
    assert answer.filing_url.startswith("https://www.sec.gov/")
    assert report.passage(library.id_of("XYZ", 2030, "Item 1", 0)) is None
    section = report.section_of(library.id_of("ABC", 2030, "Item 7", 1))
    assert section is not None and section.index == 2


def test_ut_a_46_an_unknown_company_or_year_is_refused(library: WrittenLibrary) -> None:
    """BR-U4-16."""
    with pytest.raises(ApiError) as unknown:
        _report(library, "NONE", 2030)
    with pytest.raises(ApiError) as no_year:
        _report(library, "ABC", 2031)
    assert (unknown.value.code, no_year.value.code) == ("TICKER_NOT_FOUND", "YEAR_NOT_AVAILABLE")


class _CountingStore:
    """Counts the calls of a store, so that a test can prove that none was made."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.calls = 0

    def __getattr__(self, name: str) -> Any:
        target = getattr(self._inner, name)

        def counted(*args: Any, **kwargs: Any) -> Any:
            self.calls += 1
            return target(*args, **kwargs)

        return counted


def test_ut_a_47_a_second_request_reads_no_store_and_the_cache_has_a_limit(
    tmp_path: Path,
) -> None:
    """UT-A-47."""
    years = range(2020, 2020 + CACHE_LIMIT + 3)
    library = write_library(
        tmp_path,
        [
            ReportSpec("ABC", "Alpha", year, (("Item 1", "Business", (f"Text {year}.",)),))
            for year in years
        ],
    )
    try:
        companies, passages = _CountingStore(library.companies), _CountingStore(library.passages)
        cache = ReportCache()

        first = cache.get(companies, passages, "ABC", 2020)
        read = (companies.calls, passages.calls)
        assert read[0] > 0 and read[1] > 0
        again = cache.get(companies, passages, "ABC", 2020)
        assert again is first
        assert (companies.calls, passages.calls) == read

        for year in years:
            cache.get(companies, passages, "ABC", year)
            assert len(cache) <= CACHE_LIMIT
        assert len(cache) == CACHE_LIMIT == 8
        # The report that was asked for longest ago was dropped and is composed again.
        assert cache.get(companies, passages, "ABC", 2020) is not first
        # A refused request leaves nothing in the cache.
        with pytest.raises(ApiError):
            cache.get(companies, passages, "ABC", 1999)
        assert len(cache) == CACHE_LIMIT
    finally:
        library.close()


# --- UT-A-48 (priority 2) -------------------------------------------------------------------


def test_ut_a_48_hits_come_only_from_the_report_with_right_positions(
    library: WrittenLibrary,
) -> None:
    """UT-A-48: the case is ignored; the positions of each piece of text are right."""
    report = _report(library)
    answer = search_report(report, "DEMAND")

    assert [hit.evidence_id for hit in answer.hits] == [library.id_of("ABC", 2030, "Item 7", 1)]
    assert not answer.truncated
    hit = answer.hits[0]
    passage = report.passage(hit.evidence_id)
    assert passage is not None
    assert passage.text[hit.span.start : hit.span.end] == "Demand"
    assert hit.snippet[hit.snippet_span.start : hit.snippet_span.end] == "Demand"
    assert hit.snippet in passage.text and len(hit.snippet) <= 160
    assert (hit.section, hit.section_title) == ("Item 7", "Discussion & Analysis")
    assert search_report(report, "no such words").hits == []
    # Characters of a pattern are searched as text.
    assert find_spans("a.c abc a.c", "a.c") == [Span(start=0, end=3), Span(start=8, end=11)]


def test_ut_a_48_at_most_50_hits_in_the_order_of_the_report(tmp_path: Path) -> None:
    """UT-A-48."""
    texts = tuple(f"needle {number} and needle again" for number in range(40))
    library = write_library(
        tmp_path, [ReportSpec("ABC", "Alpha", 2030, (("Item 1", "Business", texts),))]
    )
    try:
        answer = search_report(_report(library), "needle")
        assert len(answer.hits) == 50 and answer.truncated
        order = [(hit.evidence_id, hit.span.start) for hit in answer.hits]
        assert order == sorted(order)
        long_text = "x" * 400 + "needle" + "y" * 400
        snippet = search_report(_report_of(tmp_path / "second", long_text), "needle").hits[0]
        assert len(snippet.snippet) == 160
        assert snippet.snippet[snippet.snippet_span.start : snippet.snippet_span.end] == "needle"
    finally:
        library.close()


def _report_of(folder: Path, text: str) -> ComposedReport:
    library = write_library(
        folder, [ReportSpec("ABC", "Alpha", 2030, (("Item 1", "Business", (text,)),))]
    )
    try:
        return _report(library)
    finally:
        library.close()
