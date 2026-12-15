"""Split a 10-K web page into items, notes inside Item 8, and "Other" (FR-1.6)."""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag, XMLParsedAsHTMLWarning

OTHER = "Other"
OTHER_TITLE = "Text outside the items"

ITEM_TITLES: dict[str, str] = {
    "1": "Business",
    "1A": "Risk Factors",
    "1B": "Unresolved Staff Comments",
    "1C": "Cybersecurity",
    "2": "Properties",
    "3": "Legal Proceedings",
    "4": "Mine Safety Disclosures",
    "5": "Market for Registrant's Common Equity, Related Stockholder Matters and Issuer "
    "Purchases of Equity Securities",
    "6": "[Reserved]",
    "7": "Management's Discussion and Analysis of Financial Condition and Results of Operations",
    "7A": "Quantitative and Qualitative Disclosures About Market Risk",
    "8": "Financial Statements and Supplementary Data",
    "9": "Changes in and Disagreements with Accountants on Accounting and Financial Disclosure",
    "9A": "Controls and Procedures",
    "9B": "Other Information",
    "9C": "Disclosure Regarding Foreign Jurisdictions that Prevent Inspections",
    "10": "Directors, Executive Officers and Corporate Governance",
    "11": "Executive Compensation",
    "12": "Security Ownership of Certain Beneficial Owners and Management and Related "
    "Stockholder Matters",
    "13": "Certain Relationships and Related Transactions, and Director Independence",
    "14": "Principal Accountant Fees and Services",
    "15": "Exhibits and Financial Statement Schedules",
    "16": "Form 10-K Summary",
}
REQUIRED_ITEMS = ("1", "1A", "7", "8")
# Notes to the financial statements are recognised in Item 8 and, for companies that put the
# statements after Item 15 (for example NVIDIA), in Item 15 (BR-U1-12).
NOTE_ITEMS = ("8", "15")

MAX_ITEM_HEADING = 200
MAX_NOTE_HEADING = 150

_DASHES = "–—"
ITEM_RE = re.compile(
    rf"^(?i:item)\s*(1[0-6]|[1-9])([A-Ca-c])?(?![0-9A-Za-z])\s*(?:[.:\-{_DASHES}]\s*|$|\s+)(.*)$"
)
NOTE_RE = re.compile(
    rf"^(?i:note)\s+(\d{{1,2}})(?![0-9])\s*(?:[.:\-{_DASHES}]\s*(.*)|\s+([A-Z].*)|$)$"
)
END_OF_NOTES_RE = re.compile(
    r"^(?:schedule ii\b|exhibit index\b|index to exhibits\b|exhibits?$|signatures?$)",
    re.IGNORECASE,
)
PAGE_NUMBER_RE = re.compile(r"^(?:\d{1,3}|[ivxlc]{1,6}|page \d{1,3})$", re.IGNORECASE)
HIDDEN_STYLE_RE = re.compile(r"display\s*:\s*none", re.IGNORECASE)

BLOCK_TAGS = [
    "address", "article", "blockquote", "body", "br", "center", "dd", "div", "dl", "dt",
    "h1", "h2", "h3", "h4", "h5", "h6", "hr", "li", "ol", "p", "pre", "section", "table",
    "tr", "ul",
]  # fmt: skip
CELL_TAGS = ["td", "th"]


@dataclass(frozen=True)
class ParsedSection:
    """One section of a report, with its paragraphs in page order."""

    label: str
    title: str
    paragraphs: list[str] = field(default_factory=list)

    @property
    def characters(self) -> int:
        """The number of characters of text in the section."""
        return sum(len(p) for p in self.paragraphs)


def section_code(label: str) -> str:
    """Return the evidence-ID code of a section label: ITEM1A, I8N12, I15N3, or OTHER."""
    if label == OTHER:
        return "OTHER"
    note = re.fullmatch(r"Item (8|15), Note (\d{1,2})", label)
    if note:
        return f"I{note.group(1)}N{int(note.group(2))}"
    item = re.fullmatch(r"Item (\d{1,2}[A-C]?)", label)
    if item:
        return f"ITEM{item.group(1)}"
    raise ValueError(f"Unknown section label {label!r}")


def _clean(text: str) -> str:
    return " ".join(text.replace(" ", " ").replace("​", "").split())


