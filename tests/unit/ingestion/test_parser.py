import pytest

from reporttrace.ingestion.parser import (
    OTHER,
    ParsedSection,
    TenKParser,
    match_item,
    match_note,
    missing_required_items,
    other_text_share,
    page_lines,
    section_code,
)
from tests.fakes.sample_report import sample_10k_path


def _parse(year: int) -> list[ParsedSection]:
    return TenKParser().parse(sample_10k_path(year).read_text(encoding="utf-8"))


def _labels(sections: list[ParsedSection]) -> list[str]:
    return [s.label for s in sections]


def test_sample_report_items_and_notes_are_recognised() -> None:
    assert _labels(_parse(2025)) == [
        OTHER,
        "Item 1",
        "Item 1A",
        "Item 7",
        "Item 7A",
        "Item 8",
        "Item 8, Note 1",
        "Item 8, Note 2",
        "Item 9A",
    ]
    assert missing_required_items(_parse(2025)) == []


def test_upper_case_headings_and_colon_notes_are_recognised() -> None:
    sections = _parse(2024)
    assert _labels(sections)[1:] == [
        "Item 1",
        "Item 1A",
        "Item 7",
        "Item 8",
        "Item 8, Note 1",
        "Item 8, Note 2",
    ]
    assert sections[-1].title == "REVENUE"


def test_table_of_contents_goes_to_other_and_items_keep_their_text() -> None:
    sections = {s.label: s for s in _parse(2025)}
    other = " ".join(sections[OTHER].paragraphs)
    assert "TABLE OF CONTENTS" in other
    assert "forward-looking statements" in other
    assert sections["Item 9A"].paragraphs[0].startswith("Based on an evaluation")
    assert sections["Item 1A"].title == "Risk Factors"
    assert sections["Item 8, Note 2"].title == "Revenue"


def test_hidden_xbrl_header_is_dropped() -> None:
    lines = page_lines(sample_10k_path(2025).read_text(encoding="utf-8"))
    assert not any("HIDDEN XBRL" in line for line in lines)
    assert "52" not in lines  # a page number only


def test_note_reference_inside_text_does_not_start_a_note() -> None:
    sections = {s.label: s for s in _parse(2025)}
    assert "Item 8, Note 3" not in sections
    assert any(
        p.startswith("Note 3 of the prior year") for p in sections["Item 8, Note 1"].paragraphs
    )


def test_headings_are_not_stored_as_paragraphs() -> None:
    sections = {s.label: s for s in _parse(2025)}
    assert not any(p.startswith("Item 1A") for p in sections["Item 1A"].paragraphs)


@pytest.mark.parametrize(
    ("line", "item"),
    [
        ("Item 1. Business", "1"),
        ("ITEM 1A. RISK FACTORS", "1A"),
        ("Item 7A.", "7A"),
        ("Item 9C – Disclosure Regarding Foreign Jurisdictions", "9C"),
        ("Item 15 Exhibits", "15"),
        ("Item 8", "8"),
        ("Item 7 of this Form 10-K discusses results", None),
        ("Item 1A, “Risk Factors”", None),
        ("Item 17. Nothing", None),
        ("Item 1D. Nothing", None),
        ("Items 1 and 2. Business and Properties", None),
        ("Item 7. " + "x" * 250, None),
    ],
)
def test_item_headings(line: str, item: str | None) -> None:
    assert match_item(line) == item


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            "Note 1 – Summary of Significant Accounting Policies",
            (1, "Summary of Significant Accounting Policies"),
        ),
        ("NOTE 12: INCOME TAXES", (12, "INCOME TAXES")),
        ("Note 3. Revenue", (3, "Revenue")),
        ("NOTE 4 — LEASES", (4, "LEASES")),
        ("Note 5 Goodwill", (5, "Goodwill")),
        ("Note 6", (6, "")),
        ("Note 7 describes our leases", None),
        ("Notes to Consolidated Financial Statements", None),
    ],
)
def test_note_headings(line: str, expected: tuple[int, str] | None) -> None:
    assert match_note(line) == expected


def test_repeated_heading_continues_the_same_item() -> None:
    html = (
        "<div>Item 1. Business</div><div>" + "a" * 50 + "</div>"
        "<div>Item 1. Business (continued)</div><div>" + "b" * 50 + "</div>"
        "<div>Item 1A. Risk Factors</div><div>risk</div>"
    )
    sections = {s.label: s for s in TenKParser().parse(html)}
    assert len(sections["Item 1"].paragraphs) == 3


def test_page_without_items_is_all_other() -> None:
    sections = TenKParser().parse("<p>Just a letter to shareholders.</p>")
    assert _labels(sections) == [OTHER]
    assert missing_required_items(sections) == ["Item 1", "Item 1A", "Item 7", "Item 8"]
    assert other_text_share(sections) == 1.0
    assert other_text_share([]) == 0.0


def test_notes_after_item_15_are_recognised_and_end_at_the_exhibit_index() -> None:
    html = (
        "<div>Item 8. Financial Statements</div><div>The information is in Item 15.</div>"
        "<div>Item 15. Exhibits and Financial Statement Schedules</div>"
        "<div>Statements follow.</div>"
        "<div>Note 1 - Organization</div><div>We design chips.</div>"
        "<div>Note 2 - Leases</div><div>We lease offices.</div>"
        "<div>Exhibit Index</div><div>3.1 Restated Certificate</div>"
    )
    sections = {s.label: s for s in TenKParser().parse(html)}
    assert sections["Item 15, Note 1"].title == "Organization"
    assert sections["Item 15, Note 2"].paragraphs == ["We lease offices."]
    assert sections["Item 15"].paragraphs == [
        "Statements follow.",
        "Exhibit Index",
        "3.1 Restated Certificate",
    ]
    assert section_code("Item 15, Note 2") == "I15N2"


def test_section_codes() -> None:
    assert section_code("Item 1A") == "ITEM1A"
    assert section_code("Item 15") == "ITEM15"
    assert section_code("Item 8, Note 12") == "I8N12"
    assert section_code(OTHER) == "OTHER"
    with pytest.raises(ValueError):
        section_code("Appendix")
