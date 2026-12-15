import re
from datetime import date

from reporttrace.domain import EVIDENCE_ID_PATTERN, Filing
from reporttrace.ingestion.parser import OTHER, ParsedSection, TenKParser
from reporttrace.ingestion.splitter import MAX_PASSAGE_CHARS, PassageSplitter, evidence_id
from tests.fakes.sample_report import sample_10k_path

URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm"
FILING = Filing("0000320193-25-000079", "AAPL", 2025, date(2025, 9, 27), date(2025, 10, 31), URL)


def test_short_paragraphs_are_joined_in_order() -> None:
    texts = PassageSplitter().split_texts(["Heading", "First paragraph.", "Second paragraph."])
    assert texts == ["Heading\n\nFirst paragraph.\n\nSecond paragraph."]


def test_passages_stay_under_the_limit_and_split_at_sentence_ends() -> None:
    sentence = "The company sold many products in many markets this year. "
    paragraph = (sentence * 60).strip()
    texts = PassageSplitter().split_texts([paragraph, "Last."])
    assert len(texts) > 1
    assert all(len(t) <= MAX_PASSAGE_CHARS for t in texts)
    assert all(t.endswith(".") for t in texts)
    assert " ".join(t.replace("\n\n", " ") for t in texts) == f"{paragraph} Last."


def test_a_sentence_without_ends_is_cut_at_spaces() -> None:
    words = " ".join(["word"] * 1000)
    texts = PassageSplitter(max_chars=100).split_texts(["Intro sentence.", words])
    assert all(len(t) <= 100 for t in texts)
    assert texts[0] == "Intro sentence."
    assert " ".join(texts[1:]).split() == words.split()


def test_passages_never_cross_sections_and_carry_ids_and_links() -> None:
    sections = TenKParser().parse(sample_10k_path(2025).read_text(encoding="utf-8"))
    passages = PassageSplitter().split(FILING, sections)
    assert {p.section for p in passages} == {s.label for s in sections if s.paragraphs}
    for section in {p.section for p in passages}:
        positions = [p.position for p in passages if p.section == section]
        assert positions == list(range(len(positions)))
    assert all(re.match(EVIDENCE_ID_PATTERN, p.evidence_id) for p in passages)
    assert all(p.filing_url == URL for p in passages)  # US-7.1 AC5
    assert len({p.evidence_id for p in passages}) == len(passages)


def test_empty_sections_give_no_passages() -> None:
    passages = PassageSplitter().split(
        FILING, [ParsedSection(OTHER, "x", []), ParsedSection("Item 8", "y", [])]
    )
    assert passages == []


def test_evidence_id_format() -> None:
    assert evidence_id("AAPL", 2025, "Item 8, Note 12", 3) == "AAPL-FY2025-I8N12-0003"
    assert evidence_id("KO", 2024, OTHER, 0) == "KO-FY2024-OTHER-0000"