def page_lines(html: str) -> list[str]:
    """Return the visible text of a page, one line per block element (BR-U1-9)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(["script", "style", "head", "title", "ix:header"]):
        tag.decompose()
    for tag in soup.find_all(style=HIDDEN_STYLE_RE):
        if isinstance(tag, Tag):
            tag.decompose()
    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_before("\n")
        tag.append("\n")
    for tag in soup.find_all(CELL_TAGS):
        tag.append(" ")
    lines = []
    for raw in soup.get_text().split("\n"):
        line = _clean(raw)
        if line and not PAGE_NUMBER_RE.match(line):
            lines.append(line)
    return lines


def match_item(line: str) -> str | None:
    """Return the item number ("1A", "7") if the line is an item heading (BR-U1-10)."""
    if len(line) > MAX_ITEM_HEADING:
        return None
    match = ITEM_RE.match(line)
    if not match:
        return None
    item = match.group(1) + (match.group(2) or "").upper()
    rest = match.group(3).strip()
    if item not in ITEM_TITLES or (rest and not (rest[0].isupper() or rest[0] in "[\"'“")):
        return None
    return item


def match_note(line: str) -> tuple[int, str] | None:
    """Return (number, title) if the line is a note heading (BR-U1-12)."""
    if len(line) > MAX_NOTE_HEADING:
        return None
    match = NOTE_RE.match(line)
    if not match:
        return None
    title = (match.group(2) or match.group(3) or "").strip()
    if title and not (title[0].isupper() or title[0].isdigit()):
        return None
    return int(match.group(1)), title


@dataclass
class _Segment:
    item: str | None
    heading: str | None
    lines: list[str] = field(default_factory=list)

    @property
    def characters(self) -> int:
        return sum(len(line) for line in self.lines)


ITEM_ORDER = {item: rank for rank, item in enumerate(ITEM_TITLES)}


def choose_item_segments(segments: list[_Segment]) -> set[int]:
    """Choose one segment for each item and return their indexes (BR-U1-11).

    Item headings are grouped into runs in which the items go strictly forward (a table of
    contents is one run, the body of the report another). Runs are taken in order of how
    much text they hold, and each item is taken from the first run that has it. The table
    of contents holds little text, so its headings are used only for items that the body
    does not have.
    """
    runs: list[list[int]] = []
    last_rank = -1
    for index, segment in enumerate(segments):
        if segment.item is None:
            continue
        rank = ITEM_ORDER[segment.item]
        if not runs or rank <= last_rank:
            runs.append([])
        runs[-1].append(index)
        last_rank = rank
    runs.sort(key=lambda run: sum(segments[i].characters for i in run), reverse=True)
    chosen: dict[str, int] = {}
    for run in runs:
        for index in run:
            item = segments[index].item
            if item is not None and item not in chosen:
                chosen[item] = index
    return set(chosen.values())


class TenKParser:
    """Recognise the items of a 10-K and the notes inside Item 8."""

    def parse(self, html: str) -> list[ParsedSection]:
        """Split a 10-K web page into items, notes in Item 8, and Other (FR-1.6)."""
        segments: list[_Segment] = [_Segment(item=None, heading=None)]
        for line in page_lines(html):
            item = match_item(line)
            if item is not None and item != segments[-1].item:
                segments.append(_Segment(item=item, heading=line))
            else:
                segments[-1].lines.append(line)
        chosen = choose_item_segments(segments)

        other: list[str] = []
        sections: list[ParsedSection] = []
        other_index: int | None = None
        for index, segment in enumerate(segments):
            if index in chosen:
                sections.extend(self._item_sections(segment))
                continue
            if segment.heading:
                other.append(segment.heading)
            other.extend(segment.lines)
            if other_index is None and (segment.lines or segment.heading):
                other_index = len(sections)
        if other:
            sections.insert(other_index or 0, ParsedSection(OTHER, OTHER_TITLE, other))
        return sections

    def _item_sections(self, segment: _Segment) -> list[ParsedSection]:
        item = segment.item or ""
        label = f"Item {item}"
        if item not in NOTE_ITEMS:
            return [ParsedSection(label, ITEM_TITLES[item], list(segment.lines))]
        sections = [ParsedSection(label, ITEM_TITLES[item], [])]
        last_note = 0
        notes_ended = False
        for line in segment.lines:
            note = match_note(line)
            if note is not None and note[0] > last_note and not notes_ended:
                last_note = note[0]
                title = note[1] or f"Note {note[0]}"
                sections.append(ParsedSection(f"{label}, Note {note[0]}", title, []))
            elif last_note and not notes_ended and END_OF_NOTES_RE.match(line):
                notes_ended = True
                sections[0].paragraphs.append(line)
            elif notes_ended:
                sections[0].paragraphs.append(line)
            else:
                sections[-1].paragraphs.append(line)
        return sections


def recognised_items(sections: list[ParsedSection]) -> list[str]:
    """Return the labels of the recognised sections, without "Other"."""
    return [s.label for s in sections if s.label != OTHER]


def missing_required_items(sections: list[ParsedSection]) -> list[str]:
    """Return the required items (1, 1A, 7, 8) that were not recognised (BR-U1-14)."""
    labels = set(recognised_items(sections))
    return [f"Item {item}" for item in REQUIRED_ITEMS if f"Item {item}" not in labels]


def other_text_share(sections: list[ParsedSection]) -> float:
    """Return the share of the report's text that is under "Other" (FR-1.9)."""
    total = sum(s.characters for s in sections)
    other = sum(s.characters for s in sections if s.label == OTHER)
    return round(other / total, 4) if total else 0.0
